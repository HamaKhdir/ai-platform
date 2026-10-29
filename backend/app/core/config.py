from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL

# ai-platform/ (فۆڵدەری سەرەکی، کە .env ی تێدایە)
ROOT_DIR = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ROOT_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    log_level: str = "INFO"
    app_env: Literal["dev", "prod"]

    postgres_user: str
    postgres_password: SecretStr
    postgres_db: str
    postgres_host: str = "localhost"
    postgres_port: int = 5433

    app_runtime_user: str = "app_runtime"
    app_runtime_password: SecretStr

    redis_host: str = "localhost"
    redis_port: int = 6380
    redis_db: int = 0
    redis_password: SecretStr
    openai_api_key: SecretStr
    openai_base_url: str = "https://api.openai.com/v1"
    openai_embedding_model: str = "text-embedding-3-small"
    chunk_tokens: int = 500
    chunk_overlap: int = 75
    purge_enabled: bool = True
    purge_interval_seconds: int = 3600
    max_document_chars: int = 200_000
    embedder_provider: Literal["openai", "fake"] = "openai"
    llm_provider: Literal["openai", "fake"] = "openai"
    llm_model: str = "gpt-4.1-mini"
    llm_max_output_tokens: int = Field(default=500, ge=1, le=2000)
    ask_min_score: float = Field(default=0.25, ge=0.0, le=1.0)
    ask_max_k: int = Field(default=8, ge=1, le=20)
    monthly_question_limit: int = Field(default=500, ge=1)
    login_returns_tokens: bool = True
    file_store: Literal["local", "azure"] = "local"
    file_store_path: str = "/data/uploads"
    forwarded_allow_ips: str = "127.0.0.1"
    cookie_auth_path: str = "/auth"
    access_cookie_max_age: int = 900
    refresh_cookie_max_age: int = 2_592_000

    jwt_secret: SecretStr

    @model_validator(mode="after")
    def _validate_settings(self) -> "Settings":
        if self.app_env == "prod" and self.embedder_provider == "fake":
            raise ValueError("embedder_provider=fake is not allowed in prod")
        if self.app_env == "prod" and self.llm_provider == "fake":
            raise ValueError("llm_provider=fake is not allowed in prod")
        if self.app_env == "prod" and self.login_returns_tokens:
            raise ValueError("login_returns_tokens=true is not allowed in prod")
        if self.app_env == "prod" and self.file_store == "local":
            raise ValueError("file_store=local is not allowed in prod")
        if not self.cookie_auth_path.startswith("/") or (
            len(self.cookie_auth_path) > 1 and self.cookie_auth_path.endswith("/")
        ):
            raise ValueError("cookie_auth_path must start with / and not end with /")
        import ipaddress

        for item in (h.strip() for h in self.forwarded_allow_ips.split(",")):
            if item == "*" and self.app_env == "prod":
                raise ValueError("forwarded_allow_ips=* is not allowed in prod")
            if item != "*":
                try:
                    ipaddress.ip_network(item, strict=False)
                except ValueError:
                    raise ValueError(f"invalid forwarded_allow_ips entry: {item!r}") from None
        return self

    @property
    def runtime_database_url(self) -> URL:
        return URL.create(
            drivername="postgresql+asyncpg",
            username=self.app_runtime_user,
            password=self.app_runtime_password.get_secret_value(),
            host=self.postgres_host,
            port=self.postgres_port,
            database=self.postgres_db,
        )

    @property
    def admin_database_url(self) -> URL:
        return self.database_url

    @property
    def database_url(self) -> URL:
        return URL.create(
            drivername="postgresql+asyncpg",
            username=self.postgres_user,
            password=self.postgres_password.get_secret_value(),
            host=self.postgres_host,
            port=self.postgres_port,
            database=self.postgres_db,
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
