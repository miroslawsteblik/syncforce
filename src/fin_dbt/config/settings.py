import os
from enum import StrEnum
from functools import lru_cache

from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Environment(StrEnum):
    DEVELOPMENT = "development"
    PRODUCTION = "production"


class AuthMethod(StrEnum):
    OAUTH2 = "oauth2"
    API_KEY = "api_key"
    USER_PASS = "user_pass"  # nosec B105


class PostgresSettings(BaseModel):
    host: str
    port: int
    user: str
    password: str = Field(default_factory=lambda: os.environ.get("PG_VORTEX_PASSWORD", ""))
    database: str

    @property
    def dsn(self) -> str:
        return f"postgresql://{self.user}:{self.password}@{self.host}:{self.port}/{self.database}"


class LoggingSettings(BaseModel):
    level: str = Field(default="INFO")
    format: str = Field(default="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
    log_file: str = Field(default="app.log")


class PathsSettings(BaseModel):
    data_dir: str = Field(default="data")


class Settings(BaseSettings):
    _env_file: str | None = None
    environment: Environment = Environment.DEVELOPMENT
    postgres: PostgresSettings = Field(default_factory=PostgresSettings)
    logging: LoggingSettings = Field(default_factory=LoggingSettings)
    paths: PathsSettings = Field(default_factory=PathsSettings)

    auth_method: AuthMethod = Field(default=AuthMethod.USER_PASS)

    archive_enabled: bool = False

    model_config = SettingsConfigDict(
        env_file=_env_file,
        env_file_encoding="utf-8",
        env_nested_delimiter="__",
        extra="ignore",
    )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
