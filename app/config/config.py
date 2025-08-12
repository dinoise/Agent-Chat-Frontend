# config.py
from os import getenv
from dotenv import load_dotenv

load_dotenv()  # take environment variables

class Config:
    """Configuraciones comunes"""
    FLASK_ENV: str = getenv("FLASK_ENV", "dev")
    PROJECT_ID: str | None = getenv("GOOGLE_CLOUD_PROJECT")

    MODEL_NAME: str | None = getenv("MODEL_NAME")
    EMBEDDING_MODEL_NAME: str | None = getenv("EMBEDDING_MODEL_NAME")

    AGENT_ENGINE_ID: str | None = getenv("AGENT_ENGINE_ID")
    
class DevelopmentConfig(Config):
    """Configurations for development"""

    # Dectect if we are in local (CLOUD_VAR is a variable defined in Cloud Run)
    IS_NOT_LOCAL: bool = getenv("CLOUD_VAR") is not None
    
class ProductionConfig(Config):
    """Configurations for production"""

# Dictionary to select the environment
config_by_name = {
    'dev': DevelopmentConfig,
    'prod': ProductionConfig
}