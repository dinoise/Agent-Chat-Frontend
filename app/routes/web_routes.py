# ===================================
# Module and Service Imports
# ===================================
from flask import Blueprint, render_template, current_app, session

# ===================================
# Utils
# ===================================
from utils import get_secret

# ==============================
# Blueprint Configuration
# ==============================
bp = Blueprint('web', __name__)

# ==============================
# Application Routes
# ==============================

# Main route: Chatbot
@bp.route('/')
def menu():
    orchestrator = current_app.orchestrator
    print(f"orchestrator {orchestrator}")

    # Crear nueva sesión si es necesario
    if 'uuid' not in session or not orchestrator.user_session_exists(session['uuid']):
        session['uuid'] = orchestrator.user_session_create()

    return render_template('index.html')