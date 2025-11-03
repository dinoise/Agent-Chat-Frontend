"""
Configuration Module

Uses Pydantic BaseSettings for:
- Automatic environment variable loading
- Type validation
- Clear documentation of required variables
- Computed fields for derived values
"""
from pydantic import Field, computed_field
from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import Literal


class Settings(BaseSettings):
    """
    Application configuration with automatic environment variable loading.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore"  # Ignorar variables extra en .env
    )

    # ==================== Flask Configuration ====================
    FLASK_ENV: Literal["dev", "prod"] = Field(
        default="dev",
        description="Flask environment (dev or prod)"
    )

    LOG_LEVEL: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] | None = Field(
        default=None,
        description="Logging level for the application (auto: DEBUG for dev, INFO for prod)"
    )

    @computed_field
    @property
    def EFFECTIVE_LOG_LEVEL(self) -> str:
        """
        Determine the effective log level.

        If LOG_LEVEL is explicitly set, use it.
        Otherwise, use DEBUG for dev environment and INFO for prod.

        Returns:
            The effective log level as a string
        """
        if self.LOG_LEVEL:
            return self.LOG_LEVEL
        # Auto-configure based on environment
        return "DEBUG" if self.FLASK_ENV == "dev" else "INFO"

    # ==================== Google Cloud Configuration ====================
    GOOGLE_CLOUD_PROJECT: str | None = Field(
        default=None,
        description="Google Cloud Project ID"
    )

    GOOGLE_CLOUD_LOCATION: str = Field(
        default="us-central1",
        description="Google Cloud region/location"
    )

    CLOUD_VAR: str | None = Field(
        default=None,
        description="Variable defined in Cloud Run to detect if running in cloud"
    )

    # ==================== Agent Configuration ====================
    AGENT_ENGINE_ID: str | None = Field(
        default=None,
        description="Agent Engine ID for LLM Orchestrator"
    )

    SECRET_KEY: str | None = Field(
        default=None,
        description="Flask secret key for sessions"
    )

    # ==================== Model Armor Configuration ====================
    MODEL_ARMOR_ENABLED: bool = Field(
        default=True,
        description="Enable/disable Model Armor validation"
    )

    MODEL_ARMOR_TEMPLATE_ID: str | None = Field(
        default=None,
        description="Model Armor template ID for content filtering"
    )

    MODEL_ARMOR_FAIL_CLOSED: bool = Field(
        default=True,
        description="If True, block requests when Model Armor fails. If False, allow requests on error."
    )

    # ==================== Computed Properties ====================

    @computed_field
    @property
    def IS_LOCAL(self) -> bool:
        """
        Detect if running in local environment.

        Returns:
            True if running locally (CLOUD_VAR is not set)
            False if running in Cloud Run (CLOUD_VAR is set)
        """
        return self.CLOUD_VAR is None

    @computed_field
    @property
    def IS_NOT_LOCAL(self) -> bool:
        """
        Detect if running in cloud environment (opposite of IS_LOCAL).

        Returns:
            True if running in Cloud Run
            False if running locally
        """
        return not self.IS_LOCAL


# ==================== Singleton Instance ====================
# Create single instance to be imported throughout the application
settings = Settings()

# Log configuration on load
print(f"🔧 Configuration loaded:")
print(f"   └─ Environment: {settings.FLASK_ENV}")
print(f"   └─ Log Level: {settings.EFFECTIVE_LOG_LEVEL}")
print(f"   └─ Location: {'Local' if settings.IS_LOCAL else 'Cloud Run'}")
print(f"   └─ Project ID: {settings.GOOGLE_CLOUD_PROJECT or 'Not set'}")
print(f"   └─ Cloud Location: {settings.GOOGLE_CLOUD_LOCATION}")
print(f"   └─ Agent Engine ID: {settings.AGENT_ENGINE_ID or 'Not set'}")
print(f"   └─ Model Armor: {'Enabled' if settings.MODEL_ARMOR_ENABLED else 'Disabled'}")
print(f"   └─ Model Armor Template: {settings.MODEL_ARMOR_TEMPLATE_ID or 'Not set'}")
