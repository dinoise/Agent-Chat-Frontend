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
            loop.close()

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
    finally:
        loop.close()

    return jsonify({"status": "conversation reset", "session_id": session_id}), HTTPStatus.OK

@bp.route('/session/stats', methods=['GET'])
def get_session_stats():
    """Endpoint para obtener estadísticas de sesiones (útil para debugging)"""
    orchestrator: LLMOrchestrator = current_app.orchestrator
    stats = orchestrator.get_session_stats()
    
    return jsonify(stats), HTTPStatus.OK

@bp.route('/session/cleanup', methods=['POST'])
def cleanup_sessions():
    """Endpoint para limpiar sesiones expiradas manualmente"""
    orchestrator = current_app.orchestrator
    cleaned_count = orchestrator.cleanup_expired_sessions()
    
    return jsonify({
        "status": "cleanup completed",
        "sessions_cleaned": cleaned_count
    }), HTTPStatus.OK