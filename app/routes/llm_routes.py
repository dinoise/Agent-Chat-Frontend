import json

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
    
    if "uuid" not in session:
        return jsonify({"error": "Invoke index handler before start chatting"}), HTTPStatus.BAD_REQUEST
    
    orchestrator: LLMOrchestrator = current_app.orchestrator
    session_id = session["uuid"]
    
    @stream_with_context
    def generate():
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
    if "uuid" not in session:
        return jsonify({"error": "No session to reset"}), HTTPStatus.BAD_REQUEST
    
    session_uuid = session["uuid"]
    orchestrator = current_app.orchestrator

    if not orchestrator.user_session_exists(session_uuid):
        return jsonify({"error": "Current user session not found"}), HTTPStatus.INTERNAL_SERVER_ERROR

    orchestrator.user_session_reset(session_uuid)
    return jsonify({"status": "conversation reset"}), HTTPStatus.OK