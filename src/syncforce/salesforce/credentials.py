from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class UserPassCredentials:
    """Credentials for the Username + Password OAuth flow."""

    username: str
    password: str
    security_token: str
    consumer_key: str | None = None
    consumer_secret: str | None = None
    domain: str = "login"  # "login" → production | "test" → sandbox

    @property
    def token_url(self) -> str:
        return f"https://{self.domain}.salesforce.com/services/oauth2/token"


@dataclass(frozen=True)
class JWTCredentials:
    """Credentials for the JWT Bearer (server-to-server) OAuth flow.

    Requires a Connected App with:
      - OAuth enabled
      - "Use digital signatures" enabled
      - The public certificate uploaded to the app
      - Pre-authorized users (or the "Admin approved users" policy)
    """

    username: str
    consumer_key: str  # Connected App client_id
    private_key_path: Path  # Path to RSA private key (.pem)
    domain: str = "login"  # "login" | "test"
    token_expiry_seconds: int = 180  # SF enforces max 3 min for the JWT assertion

    @property
    def token_url(self) -> str:
        return f"https://{self.domain}.salesforce.com/services/oauth2/token"

    @property
    def audience(self) -> str:
        return f"https://{self.domain}.salesforce.com"
