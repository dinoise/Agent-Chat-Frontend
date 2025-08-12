# Flask libraries
from flask import Flask
from werkzeug.middleware.proxy_fix import ProxyFix

# App
from config import config_by_name
from llm_orchestrator import LLMOrchestrator

# Aux libraries
from os import environ

# LangChaing libraries
from langchain_google_vertexai import VertexAIEmbeddings

def create_app(config_name) -> Flask:
    app = Flask(__name__)
    app.config.from_object(config_by_name[config_name])

    app.wsgi_app = ProxyFix(app.wsgi_app, x_proto=1, x_host=1)

    # Init the app routes
    from routes import init_app_routes
    init_app_routes(app)

    # Init the orchestrator for the LLM
    app.secret_key = environ.get('SECRET_KEY', None)
    app.orchestrator = LLMOrchestrator(resource_id=app.config.get("AGENT_ENGINE_ID"))

    # Init embed service
    app.embed_service = VertexAIEmbeddings(
        model_name=app.config.get("EMBEDDING_MODEL_NAME")
    )

    return app