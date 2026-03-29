from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class TokenCache:
    """Holds a Salesforce access token and its metadata."""

    access_token: str
    instance_url: str
    issued_at: float = field(default_factory=time.time)
    ttl_seconds: int = 6600  # 110 min — SF default is 2 h; give 10 min buffer

    # ------------------------------------------------------------------
    # State
    # ------------------------------------------------------------------

    def is_expired(self) -> bool:
        return (time.time() - self.issued_at) >= self.ttl_seconds

    def remaining_seconds(self) -> float:
        return max(0.0, self.ttl_seconds - (time.time() - self.issued_at))

    # ------------------------------------------------------------------
    # Serialisation
    # ------------------------------------------------------------------

    def to_dict(self) -> dict:
        return {
            "access_token": self.access_token,
            "instance_url": self.instance_url,
            "issued_at": self.issued_at,
            "ttl_seconds": self.ttl_seconds,
        }

    @classmethod
    def from_dict(cls, data: dict) -> TokenCache:
        return cls(
            access_token=data["access_token"],
            instance_url=data["instance_url"],
            issued_at=float(data["issued_at"]),
            ttl_seconds=int(data["ttl_seconds"]),
        )

    # ------------------------------------------------------------------
    # Disk persistence
    # ------------------------------------------------------------------

    def save(self, path: Path) -> None:
        path.write_text(json.dumps(self.to_dict()))
        path.chmod(0o600)  # owner read/write only — contains bearer token

    @classmethod
    def load(cls, path: Path) -> TokenCache | None:
        """Return a valid cache from disk, or None if missing / expired / corrupt."""
        if not path.exists():
            return None
        try:
            data = json.loads(path.read_text())
            cache = cls.from_dict(data)
            return None if cache.is_expired() else cache
        except (json.JSONDecodeError, KeyError, TypeError, ValueError):
            path.unlink(missing_ok=True)
            return None

    def __repr__(self) -> str:
        return f"TokenCache(instance_url={self.instance_url!r}, remaining={self.remaining_seconds():.0f}s)"
