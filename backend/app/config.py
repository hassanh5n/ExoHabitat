from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

DATA_DIR = Path(__file__).resolve().parent / "data"
CURATED_WORLDS = DATA_DIR / "curated_worlds.json"
CATALOG_ITEMS = DATA_DIR / "catalog_items.json"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=DATA_DIR.parents[1] / ".env", extra="ignore")

    llm_base_url: str = "https://generativelanguage.googleapis.com/v1beta/openai/"
    llm_api_key: SecretStr = SecretStr("")
    llm_model: str = "gemini-3.8-flash"
    llm_fallback_model: str = "gemini-3.5-flash-lite"
    eval_ipv4_only: bool = False
    sqlite_path: str | None = None
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000,https://exohabitat.vercel.app"

    @property
    def api_key(self) -> str:
        return self.llm_api_key.get_secret_value().strip()
