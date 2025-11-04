import json
import base64
import asyncio
import nest_asyncio

from core import get_logger
from logging import Logger
from typing import Any
from flask import Blueprint, jsonify, request, session, current_app, Response, stream_with_context
from http import HTTPStatus
from llm_orchestrator import LLMOrchestrator
from llm_orchestrator.session_manager import SessionManager
from security import (
    ModelArmorHandler,
    build_security_response,
    build_image_security_response
)
from core import settings
from utils import get_or_create_event_loop

# Permitir event loops anidados (necesario para gevent + asyncio)
nest_asyncio.apply()

logger: Logger = get_logger(__name__)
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
    user_id = request.args.get('user_id') or json_data.get('user_id') or session.get('user_id')
    session_id = request.args.get('session_id') or json_data.get('session_id') or session.get('session_id', '')

    if not user_id:
        return jsonify({"error": "User ID required"}), HTTPStatus.BAD_REQUEST

    orchestrator: LLMOrchestrator = current_app.orchestrator
    model_armor: ModelArmorHandler | None = current_app.model_armor

    # ==================== MODEL ARMOR VALIDATION ====================
    # Validate user prompt with Model Armor before processing
    if prompt and model_armor:
        is_safe, sanitized_prompt, error_category = model_armor.sanitize_prompt(
            prompt=prompt,
            context={
                "user_id": user_id,
                "session_id": session_id,
                "has_images": len(images_data) > 0,
                "endpoint": "/api/llm/call"
            }
        )

        if not is_safe:
            logger.warning(
                f"Model Armor blocked prompt for user {user_id} - "
                f"Category: {error_category}"
            )

            # Construir respuesta estructurada
            response_data = build_security_response(
                error_category=error_category,
                content_type="prompt",
                context={
                    "user_id": user_id,
                    "session_id": session_id,
                    "has_images": len(images_data) > 0,
                    "endpoint": "/api/llm/call"
                },
                include_debug=(settings.FLASK_ENV == "dev")
            )

            return jsonify(response_data), HTTPStatus.UNPROCESSABLE_ENTITY

        # Use sanitized prompt (may have been modified by Model Armor)
        if sanitized_prompt != prompt:
            logger.info(f"Model Armor sanitized prompt for user {user_id}")
            prompt = sanitized_prompt

    # Procesar imágenes si las hay
    processed_images = []
    if images_data:
        for img_data in images_data:
            try:
                image_bytes = base64.b64decode(img_data["data"])
                mime_type = img_data.get("mime_type", "image/jpeg")
                display_name = img_data.get("display_name", "image")

                # ==================== MODEL ARMOR IMAGE VALIDATION ====================
                # Validate image with Model Armor if enabled
                if model_armor:
                    is_safe, sanitized_bytes, error_category = model_armor.sanitize_document(
                        file_data=image_bytes,
                        mime_type=mime_type,
                        display_name=display_name
                    )

                    if not is_safe:
                        logger.warning(
                            f"Model Armor blocked image for user {user_id} - "
                            f"Image: {display_name}, Category: {error_category}"
                        )

                        # Construir respuesta estructurada para imagen
                        response_data = build_image_security_response(
                            error_category=error_category,
                            image_name=display_name,
                            context={
                                "user_id": user_id,
                                "session_id": session_id,
                                "mime_type": mime_type,
                                "endpoint": "/api/llm/call"
                            },
                            include_debug=(settings.FLASK_ENV == "dev")
                        )

                        return jsonify(response_data), HTTPStatus.UNPROCESSABLE_ENTITY

                    # Use sanitized image if it was modified
                    if sanitized_bytes:
                        logger.info(f"Model Armor sanitized image: {display_name}")
                        image_bytes = sanitized_bytes

                processed_images.append({
                    "data": image_bytes,
                    "mime_type": mime_type,
                    "display_name": display_name
                })
                logger.debug(f"Procesada imagen: {display_name} - {len(image_bytes)} bytes")
            except Exception as e:
                logger.error(f"Error procesando imagen: {e}")
                continue

    def generate():
        """Generador síncrono para SSE streaming con contexto aislado"""
        # Crear un event loop nuevo para este request específico
        # Esto aísla el streaming de cada usuario
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)

        try:
            async def stream_events():
                try:
                    async for event in orchestrator.process_message_stream(user_id, session_id, prompt, processed_images):
                        yield f"data: {json.dumps(event)}\n\n"
                    yield "data: {\"type\": \"end\"}\n\n"
                except Exception as e:
                    logger.error(f"Error en async stream: {e}", exc_info=True)
                    error_event = {
                        "type": "error",
                        "content": "Lo siento, ocurrió un error al procesar tu mensaje",
                        "metadata": {"error": str(e)}
                    }
                    yield f"data: {json.dumps(error_event)}\n\n"

            async_gen = stream_events()
            while True:
                try:
                    # Ejecutar en el loop aislado de este request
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
            # Importante: cerrar el loop para liberar recursos
            try:
                # Cancelar tareas pendientes
                pending = asyncio.all_tasks(loop)
                for task in pending:
                    task.cancel()
                # Ejecutar cancelaciones
                if pending:
                    loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
            except Exception as cleanup_error:
                logger.warning(f"Error limpiando loop: {cleanup_error}")
            finally:
                loop.close()

    return Response(stream_with_context(generate()), mimetype='text/event-stream')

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

    # Ejecutar reset async
    loop = get_or_create_event_loop()
    new_session_id, _ = loop.run_until_complete(orchestrator.user_session_reset(user_id, session_id))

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
    loop = get_or_create_event_loop()
    stats: dict[str, Any] = loop.run_until_complete(orchestrator.get_session_stats())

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

    # Obtener sesión
    loop = get_or_create_event_loop()
    remote_session = loop.run_until_complete(orchestrator.get_user_session(user_id, session_id))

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

    # Obtener eventos raw desde session manager
    session_manager: SessionManager = orchestrator.session_manager
    loop = get_or_create_event_loop()
    events = loop.run_until_complete(session_manager.get_conversation_history(session_id=session_id, user_id=user_id))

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

    # Obtener historial completo
    loop = get_or_create_event_loop()
    full_history: list[dict[str, Any]] = loop.run_until_complete(orchestrator.get_conversation_history(user_id, session_id))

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