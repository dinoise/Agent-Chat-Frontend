# ===================================
# Module and Service Imports
# ===================================
import uuid
import asyncio
import logging
import nest_asyncio
from flask import Blueprint, render_template, current_app, session, redirect, url_for
from werkzeug import Response

# ===================================
# AI libraries
# ===================================
from llm_orchestrator import LLMOrchestrator

# Permitir event loops anidados (necesario para gevent + asyncio)
nest_asyncio.apply()

# ==============================
# Logging Configuration
# ==============================
logger = logging.getLogger(__name__)

# ==============================
# Blueprint Configuration
# ==============================
bp = Blueprint('web', __name__)

# Helper function para obtener o crear event loop
def get_or_create_event_loop():
    """
    Obtiene el event loop actual o crea uno nuevo si está cerrado.

    Fix para el error 'Event loop is closed' que ocurre después de un tiempo
    cuando los loops de gevent se cierran y no se pueden reutilizar.
    """
    try:
        loop = asyncio.get_event_loop()
        if loop.is_closed():
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            logger.debug("Created new event loop (previous was closed)")
        return loop
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        logger.debug("Created new event loop (no loop existed)")
        return loop

# ==============================
# Application Routes
# ==============================

@bp.route('/')
def menu() -> Response:
    """Redirige a la URL con user_id"""
    # Generar user_id único para este usuario
    user_id = str(uuid.uuid4())
    session['user_id'] = user_id

    # Redirigir a la URL de chat sin session_id (se creará cuando envíe el primer mensaje)
    return redirect(url_for('web.chat', user_id=user_id))

@bp.route('/chat/<user_id>')
def chat(user_id) -> Response | str:
    """Página de chat - verifica sesiones activas o crea una nueva"""
    orchestrator: LLMOrchestrator = current_app.orchestrator

    # Guardar user_id en sesión Flask
    session['user_id'] = user_id

    # Intentar obtener sesiones existentes del usuario
    loop = get_or_create_event_loop()
    sessions = loop.run_until_complete(orchestrator.session_manager.list_sessions(user_id))

    if sessions and len(sessions) > 0:
        # Usuario tiene sesiones activas - usar la más reciente
        most_recent_session = sessions[0] # Tomando la más reciente
        session_id = most_recent_session.id if hasattr(most_recent_session, 'id') else None

        if session_id:
            logger.info(f"Usuario {user_id} tiene sesión activa: {session_id}")
            return redirect(url_for('web.chat_with_session', user_id=user_id, session_id=session_id))

    # No hay sesiones activas - crear una nueva
    logger.info(f"Usuario {user_id} no tiene sesiones activas, creando nueva...")
    session_id, _ = loop.run_until_complete(orchestrator.user_session_create(user_id))

    return redirect(url_for('web.chat_with_session', user_id=user_id, session_id=session_id))

@bp.route('/chat/<user_id>/<session_id>')
def chat_with_session(user_id, session_id) -> Response | str:
    """Página de chat con user_id y session_id específicos"""
    orchestrator: LLMOrchestrator = current_app.orchestrator

    # Guardar en sesión Flask
    session['user_id'] = user_id
    session['session_id'] = session_id

    # Verificar si la sesión existe
    loop = get_or_create_event_loop()
    session_exists = loop.run_until_complete(orchestrator.user_session_exists(user_id, session_id))

    if not session_exists:
        logger.warning(f"SESION {session_id} NO EXISTE PARA user_id {user_id}")
        # Si no existe, redirigir a chat sin session_id para crear una nueva
        return redirect(url_for('web.chat', user_id=user_id))

    return render_template('index.html')