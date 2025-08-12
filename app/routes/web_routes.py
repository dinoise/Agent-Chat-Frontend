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
    return "Hola Mundo"# render_template('index.html')