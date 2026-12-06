"""Application configuration loaded from environment variables and .env."""

from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
UPLOADS_DIR = BASE_DIR / "uploads"
DATA_DIR.mkdir(parents=True, exist_ok=True)
UPLOADS_DIR.mkdir(parents=True, exist_ok=True)


class Settings(BaseSettings):
    """Runtime settings for Cold Email AI."""

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_host: str = "127.0.0.1"
    app_port: int = 8000
    database_url: str = f"sqlite:///{(DATA_DIR / 'ceai.db').as_posix()}"

    ai_provider: str = "auto"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"

    gmail_credentials_file: str = "credentials.json"
    gmail_token_file: str = "token.json"
    gmail_label_sent: str = "ColdEmail/Sent"
    gmail_label_opportunities: str = "ColdEmail/Opportunities"

    daily_send_limit: int = 30
    company_cooldown_days: int = 60
    dry_run_mode: bool = True


settings = Settings()
