import os
import tempfile
from enum import StrEnum
from pathlib import Path
from typing import Self

from pydantic import BaseModel, Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Environment(StrEnum):
    DEVELOPMENT = "development"
    PRODUCTION = "production"


class AuthMethod(StrEnum):
    OAUTH2 = "oauth2"
    API_KEY = "api_key"
    USER_PASS = "user_pass"  # nosec B105
    JWT = "jwt"


class PostgresSettings(BaseModel):
    host: str
    port: int
    user: str
    password: SecretStr = Field(default_factory=lambda: SecretStr(os.environ.get("PG_VORTEX_PASSWORD", "")))
    database: str
    echo: bool = Field(default=False)
    pool_size: int = Field(5)
    max_overflow: int = Field(10)
    pool_timeout: int = Field(30)
    pool_recycle: int = Field(3600)
    sslmode: str = "require"


class LoggingSettings(BaseModel):
    level: str = Field(default="INFO")
    log_file: str = Field(default="app.log")
    logs_dir: Path = Field(default=Path("logs"))


class PathsSettings(BaseModel):
    data_dir: Path = Field(default=Path("data"))
    base_dir: Path = Field(default=Path("data"))
    queries_dir: Path = Field(default=Path("queries"))
    tmp_dir: Path | None = None

    @model_validator(mode="after")
    def validate_paths(self) -> Self:
        if not self.base_dir.exists():
            raise FileNotFoundError(f"Base directory not found: {self.base_dir}")
        if not self.queries_dir.exists():
            raise FileNotFoundError(f"Queries directory not found: {self.queries_dir}")
        return self

    @model_validator(mode="after")
    def set_tmp_dir(self) -> Self:
        if self.tmp_dir is None:
            self.tmp_dir = Path(tempfile.gettempdir())
        return self


class SalesforceSettings(BaseModel):
    auth_method: AuthMethod = Field(default=AuthMethod.USER_PASS)
    # user pass flow
    username: str
    password: SecretStr = Field(default_factory=lambda: SecretStr(os.environ.get("SF_PASSWORD", "")))
    security_token: SecretStr = Field(default_factory=lambda: SecretStr(os.environ.get("SF_SECURITY_TOKEN", "")))
    # JWT Bearer flow
    consumer_key: SecretStr = Field(default_factory=lambda: SecretStr(os.environ.get("SF_CONSUMER_KEY", "")))
    private_key_path: Path = Field(default=Path("private.pem"))
    # oauth2 flow
    # client_id: SecretStr = Field(default_factory=lambda: SecretStr(os.environ.get("SF_CLIENT_ID", "")))
    consumer_secret: SecretStr = Field(default_factory=lambda: SecretStr(os.environ.get("SF_CONSUMER_SECRET", "")))
    # common
    domain: str = Field(default="test")
    # token_url: str = Field(default="https://login.salesforce.com/services/oauth2/token")

    token_expiry_seconds: int = Field(default=180)
    # audience: str = Field(default="https://login.salesforce.com")
    api_version: str = Field(default="66.0")

    @model_validator(mode="after")
    def validate_auth_method(self) -> Self:
        if self.auth_method == AuthMethod.USER_PASS:
            if not self.username or not self.password or not self.security_token:
                raise ValueError("Missing required fields for user_pass auth method")
        elif self.auth_method == AuthMethod.JWT:
            if not self.consumer_key or not self.private_key_path:
                raise ValueError("Missing required fields for jwt auth method")
        # elif self.auth_method == AuthMethod.OAUTH2:
        #     if not self.client_id or not self.client_secret:
        #         raise ValueError("Missing required fields for oauth2 auth method")
        else:
            raise ValueError(f"Unknown auth method: {self.auth_method}")
        return self


class Settings(BaseSettings):
    # _env_file: str | None = None
    environment: Environment = Environment.DEVELOPMENT
    postgres: PostgresSettings = Field(default_factory=PostgresSettings)
    logging: LoggingSettings = Field(default_factory=LoggingSettings)
    paths: PathsSettings = Field(default_factory=PathsSettings)

    salesforce: SalesforceSettings = Field(default_factory=SalesforceSettings)

    archive_enabled: bool = False

    model_config = SettingsConfigDict(
        env_file=(".env", ".env.prod"),
        env_file_encoding="utf-8",
        env_nested_delimiter="__",
        extra="ignore",
    )


# @lru_cache(maxsize=1)
# def get_settings() -> Settings:
#     return Settings()
