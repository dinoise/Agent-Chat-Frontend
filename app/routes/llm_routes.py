import json
import time
import base64
import asyncio
import logging
from typing import Generator, Any
from flask import Blueprint, jsonify, request, session, current_app, Response, stream_with_context
from http import HTTPStatus
from llm_orchestrator import LLMOrchestrator

logger = logging.getLogger(__name__)
bp = Blueprint('llm', __name__, url_prefix='/api/llm')

@bp.route('/call', methods=['POST'])
def handle_response():
    json_data = request.get_json()
    if not json_data:
        return jsonify({"error": "No data"}), HTTPStatus.BAD_REQUEST

    prompt = json_data.get("prompt", "")
    images_data = json_data.get("images", [])

    # Validar que al menos tenemos texto o imágenes
    if not prompt and not images_data:
        return jsonify({"error": "No text or images provided"}), HTTPStatus.BAD_REQUEST

    # Obtener session_id de la URL o de la sesión Flask
    session_id = request.args.get('session_id') or session.get('uuid')

    if not session_id:
        return jsonify({"error": "Session ID required"}), HTTPStatus.BAD_REQUEST

    orchestrator: LLMOrchestrator = current_app.orchestrator

    # Verificar y limpiar sesiones expiradas periódicamente
    if int(time.time()) % 300 == 0:  # Cada 5 minutos
        cleaned = orchestrator.cleanup_expired_sessions()
        if cleaned > 0:
            print(f"Limpieza automática: {cleaned} sesiones expiradas removidas")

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
                    async for event in orchestrator.process_message_stream(session_id, prompt, processed_images):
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
            # Dar tiempo suficiente para que httpx y genai clients cierren sus conexiones
            try:
                # Esperar más tiempo para conexiones async del Gen AI client
                loop.run_until_complete(asyncio.sleep(0.5))

                # Cancelar tareas pendientes
                pending = asyncio.all_tasks(loop)
                if pending:
                    logger.debug(f"Cancelando {len(pending)} tareas pendientes")
                    for task in pending:
                        task.cancel()
                    # Dar tiempo para que se procesen las cancelaciones
                    loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
                    loop.run_until_complete(asyncio.sleep(0.2))
            except Exception as cleanup_error:
                logger.warning(f"Error during loop cleanup: {cleanup_error}")
            finally:
                # Cerrar loop solo si no hay tareas pendientes
                try:
                    loop.close()
                except Exception as close_error:
                    logger.warning(f"Error closing loop: {close_error}")

    return Response(generate(), mimetype='text/event-stream')

@bp.route('/reset', methods=['POST'])
def reset_conversation():
    # Obtener session_id de la URL o de la sesión Flask
    session_id = request.args.get('session_id') or session.get('uuid')

    if not session_id:
        return jsonify({"error": "Session ID required"}), HTTPStatus.BAD_REQUEST

    orchestrator: LLMOrchestrator = current_app.orchestrator

    # Ejecutar reset async usando event loop
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        loop.run_until_complete(orchestrator.user_session_reset(session_id))
        # Dar tiempo para que se cierren las conexiones pendientes
        loop.run_until_complete(asyncio.sleep(0.5))
    finally:
        # Cerrar todas las tareas pendientes antes de cerrar el loop
        pending = asyncio.all_tasks(loop)
        if pending:
            for task in pending:
                task.cancel()
            loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
            loop.run_until_complete(asyncio.sleep(0.2))
        try:
            loop.close()
        except Exception as e:
            logger.warning(f"Error closing loop in /reset: {e}")

    return jsonify({"status": "conversation reset", "session_id": session_id}), HTTPStatus.OK

@bp.route('/session/stats', methods=['GET'])
def get_session_stats():
    """
    Endpoint para obtener estadísticas completas de sesiones.

    Query params:
        include_vertex_ai: bool (default=true) - Incluir stats de Vertex AI

    Returns:
        JSON con estadísticas de cache local y Vertex AI
    """
    orchestrator: LLMOrchestrator = current_app.orchestrator

    # Obtener parámetro para incluir Vertex AI stats
    include_vertex_ai = request.args.get('include_vertex_ai', 'true').lower() == 'true'

    # Ejecutar async
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        stats = loop.run_until_complete(
            orchestrator.get_session_stats(include_vertex_ai=include_vertex_ai)
        )
        # Dar tiempo para que se cierren las conexiones pendientes
        loop.run_until_complete(asyncio.sleep(0.5))
    finally:
        # Cerrar todas las tareas pendientes antes de cerrar el loop
        pending = asyncio.all_tasks(loop)
        if pending:
            for task in pending:
                task.cancel()
            loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
            loop.run_until_complete(asyncio.sleep(0.2))
        try:
            loop.close()
        except Exception as e:
            logger.warning(f"Error closing loop in /session/stats: {e}")

    return jsonify(stats), HTTPStatus.OK

@bp.route('/session/state/<session_id>', methods=['GET'])
def get_session_state(session_id):
    """
    Endpoint de debug para ver el estado (state) de una sesión.

    Útil para verificar que state_delta se está guardando correctamente.

    Returns:
        JSON con el estado completo de la sesión
    """
    orchestrator: LLMOrchestrator = current_app.orchestrator

    # Obtener sesión usando event loop
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        remote_session = loop.run_until_complete(
            orchestrator.get_user_session(session_id)
        )
        # Dar tiempo para que se cierren las conexiones pendientes
        loop.run_until_complete(asyncio.sleep(0.5))
    finally:
        # Cerrar todas las tareas pendientes antes de cerrar el loop
        pending = asyncio.all_tasks(loop)
        if pending:
            for task in pending:
                task.cancel()
            loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
            loop.run_until_complete(asyncio.sleep(0.2))
        try:
            loop.close()
        except Exception as e:
            logger.warning(f"Error closing loop in /session/state: {e}")

    if not remote_session:
        return jsonify({
            "error": "Session not found",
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
def cleanup_sessions():
    """Endpoint para limpiar sesiones expiradas manualmente"""
    orchestrator: LLMOrchestrator = current_app.orchestrator
    cleaned_count = orchestrator.cleanup_expired_sessions()
    
    return jsonify({
        "status": "cleanup completed",
        "sessions_cleaned": cleaned_count
    }), HTTPStatus.OK