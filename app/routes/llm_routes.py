import json
import time
from typing import Generator, Any
from flask import Blueprint, jsonify, request, session, current_app, Response, stream_with_context
from http import HTTPStatus
from llm_orchestrator import LLMOrchestrator

bp = Blueprint('llm', __name__, url_prefix='/api/llm')

@bp.route('/call', methods=['POST'])
def handle_response():
    json_data = request.get_json()
    if not json_data:
        return jsonify({"error": "No data"}), HTTPStatus.BAD_REQUEST
    
    prompt = json_data.get("prompt", None)
    if not prompt:
        return jsonify({"error": "No user query"}), HTTPStatus.BAD_REQUEST
    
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
    
    @stream_with_context
    def generate() -> Generator[str, Any, None]:
        try:
            # Procesar el mensaje y streamear eventos
            for event in orchestrator.process_message_stream(session_id, prompt):
                yield f"data: {json.dumps(event)}\n\n"
            
            # Señal de finalización
            yield "data: {\"type\": \"end\"}\n\n"
            
        except Exception as e:
            error_event = {
                "type": "error",
                "content": "Lo siento, ocurrió un error al procesar tu mensaje",
                "metadata": {"error": str(e)}
            }
            yield f"data: {json.dumps(error_event)}\n\n"
    
    return Response(generate(), mimetype='text/event-stream')

@bp.route('/reset', methods=['POST'])
def reset_conversation():
    # Obtener session_id de la URL o de la sesión Flask
    session_id = request.args.get('session_id') or session.get('uuid')
    
    if not session_id:
        return jsonify({"error": "Session ID required"}), HTTPStatus.BAD_REQUEST
    
    orchestrator: LLMOrchestrator = current_app.orchestrator
    orchestrator.user_session_reset(session_id)
    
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