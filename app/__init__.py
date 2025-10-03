# Flask libraries
from flask import Flask
from werkzeug.middleware.proxy_fix import ProxyFix

# App
from config import config_by_name
from llm_orchestrator import LLMOrchestrator

# Aux libraries
from os import environ
import logging

# Suprimir warnings informativos de Google Gen AI SDK
# Estos warnings son generados por el ADK framework cuando procesa respuestas
# que incluyen thought_signature y function_call, lo cual es normal
logging.getLogger('google.genai.types').setLevel(logging.ERROR)

def create_app(config_name) -> Flask:
    app = Flask(__name__)
    app.config.from_object(config_by_name[config_name])

    app.wsgi_app = ProxyFix(app.wsgi_app, x_proto=1, x_host=1)

    # Init the app routes
    from routes import init_app_routes
    init_app_routes(app)

    # Init the orchestrator for the LLM
    app.secret_key = environ.get('SECRET_KEY', None)
    app.orchestrator = LLMOrchestrator(
        project_id=app.config.get("PROJECT_ID"),
        location=app.config.get("LOCATION"),
        resource_id=app.config.get("AGENT_ENGINE_ID")
    )

    return app