from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="GHOSTOPS_", env_file=".env", extra="ignore")

    # Core
    environment: str = "demo"  # demo | production
    database_url: str = "postgresql+psycopg://ghostops:ghostops@localhost:5432/ghostops"
    cors_origins: list[str] = ["http://localhost:3000"]

    # Auth
    jwt_secret: str = "dev-secret-change-me"  # MUST be overridden in production
    jwt_algorithm: str = "HS256"
    access_token_ttl_seconds: int = 1800
    refresh_token_ttl_seconds: int = 7 * 24 * 3600

    # Detection defaults (overridable per org via policies table)
    consecutive_failures: int = 3
    consecutive_recoveries: int = 3
    incident_cooldown_seconds: int = 300
    agent_offline_after_heartbeats: int = 2
    cpu_threshold: float = 90.0
    mem_threshold: float = 90.0
    disk_threshold: float = 90.0

    # Recovery
    recovery_mode: str = "approval_required"  # observe_only | approval_required | controlled_autopilot
    action_timeout_seconds: int = 30
    max_retries: int = 2
    circuit_breaker_threshold: int = 3

    # AI
    ai_provider: str = "ollama"  # ollama | openai | none
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.2"
    openai_base_url: str = ""
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    ai_timeout_seconds: int = 20

    # Agent command channel
    command_poll_seconds: int = 5

    @property
    def is_production(self) -> bool:
        return self.environment == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()
