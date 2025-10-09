import json
import base64
import asyncio
import logging

from asyncio.tasks import Task
from typing import Any
from flask import Blueprint, jsonify, request, session, current_app, Response, stream_with_context
from http import HTTPStatus
from llm_orchestrator import LLMOrchestrator
from llm_orchestrator.session_manager import SessionManager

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
                    # Cancelar cualquier stream anterior para esta sesión
                    if session_id:
                        cancelled = await orchestrator.cancel_active_stream(session_id)
                        if cancelled:
                            logger.info(f"Stream anterior cancelado para session {session_id}")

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
            # Limpieza del event loop
            try:
                # 1. Dar tiempo a las tareas asíncronas para completarse naturalmente
                loop.run_until_complete(asyncio.sleep(0.1))

                # 2. Recolectar todas las tareas pendientes
                pending = asyncio.all_tasks(loop)

                if pending:
                    logger.debug(f"Finalizando {len(pending)} tareas pendientes en /call")

                    # 3. Dar una última oportunidad a las tareas de completarse
                    done, still_pending = loop.run_until_complete(
                        asyncio.wait(pending, timeout=0.5)
                    )

                    # 4. Cancelar solo las tareas que aún están pendientes
                    if still_pending:
                        logger.debug(f"Cancelando {len(still_pending)} tareas que no completaron")
                        for task in still_pending:
                            task.cancel()

                        # 5. Procesar las cancelaciones de manera segura
                        loop.run_until_complete(
                            asyncio.gather(*still_pending, return_exceptions=True)
                        )

                # 6. Una pausa final antes de cerrar
                loop.run_until_complete(asyncio.sleep(0.1))

            except Exception as cleanup_error:
                logger.warning(f"Error durante limpieza del loop en /call: {cleanup_error}")
            finally:
                # 7. Cerrar el loop de manera controlada
                try:
                    loop.close()
                except Exception as close_error:
                    logger.warning(f"Error cerrando loop: {close_error}")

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
        # Dar tiempo a las tareas de completarse
        loop.run_until_complete(asyncio.sleep(0.1))
    finally:
        # Limpieza segura del event loop
        try:
            pending = asyncio.all_tasks(loop)
            if pending:
                done, still_pending = loop.run_until_complete(
                    asyncio.wait(pending, timeout=0.5)
                )
                if still_pending:
                    for task in still_pending:
                        task.cancel()
                    loop.run_until_complete(asyncio.gather(*still_pending, return_exceptions=True))
            loop.run_until_complete(asyncio.sleep(0.1))
        except Exception as cleanup_error:
            logger.warning(f"Error durante limpieza en /reset: {cleanup_error}")
        finally:
            try:
                loop.close()
            except Exception as close_error:
                logger.warning(f"Error cerrando loop en /reset: {close_error}")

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
        loop.run_until_complete(asyncio.sleep(0.1))
    finally:
        # Limpieza segura del event loop
        try:
            pending = asyncio.all_tasks(loop)
            if pending:
                done, still_pending = loop.run_until_complete(
                    asyncio.wait(pending, timeout=0.5)
                )
                if still_pending:
                    for task in still_pending:
                        task.cancel()
                    loop.run_until_complete(asyncio.gather(*still_pending, return_exceptions=True))
            loop.run_until_complete(asyncio.sleep(0.1))
        except Exception as cleanup_error:
            logger.warning(f"Error durante limpieza en /session/stats: {cleanup_error}")
        finally:
            try:
                loop.close()
            except Exception as close_error:
                logger.warning(f"Error cerrando loop en /session/stats: {close_error}")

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
        loop.run_until_complete(asyncio.sleep(0.1))
    finally:
        # Limpieza segura del event loop
        try:
            pending: set[Task[Any]] = asyncio.all_tasks(loop)
            if pending:
                done, still_pending = loop.run_until_complete(
                    asyncio.wait(pending, timeout=0.5)
                )
                if still_pending:
                    for task in still_pending:
                        task.cancel()
                    loop.run_until_complete(asyncio.gather(*still_pending, return_exceptions=True))
            loop.run_until_complete(asyncio.sleep(0.1))
        except Exception as cleanup_error:
            logger.warning(f"Error durante limpieza en /session/state: {cleanup_error}")
        finally:
            try:
                loop.close()
            except Exception as close_error:
                logger.warning(f"Error cerrando loop en /session/state: {close_error}")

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

