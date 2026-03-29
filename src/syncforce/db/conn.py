from dataclasses import dataclass
from typing import Any

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Connection, Engine

from ..config.settings import Settings
from ..utils.logging import get_logger

logger = get_logger(__name__)


@dataclass
class PostgresConfig:
    pool_size: int = 10
    max_overflow: int = 20
    pool_pre_ping: bool = True
    pool_recycle: int = 1800
    pool_use_lifo: bool = True
    echo: bool = False
    connect_timeout: int = 10
    sslmode: str = "require"


class PostgresAuthenticator:
    """Handles authentication credentials and creates the DSN string."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def get_dsn(self) -> str:
        """Safely constructs the database URL with escaped credentials."""
        from sqlalchemy.engine.url import URL

        pg = self.settings.postgres
        url = URL.create(
            drivername="postgresql+psycopg2",
            username=pg.user,
            password=pg.password.get_secret_value() if pg.password else None,
            host=pg.host,
            port=pg.port,
            database=pg.database,
        )
        return url.render_as_string(hide_password=False)


class PostgresConnectionManager:
    """Manages the database connection pool using SQLAlchemy."""

    def __init__(self, authenticator: PostgresAuthenticator, config: PostgresConfig | None = None) -> None:
        self.authenticator = authenticator
        self.config = config or PostgresConfig()

        self._engine: Engine | None = None
        self._conn: Connection | None = None

    @property
    def engine(self) -> Engine:
        if self._engine is None:
            config_dict = self.config.__dict__.copy()
            connect_args = {}
            if "connect_timeout" in config_dict:
                connect_args["connect_timeout"] = config_dict.pop("connect_timeout")
            if "sslmode" in config_dict:
                connect_args["sslmode"] = config_dict.pop("sslmode")

            self._engine = create_engine(self.authenticator.get_dsn(), connect_args=connect_args, **config_dict)
        return self._engine

    def connect(self) -> Connection:
        """Yields a new connection from the engine."""
        logger.info("connection", status="connecting")
        return self.engine.connect()

    def disconnect(self) -> None:
        """Closes the engine and disposes of the connection pool."""
        if self._engine is not None:
            self._engine.dispose()
            logger.info("connection", status="closed")
            self._engine = None

    def execute(self, query: str, parameters: dict[str, Any] | None = None) -> None:
        """Helper to quickly execute a query."""
        with self.connect() as conn:
            conn.execute(text(query), parameters or {})
            conn.commit()

    def __enter__(self) -> Connection:
        self._conn = self.connect()
        return self._conn

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:  # noqa: ANN401
        if self._conn is not None:
            self._conn.close()
            self._conn = None
