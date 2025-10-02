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
async def menu() -> Response:
    """Redirige a la URL con user_id"""
    import uuid

    # Generar user_id único para este usuario
    user_id = str(uuid.uuid4())
    session['user_id'] = user_id

    # Redirigir a la URL de chat sin session_id (se creará cuando envíe el primer mensaje)
    return redirect(url_for('web.chat', user_id=user_id))

@bp.route('/chat/<user_id>')
async def chat(user_id) -> Response | str:
    """Página de chat sin session_id específico (se creará con el primer mensaje)"""
    # Guardar user_id en sesión Flask
    session['user_id'] = user_id

    return render_template('index.html')

@bp.route('/chat/<user_id>/<session_id>')
async def chat_with_session(user_id, session_id) -> Response | str:
    """Página de chat con user_id y session_id específicos"""
    orchestrator: LLMOrchestrator = current_app.orchestrator

    # Guardar en sesión Flask
    session['user_id'] = user_id
    session['session_id'] = session_id

    # Verificar si la sesión existe
    if not await orchestrator.user_session_exists(user_id, session_id):
        print(f"SESION {session_id} NO EXISTE PARA user_id {user_id}")
        # Si no existe, redirigir a chat sin session_id para crear una nueva
        return redirect(url_for('web.chat', user_id=user_id))

    return render_template('index.html')