import json
import base64
import asyncio
import logging

from asyncio.tasks import Task
from typing import Any
from flask import Blueprint, jsonify, request, session, current_app, Response, stream_with_context
from http import HTTPStatus
from llm_orchestrator import LLMOrchestrator

logger = logging.getLogger(__name__)
bp = Blueprint('llm', __name__, url_prefix='/api/llm')

@bp.route('/call', methods=['POST'])
def handle_response() -> tuple[Response, HTTPStatus] | Response:
    json_data = request.get_json()
    if not json_data:
        return jsonify({"error": "No data"}), HTTPStatus.BAD_REQUEST

    prompt: str = json_data.get("prompt", "")
    images_data: list = json_data.get("images", [])

    # Validar que al menos tenemos texto o imágenes
    if not prompt and not images_data:
        return jsonify({"error": "No text or images provided"}), HTTPStatus.BAD_REQUEST

    # Obtener user_id y session_id
    # user_id puede venir de la URL, del body o de la sesión Flask
    user_id = request.args.get('user_id') or json_data.get('user_id') or session.get('user_id')

    # session_id es opcional - si no existe, se creará uno nuevo
    session_id = request.args.get('session_id') or json_data.get('session_id') or session.get('session_id', '')

    if not user_id:
        return jsonify({"error": "User ID required"}), HTTPStatus.BAD_REQUEST

    orchestrator: LLMOrchestrator = current_app.orchestrator

    # Procesar imágenes si las hay
    processed_images = None
    if images_data:
        processed_images = []
        for img_data in images_data:
            try:
                # Decodificar base64 a bytes
                image_bytes = base64.b64decode(img_data["data"])
                processed_images.append({
                    "data": image_bytes,
                    "mime_type": img_data.get("mime_type", "image/jpeg"),
                    "display_name": img_data.get("display_name", "image")
                })
                print(f"Procesada imagen: {img_data.get('display_name', 'sin_nombre')} - {len(image_bytes)} bytes")
            except Exception as e:
                print(f"Error procesando imagen: {e}")
                # Continuar con las otras imágenes
                continue

    @stream_with_context
    def generate():
        # Crear event loop para manejar async en contexto síncrono de Flask
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)

        try:
            async def async_generator():
                try:
                    async for event in orchestrator.process_message_stream(user_id, session_id, prompt, processed_images):
                        yield f"data: {json.dumps(event)}\n\n"

                    # Señal de finalización
                    yield "data: {\"type\": \"end\"}\n\n"

                except Exception as e:
                    logger.error(f"Error en async_generator: {e}", exc_info=True)
                    error_event = {
                        "type": "error",
                        "content": "Lo siento, ocurrió un error al procesar tu mensaje",
                        "metadata": {"error": str(e)}
                    }
                    yield f"data: {json.dumps(error_event)}\n\n"

            # Ejecutar async generator en el event loop
            async_gen = async_generator()
            while True:
                try:
                    chunk = loop.run_until_complete(async_gen.__anext__())
                    yield chunk
                except StopAsyncIteration:
                    break

        except Exception as e:
            logger.error(f"Error en generate: {e}", exc_info=True)
            error_event = {
                "type": "error",
                "content": "Error crítico en streaming",
                "metadata": {"error": str(e)}
            }
            yield f"data: {json.dumps(error_event)}\n\n"
        finally:
            # Dar tiempo para que httpx y genai clients cierren sus conexiones
            try:
                # Esperar para que Gen AI client complete operaciones pendientes
                loop.run_until_complete(asyncio.sleep(0.5))

                # Cancelar tareas pendientes conocidas
                pending = asyncio.all_tasks(loop)
                if pending:
                    logger.debug(f"Cancelando {len(pending)} tareas pendientes en /call")
                    for task in pending:
                        task.cancel()
                    # Procesar cancelaciones
                    loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
            except Exception as cleanup_error:
                logger.warning(f"Error during loop cleanup in /call: {cleanup_error}")
            finally:
                # NO cerrar el loop - dejarlo para garbage collection
                # Esto evita "Event loop is closed" de tareas en background del Gen AI client
                # El loop será limpiado por el GC cuando ya no haya referencias
                pass

    return Response(generate(), mimetype='text/event-stream')

