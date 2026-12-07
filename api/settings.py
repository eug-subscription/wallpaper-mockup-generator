"""App settings from environment variables (and .env locally). Names match .env.example."""

from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    data_dir: Path = Path("/data")
    redis_url: str = "redis://redis:6379/0"
    mockups_folder_id: str = ""
    testset_folder_id: str = ""
    # Service-account key: base64 JSON in production, a file locally (secrets/drive-sa.json).
    google_sa_json_b64: SecretStr = SecretStr("")
    google_application_credentials: Path = Path("secrets/drive-sa.json")


@lru_cache
def get_settings() -> Settings:
    return Settings()
