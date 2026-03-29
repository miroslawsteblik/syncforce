from __future__ import annotations

import logging
import threading
from pathlib import Path

from .credentials import JWTCredentials, UserPassCredentials
from .flows.base import BaseAuthFlow
from .flows.jwt_bearer import JWTBearerFlow
from .flows.token_cache import TokenCache
from .flows.user_pass import UserPassFlow

logger = logging.getLogger(__name__)


class SalesforceAuthenticator:
    """Authenticates against Salesforce and manages the resulting token.

    Supports:
      - Username/Password flow  (UserPassCredentials)
      - JWT Bearer flow         (JWTCredentials)

    Token lifecycle:
      - In-memory cache is always checked first
      - Optional disk cache survives process restarts (useful for pipelines)
      - Thread-safe: a lock prevents concurrent re-authentication races
      - Call .invalidate() to force a fresh token on next access

    Usage::

        # JWT (recommended for production)
        auth = SalesforceAuthenticator.from_jwt(
            credentials=JWTCredentials(
                username=os.environ["SF_USER"],
                consumer_key=os.environ["SF_CONSUMER_KEY"],
                private_key_path=Path("/secrets/sf_private.pem"),
            )
        )

        # Username/password (dev / sandbox)
        auth = SalesforceAuthenticator.from_userpass(
            credentials=UserPassCredentials(
                username=os.environ["SF_USER"],
                password=os.environ["SF_PASS"],
                security_token=os.environ["SF_TOKEN"],
                consumer_key=os.environ["SF_CONSUMER_KEY"],
                consumer_secret=os.environ["SF_CONSUMER_SECRET"],
            )
        )

        token, instance_url = auth.get_token()
    """

    def __init__(
        self,
        flow: BaseAuthFlow,
        *,
        cache_to_disk: bool = False,
        cache_dir: Path,
        cache_filename: str | None = None,
    ) -> None:
        self._flow = flow
        self._lock = threading.Lock()
        self._memory_cache: TokenCache | None = None

        # Disk cache
        self._cache_to_disk = cache_to_disk
        if cache_to_disk:
            name = cache_filename or f".sf_token_{flow.flow_name()}.json"
            self._cache_path: Path | None = cache_dir / name
        else:
            self._cache_path = None

    # ------------------------------------------------------------------
    # Factory constructors
    # ------------------------------------------------------------------

    @classmethod
    def from_userpass(
        cls,
        credentials: UserPassCredentials,
        *,
        cache_to_disk: bool = False,
        cache_dir: Path,
        timeout: int = 30,
    ) -> SalesforceAuthenticator:
        flow = UserPassFlow(credentials, timeout=timeout)
        name = f".sf_token_userpass_{credentials.username}.json"
        return cls(
            flow,
            cache_to_disk=cache_to_disk,
            cache_dir=cache_dir,
            cache_filename=name,
        )

    @classmethod
    def from_jwt(
        cls,
        credentials: JWTCredentials,
        *,
        cache_to_disk: bool = False,
        cache_dir: Path,
        timeout: int = 30,
    ) -> SalesforceAuthenticator:
        flow = JWTBearerFlow(credentials, timeout=timeout)
        name = f".sf_token_jwt_{credentials.username}.json"
        return cls(
            flow,
            cache_to_disk=cache_to_disk,
            cache_dir=cache_dir,
            cache_filename=name,
        )

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def get_token(self) -> tuple[str, str]:
        """Return (access_token, instance_url) — re-authenticating if needed.

        Thread-safe. Multiple callers will not trigger concurrent auth round-trips.
        """
        with self._lock:
            cache = self._resolve_cache()
            if cache:
                logger.debug(
                    "Authenticator[%s]: using cached token (%.0fs remaining)",
                    self._flow.flow_name(),
                    cache.remaining_seconds(),
                )
                return cache.access_token, cache.instance_url

            return self._do_authenticate()

    def invalidate(self) -> None:
        """Discard the current token. The next call to get_token() will re-auth."""
        with self._lock:
            self._memory_cache = None
            if self._cache_path and self._cache_path.exists():
                self._cache_path.unlink(missing_ok=True)
            logger.info("Authenticator[%s]: token invalidated", self._flow.flow_name())

    @property
    def flow_name(self) -> str:
        return self._flow.flow_name()

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _resolve_cache(self) -> TokenCache | None:
        """Return a valid in-memory or disk cache, populating memory from disk when found."""
        # 1. Memory wins — fastest path
        if self._memory_cache and not self._memory_cache.is_expired():
            return self._memory_cache

        # 2. Try disk cache (survives restarts)
        if self._cache_path:
            disk_cache = TokenCache.load(self._cache_path)
            if disk_cache:
                self._memory_cache = disk_cache  # promote to memory
                return disk_cache

        return None

    def _do_authenticate(self) -> tuple[str, str]:
        logger.info("Authenticator[%s]: issuing new token", self._flow.flow_name())
        cache = self._flow.authenticate()
        self._memory_cache = cache
        if self._cache_to_disk and self._cache_path:
            cache.save(self._cache_path)
        return cache.access_token, cache.instance_url
