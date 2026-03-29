from __future__ import annotations

import logging
import time
import uuid

import requests

from ..credentials import JWTCredentials
from ..flows.base import BaseAuthFlow
from .token_cache import TokenCache

logger = logging.getLogger(__name__)

_GRANT_TYPE = "urn:ietf:params:oauth:grant-type:jwt-bearer"


class JWTBearerFlow(BaseAuthFlow):
    """OAuth 2.0 JWT Bearer (server-to-server) flow.

    Suitable for:
      - Headless production pipelines (no user interaction)
      - Scheduled / daemon processes
      - Multi-org scenarios where managing passwords is impractical
      - Compliance environments where shared secrets must be avoided

    Prerequisites on the Salesforce side:
      1. Connected App with OAuth + "Use digital signatures" enabled
      2. Public certificate (.crt) uploaded to the Connected App
      3. Either "Admin approved users" policy, or the running user
         pre-authorised via the Connected App's "Manage Profiles/Permission Sets"

    Key differences vs UserPass:
      - Private key never leaves your server — only the signed JWT is sent
      - No security token needed
      - No user password stored anywhere
      - JWT assertion window is max 3 minutes (enforced by Salesforce)
    """

    def __init__(self, credentials: JWTCredentials, timeout: int = 30) -> None:
        self._creds = credentials
        self._timeout = timeout
        self._private_key = self._load_private_key()

    def flow_name(self) -> str:
        return "jwt-bearer"

    def authenticate(self) -> TokenCache:
        logger.info(
            "JWTBearerFlow: authenticating %s @ %s",
            self._creds.username,
            self._creds.domain,
        )

        assertion = self._build_jwt()  # JWT value

        response = requests.post(
            self._creds.token_url,
            data={
                "grant_type": _GRANT_TYPE,
                "assertion": assertion,
            },
            timeout=self._timeout,
        )

        self._raise_for_auth_error(response)

        body = response.json()
        cache = TokenCache(
            access_token=body["access_token"],
            instance_url=body["instance_url"].rstrip("/"),
        )

        logger.info(
            "JWTBearerFlow: token acquired — instance=%s remaining=%.0fs",
            cache.instance_url,
            cache.remaining_seconds(),
        )
        return cache

    # ------------------------------------------------------------------
    # JWT construction
    # ------------------------------------------------------------------

    def _build_jwt(self) -> str:
        """Build and sign a JWT assertion per the Salesforce JWT Bearer spec.

        Spec: https://help.salesforce.com/s/articleView?id=xcloud.remoteaccess_oauth_jwt_flow.htm&type=5
        """
        try:
            import jwt as pyjwt  # PyJWT
        except ImportError as exc:
            raise ImportError("PyJWT is required for JWTBearerFlow: pip install PyJWT cryptography") from exc

        now = int(time.time())
        claims = {
            "iss": self._creds.consumer_key,  # Connected App client_id
            "sub": self._creds.username,  # SF username to impersonate
            "aud": self._creds.audience,  # https://login.salesforce.com
            "exp": now + self._creds.token_expiry_seconds,
            "jti": str(uuid.uuid4()),  # prevents replay attacks
        }

        token: str = pyjwt.encode(
            payload=claims,
            key=self._private_key,
            algorithm="RS256",
        )
        return token

    def _load_private_key(self) -> str:
        path = self._creds.private_key_path
        if not path.exists():
            raise FileNotFoundError(f"JWTBearerFlow: private key not found at {path}")
        if not path.is_file():
            raise ValueError(f"JWTBearerFlow: expected a file at {path}, got something else")
        # Restrict read permissions check — warn if too permissive
        mode = path.stat().st_mode & 0o777
        if mode & 0o077:  # group or other has any access
            logger.warning(
                "JWTBearerFlow: private key %s has permissive permissions (%o). Recommend: chmod 600 %s",
                path,
                mode,
                path,
            )
        return path.read_text()

    # ------------------------------------------------------------------

    @staticmethod
    def _raise_for_auth_error(response: requests.Response) -> None:
        if response.ok:
            return
        try:
            body = response.json()
            error = body.get("error", "unknown_error")
            description = body.get("error_description", response.text)
        except ValueError:
            error = "parse_error"
            description = response.text

        raise JWTAuthenticationError(
            status_code=response.status_code,
            error=error,
            description=description,
        )


class JWTAuthenticationError(Exception):
    def __init__(self, status_code: int, error: str, description: str) -> None:
        self.status_code = status_code
        self.error = error
        self.description = description
        super().__init__(f"[jwt-bearer] HTTP {status_code} — {error}: {description}")
