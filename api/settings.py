"""App settings from environment variables (and .env locally). Names match .env.example."""

from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    data_dir: Path = Path("/data")
    database_url: str = "postgresql://mockups:mockups@postgres:5432/mockups"
    redis_url: str = "redis://redis:6379/0"
    internal_api_token: SecretStr = SecretStr("")  # web -> api
    # the platform admins' Google accounts, comma-separated; until step 2 of WORKSPACES_PLAN.md they work in Funky's
    # workspace, and no one else gets in
    admin_emails: str = ""
    # Funky's library folder, read once by migration 0009: since then each workspace has its own (Workspace)
    mockups_folder_id: str = ""
    testset_folder_id: str = ""
    # Service-account key: base64 JSON in production, a file locally (secrets/drive-sa.json).
    google_sa_json_b64: SecretStr = SecretStr("")
    google_application_credentials: Path = Path("secrets/drive-sa.json")

    # AI provider for vision and image models (HANDOVER §4.8) and SAM 3 on fal.ai.
    ai_provider: str = "kie"
    ai_vision_model: str = "gemini-4-hydrogen,gemini-3-6-flash,gemini-4-neon"  # tried in order
    # writes the Shopify text, tried in order (Hydrogen: owner, 19 Dec 2026); empty: the vision models
    ai_copy_model: str = "gemini-4-hydrogen,gemini-4-neon"
    ai_image_model: str = "nano-banana-2-1"
    kie_api_key: SecretStr = SecretStr("")
    fal_key: SecretStr = SecretStr("")

    # Saving to Drive (HANDOVER §9): the OAuth client, and the key that encrypts the stored refresh token.
    auth_google_id: str = ""
    auth_google_secret: SecretStr = SecretStr("")
    app_encryption_key: SecretStr = SecretStr("")


@lru_cache
def get_settings() -> Settings:
    return Settings()
