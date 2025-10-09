# Flask libraries
from flask import Flask
from werkzeug.middleware.proxy_fix import ProxyFix

# App
from core import settings
from llm_orchestrator import LLMOrchestrator

def create_app() -> Flask:
    app = Flask(__name__)

    # Note: With Pydantic Settings, we don't use app.config.from_object()
    # Instead, we access settings directly as a singleton
    # But we can still copy some values to app.config if needed for Flask compatibility
    app.config['FLASK_ENV'] = settings.FLASK_ENV
    app.config['PROJECT_ID'] = settings.GOOGLE_CLOUD_PROJECT
    app.config['LOCATION'] = settings.GOOGLE_CLOUD_LOCATION
    app.config['AGENT_ENGINE_ID'] = settings.AGENT_ENGINE_ID

    app.wsgi_app = ProxyFix(app.wsgi_app, x_proto=1, x_host=1)

    # Init the app routes
    from routes import init_app_routes
    init_app_routes(app)

    # Init the orchestrator for the LLM
    app.secret_key = settings.SECRET_KEY
    app.orchestrator = LLMOrchestrator(
        project_id=settings.GOOGLE_CLOUD_PROJECT,
        location=settings.GOOGLE_CLOUD_LOCATION,
        resource_id=settings.AGENT_ENGINE_ID
    )

    return app
