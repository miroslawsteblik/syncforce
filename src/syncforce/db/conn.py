from collections.abc import Generator
from contextlib import contextmanager
from types import TracebackType
from typing import Any, Protocol

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Connection, Engine

from ..config.settings import PostgresSettings, Settings
from ..utils.logging import get_logger

logger = get_logger(__name__)


class DatabaseConnectionManager(Protocol):
    @property
    def engine(self) -> Engine: ...

    @contextmanager
    def connect(self) -> Generator[Connection]: ...

    def dispose(self) -> None: ...

    def __enter__(self) -> "DatabaseConnectionManager": ...

    def __exit__(
        self, exc_type: type[BaseException] | None, exc_val: BaseException | None, exc_tb: TracebackType | None
    ) -> None: ...


# @dataclass
# class PostgresConfig:
#     pool_size: int = 10
#     max_overflow: int = 20
#     pool_pre_ping: bool = True
#     pool_recycle: int = 1800
#     pool_use_lifo: bool = True
#     echo: bool = False
#     connect_timeout: int = 10
#     sslmode: str = "require"


class PostgresConnectionManager:
    """Manages the database connection pool using SQLAlchemy."""

    def __init__(self, settings: Settings) -> None:
        self._engine: Engine | None = None
        self._conn: Connection | None = None
        self._settings: Settings = settings

    def get_dsn(self) -> str:
        """Safely constructs the database URL with escaped credentials."""
        from sqlalchemy.engine.url import URL

        pg: PostgresSettings = self._settings.postgres

        url = URL.create(
            drivername="postgresql+psycopg2",
            username=pg.user,
            password=pg.password.get_secret_value() if pg.password else None,
            host=pg.host,
            port=pg.port,
            database=pg.database,
        )
        return url.render_as_string(hide_password=False)

    @property
    def engine(self) -> Engine:
        pg: PostgresSettings = self._settings.postgres

        if self._engine is None:
            self._engine: Engine = create_engine(
                self.get_dsn(),
                echo=pg.echo,
                max_overflow=pg.max_overflow,
                pool_timeout=pg.pool_timeout,
                pool_recycle=pg.pool_recycle,
                pool_pre_ping=True,
            )
        return self._engine

    @contextmanager
    def connect(self) -> Generator[Connection]:
        """Yields a managed connection with automatic commit/rollback."""
        conn = self.engine.connect()
        logger.info("connection", status="connecting")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
            logger.info("connection", status="closed")

    def dispose(self) -> None:
        """Disposes of the connection pool."""
        if self._engine is not None:
            self._engine.dispose()
            self._engine = None

    def execute(self, query: str, parameters: dict[str, Any] | None = None) -> None:
        with self.connect() as conn:
            conn.execute(text(query), parameters or {})

    def __enter__(self) -> "PostgresConnectionManager":
        return self  # manager lifecycle, not connection lifecycle

    def __exit__(
        self, exc_type: type[BaseException] | None, exc_val: BaseException | None, exc_tb: TracebackType | None
    ) -> None:
        self.dispose()
