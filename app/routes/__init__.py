from .web_routes import bp as web_bp
from .llm_routes import bp as llm_bp

from flask import Flask

def init_app_routes(app: Flask) -> None:
    app.register_blueprint(web_bp)
    app.register_blueprint(llm_bp)

__all__: list[str] = ["init_app_routes"]