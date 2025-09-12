# ===================================
# Module and Service Imports
# ===================================
from flask import Blueprint, render_template, current_app, session, redirect, url_for, request
from werkzeug import Response

# ===================================
# AI libraries
# ===================================
from llm_orchestrator import LLMOrchestrator

# ==============================
# Blueprint Configuration
# ==============================
bp = Blueprint('web', __name__)

# ==============================
# Application Routes
# ==============================

@bp.route('/')
def menu() -> Response:
    """Redirige a la URL con ID de sesión"""
    orchestrator: LLMOrchestrator = current_app.orchestrator
    
    # Crear nueva sesión
    session_id = orchestrator.user_session_create()
    session['uuid'] = session_id
    
    # Redirigir a la URL con el ID de sesión
    return redirect(url_for('web.chat_with_session', session_id=session_id))

@bp.route('/chat/<session_id>')
def chat_with_session(session_id) -> Response | str:
    """Página de chat con ID de sesión específico"""
    orchestrator: LLMOrchestrator = current_app.orchestrator
    
    # Verificar si la sesión existe y es válida
    if not orchestrator.user_session_exists(session_id):
        # Si la sesión no existe, crear una nueva y redirigir
        new_session_id = orchestrator.user_session_create()
        session['uuid'] = new_session_id
        return redirect(url_for('web.chat_with_session', session_id=new_session_id))
    
    # Actualizar la sesión Flask para mantener consistencia
    if session.get('uuid') != session_id:
        session['uuid'] = session_id
    
    # Actualizar timestamp de actividad
    orchestrator.get_user_session(session_id)
    
    return render_template('index.html')

@bp.route('/chat')
def chat() -> Response:
    """Redirige a la página de chat con la sesión actual"""
    if 'uuid' in session:
        return redirect(url_for('web.chat_with_session', session_id=session['uuid']))
    
    return redirect(url_for('web.menu'))