from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field
from pathlib import Path
from typing import Optional


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "umbo-gumbo-track-scribe"
    cache_dir: Path = Field(default=Path.home() / ".cache" / "umbo-gumbo-track-scribe")
    mvsep_base_url: str = "https://mvsep.com"
    mvsep_algorithms_path: str = "/api/app/algorithms"
    mvsep_create_path: str = "/api/separation/create"
    mvsep_get_path: str = "/api/separation/get"
    mvsep_api_token: Optional[str] = Field(default=None, env="MVSEP_API_TOKEN")


settings = Settings()
settings.cache_dir.mkdir(parents=True, exist_ok=True)

MVSEP_TOKEN_PATH = settings.cache_dir / "secrets" / "mvsep_api_token.txt"
MVSEP_TOKEN_PATH.parent.mkdir(parents=True, exist_ok=True)


def _read_cached_token() -> Optional[str]:
    if not MVSEP_TOKEN_PATH.exists():
        return None
    token = MVSEP_TOKEN_PATH.read_text(encoding="utf-8").strip()
    return token or None


def persist_mvsep_api_token(token: Optional[str]) -> None:
    cleaned = (token or "").strip()
    if not cleaned:
        if MVSEP_TOKEN_PATH.exists():
            MVSEP_TOKEN_PATH.unlink()
        return
    MVSEP_TOKEN_PATH.write_text(cleaned, encoding="utf-8")


def ensure_mvsep_token_loaded() -> None:
    if settings.mvsep_api_token:
        persist_mvsep_api_token(settings.mvsep_api_token)
        return
    cached = _read_cached_token()
    if cached:
        settings.mvsep_api_token = cached


ensure_mvsep_token_loaded()