@bp.route('/history/<user_id>/<session_id>/raw', methods=['GET'])
def get_raw_conversation_history(user_id: str, session_id: str) -> tuple[Response, HTTPStatus]:
    """
    Endpoint de DEBUG: Obtiene el historial RAW sin filtrar para investigar estructura de eventos.

    Returns:
        JSON con todos los eventos sin procesar, mostrando la estructura completa
    """
    orchestrator: LLMOrchestrator = current_app.orchestrator

    # Ejecutar async
    loop: asyncio.AbstractEventLoop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        # Obtener eventos raw desde session manager
        session_manager: SessionManager = orchestrator.session_manager

        events = loop.run_until_complete(
            session_manager.get_conversation_history(session_id=session_id, user_id=user_id)
        )

        # Convertir eventos a diccionarios serializables
        raw_events = []
        for event in events:
            event_dict = {
                'id': getattr(event, 'id', None),
                'author': getattr(event, 'author', None),
                'timestamp': getattr(event, 'timestamp', None),
                'invocation_id': getattr(event, 'invocation_id', None),
                'has_content': hasattr(event, 'content') and event.content is not None,
                'content_parts': []
            }

            # Investigar estructura de content.parts
            if hasattr(event, 'content') and event.content and hasattr(event.content, 'parts'):
                for part in event.content.parts:
                    part_info = {
                        'has_text': hasattr(part, 'text') and part.text is not None,
                        'has_function_call': hasattr(part, 'function_call') and part.function_call is not None,
                        'has_function_response': hasattr(part, 'function_response') and part.function_response is not None,
                        'has_inline_data': hasattr(part, 'inline_data') and part.inline_data is not None,
                        'has_file_data': hasattr(part, 'file_data') and part.file_data is not None,
                    }

                    # Agregar detalles si existen
                    if part_info['has_text']:
                        part_info['text_preview'] = (getattr(part, 'text', '')[:100] + '...') if len(getattr(part, 'text', '')) > 100 else getattr(part, 'text', '')

                    if part_info['has_function_call']:
                        fc = part.function_call
                        part_info['function_call_name'] = getattr(fc, 'name', 'unknown')

                    if part_info['has_function_response']:
                        fr = part.function_response
                        part_info['function_response_name'] = getattr(fr, 'name', 'unknown')

                    # Investigar estructura de imágenes
                    if part_info['has_inline_data']:
                        inline = part.inline_data
                        data = getattr(inline, 'data', None)
                        part_info['image_info'] = {
                            'mime_type': getattr(inline, 'mime_type', 'unknown'),
                            'has_data': hasattr(inline, 'data') and inline.data is not None,
                            'data_type': str(type(data).__name__),
                            'data_length': len(data) if data else 0,
                            'is_bytes': isinstance(data, bytes),
                            'is_base64_string': isinstance(data, str)
                        }

                    if part_info['has_file_data']:
                        file = part.file_data
                        part_info['file_info'] = {
                            'mime_type': getattr(file, 'mime_type', 'unknown'),
                            'file_uri': getattr(file, 'file_uri', None)
                        }

                    event_dict['content_parts'].append(part_info)

            raw_events.append(event_dict)

        loop.run_until_complete(asyncio.sleep(0.1))
    finally:
        # Limpieza segura del event loop
        try:
            pending = asyncio.all_tasks(loop)
            if pending:
                done, still_pending = loop.run_until_complete(
                    asyncio.wait(pending, timeout=0.5)
                )
                if still_pending:
                    for task in still_pending:
                        task.cancel()
                    loop.run_until_complete(asyncio.gather(*still_pending, return_exceptions=True))
            loop.run_until_complete(asyncio.sleep(0.1))
        except Exception as cleanup_error:
            logger.warning(f"Error durante limpieza en /history/raw: {cleanup_error}")
        finally:
            try:
                loop.close()
            except Exception as close_error:
                logger.warning(f"Error cerrando loop en /history/raw: {close_error}")

    return jsonify({
        "total_events": len(raw_events),
        "events": raw_events
    }), HTTPStatus.OK

@bp.route('/history/<user_id>/<session_id>', methods=['GET'])
def get_conversation_history(user_id: str, session_id: str) -> tuple[Response, HTTPStatus]:
    """
    Obtiene el historial de conversación con paginación.

    Query params:
        - limit: Número de mensajes a retornar (default: 20, max: 100)
        - before_event_id: Event ID desde donde cargar mensajes anteriores (para paginación)

    Returns:
        JSON con:
        - messages: Lista de mensajes
        - has_more: Boolean indicando si hay más mensajes
        - total: Total de mensajes en la conversación
    """
    orchestrator: LLMOrchestrator = current_app.orchestrator

    # Parámetros de paginación
    limit = min(int(request.args.get('limit', 20)), 100)  # Max 100 mensajes
    before_event_id = request.args.get('before_event_id')  # Para paginación

    # Ejecutar async
    loop: asyncio.AbstractEventLoop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        # Obtener historial completo
        full_history: list[dict[str, Any]] = loop.run_until_complete(
            orchestrator.get_conversation_history(user_id, session_id)
        )
        loop.run_until_complete(asyncio.sleep(0.1))
    finally:
        # Limpieza segura del event loop
        try:
            pending = asyncio.all_tasks(loop)
            if pending:
                done, still_pending = loop.run_until_complete(
                    asyncio.wait(pending, timeout=0.5)
                )
                if still_pending:
                    for task in still_pending:
                        task.cancel()
                    loop.run_until_complete(asyncio.gather(*still_pending, return_exceptions=True))
            loop.run_until_complete(asyncio.sleep(0.1))
        except Exception as cleanup_error:
            logger.warning(f"Error durante limpieza en /history: {cleanup_error}")
        finally:
            try:
                loop.close()
            except Exception as close_error:
                logger.warning(f"Error cerrando loop en /history: {close_error}")

    if not full_history:
        return jsonify({
            "messages": [],
            "has_more": False,
            "total": 0
        }), HTTPStatus.OK

    # Aplicar paginación
    # Los mensajes vienen en orden cronológico (más antiguos primero)
    # Queremos retornar los más recientes, pero si hay before_event_id,
    # retornamos los mensajes anteriores a ese evento

    if before_event_id:
        # Encontrar el índice del evento especificado
        event_index = -1
        for i, msg in enumerate(full_history):
            if msg.get('event_id') == before_event_id:
                event_index = i
                break

        if event_index == -1:
            # Event ID no encontrado, retornar error
            return jsonify({
                "error": "Event ID not found",
                "before_event_id": before_event_id
            }), HTTPStatus.BAD_REQUEST

        # Obtener mensajes anteriores al evento (hacia atrás)
        start_index = max(0, event_index - limit)
        paginated_messages = full_history[start_index:event_index]
        has_more = start_index > 0
    else:
        # Primera carga: obtener los últimos N mensajes
        start_index = max(0, len(full_history) - limit)
        paginated_messages = full_history[start_index:]
        has_more = start_index > 0

    return jsonify({
        "messages": paginated_messages,
        "has_more": has_more,
        "total": len(full_history)
    }), HTTPStatus.OK