@bp.route('/reset', methods=['POST'])
def reset_conversation() -> tuple[Response, HTTPStatus]:
    json_data = request.get_json() or {}

    # Obtener user_id y session_id
    user_id = request.args.get('user_id') or json_data.get('user_id') or session.get('user_id')
    session_id = request.args.get('session_id') or json_data.get('session_id') or session.get('session_id')

    if not user_id:
        return jsonify({"error": "User ID required"}), HTTPStatus.BAD_REQUEST

    if not session_id:
        return jsonify({"error": "Session ID required"}), HTTPStatus.BAD_REQUEST

    orchestrator: LLMOrchestrator = current_app.orchestrator

    # Ejecutar reset async usando event loop
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        new_session_id, _ = loop.run_until_complete(orchestrator.user_session_reset(user_id, session_id))
        loop.run_until_complete(asyncio.sleep(0.5))
    finally:
        # Cancelar tareas pendientes
        pending = asyncio.all_tasks(loop)
        if pending:
            for task in pending:
                task.cancel()
            loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
        # NO cerrar el loop - dejarlo para garbage collection
        # Evita "Event loop is closed" de tareas en background

    # Actualizar session_id en sesión Flask
    session['session_id'] = new_session_id

    return jsonify({
        "status": "conversation reset",
        "user_id": user_id,
        "old_session_id": session_id,
        "new_session_id": new_session_id
    }), HTTPStatus.OK

@bp.route('/session/stats', methods=['GET'])
def get_session_stats() -> tuple[Response, HTTPStatus]:
    """
    Endpoint para obtener estadísticas de sesiones.

    Nota: Sin cache local, retorna información básica del session manager.

    Returns:
        JSON con información del session manager
    """
    orchestrator: LLMOrchestrator = current_app.orchestrator

    # Ejecutar async
    loop: asyncio.AbstractEventLoop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        stats: dict[str, Any] = loop.run_until_complete(
            orchestrator.get_session_stats()
        )
        loop.run_until_complete(asyncio.sleep(0.5))
    finally:
        # Cancelar tareas pendientes
        pending = asyncio.all_tasks(loop)
        if pending:
            for task in pending:
                task.cancel()
            loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
        # NO cerrar el loop - dejarlo para garbage collection

    return jsonify(stats), HTTPStatus.OK

@bp.route('/session/state/<user_id>/<session_id>', methods=['GET'])
def get_session_state(user_id, session_id) -> tuple[Response, HTTPStatus]:
    """
    Endpoint de debug para ver el estado (state) de una sesión.

    Útil para verificar que state_delta se está guardando correctamente.

    Returns:
        JSON con el estado completo de la sesión
    """
    orchestrator: LLMOrchestrator = current_app.orchestrator

    # Obtener sesión usando event loop
    loop: asyncio.AbstractEventLoop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        remote_session = loop.run_until_complete(
            orchestrator.get_user_session(user_id, session_id)
        )
        loop.run_until_complete(asyncio.sleep(0.5))
    finally:
        # Cancelar tareas pendientes
        pending: set[Task[Any]] = asyncio.all_tasks(loop)
        if pending:
            for task in pending:
                task.cancel()
            loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
        # NO cerrar el loop - dejarlo para garbage collection

    if not remote_session:
        return jsonify({
            "error": "Session not found",
            "user_id": user_id,
            "session_id": session_id
        }), HTTPStatus.NOT_FOUND

    # Extraer información del objeto Session
    session_info = {
        "session_id": remote_session.id if hasattr(remote_session, 'id') else None,
        "user_id": remote_session.user_id if hasattr(remote_session, 'user_id') else None,
        "state": remote_session.state if hasattr(remote_session, 'state') else {},
        "last_update_time": remote_session.last_update_time if hasattr(remote_session, 'last_update_time') else None,
        "app_name": remote_session.app_name if hasattr(remote_session, 'app_name') else None,
    }

    return jsonify(session_info), HTTPStatus.OK

@bp.route('/session/cleanup', methods=['POST'])
def cleanup_sessions() -> tuple[Response, HTTPStatus]:
    """
    Endpoint legacy para limpiar sesiones.

    Nota: Sin cache local, no hay sesiones que limpiar.
    Las sesiones en Vertex AI persisten hasta que se eliminen explícitamente.
    """
    return jsonify({
        "status": "no-op",
        "note": "Sin cache local - las sesiones persisten en Vertex AI",
        "sessions_cleaned": 0
    }), HTTPStatus.OK