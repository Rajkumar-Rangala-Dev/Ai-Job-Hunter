"""
app/core/config.py
Centralised settings — all env vars live here, validated at startup.
"""
from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Core
    app_name: str = "AI Job Hunter"
    app_env: str = "development"
    secret_key: str = "change-me"
    debug: bool = False

    # Database
    database_url: str = "sqlite:///./data/jobs.db"

    # AI / LLM
    groq_api_key: str = ""
    groq_model: str = "llama3-70b-8192"
    openrouter_api_key: str = ""
    openrouter_model: str = "mistralai/mistral-7b-instruct:free"

    # Job sources
    remoteok_enabled: bool = True
    wwr_enabled: bool = True
    adzuna_enabled: bool = False
    adzuna_app_id: str = ""
    adzuna_app_key: str = ""
    themuse_enabled: bool = True

    # Matching
    match_threshold: int = 80
    max_jobs_per_day: int = 25
    hours_lookback: int = 24

    # Scheduler
    cron_hour: int = 8
    cron_minute: int = 0

    # Paths
    resume_dir: str = "./data/resumes"
    log_dir: str = "./logs"

    @property
    def resume_path(self) -> Path:
        p = Path(self.resume_dir)
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def log_path(self) -> Path:
        p = Path(self.log_dir)
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def has_groq(self) -> bool:
        return bool(self.groq_api_key)

    @property
    def has_openrouter(self) -> bool:
        return bool(self.openrouter_api_key)


@lru_cache
def get_settings() -> Settings:
    return Settings()
