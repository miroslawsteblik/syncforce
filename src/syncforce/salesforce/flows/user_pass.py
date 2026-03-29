from __future__ import annotations

import logging

import requests

from ..credentials import UserPassCredentials
from .base import BaseAuthFlow
from .token_cache import TokenCache

logger = logging.getLogger(__name__)

_GRANT_TYPE = "password"


class UserPassFlow(BaseAuthFlow):
    """OAuth 2.0 Username-Password flow.

    Suitable for:
      - Internal pipelines running under a service account
      - Development / sandbox environments
      - Scenarios where a Connected App secret is acceptable

    Limitations:
      - Requires IP whitelisting OR a security token suffix on the password
      - Ties execution to a named user's session (audit trail shows that user)
      - Salesforce may deprecate this flow for newer API versions — prefer JWT
        for long-lived headless workloads
    """

    def __init__(self, credentials: UserPassCredentials, timeout: int = 30) -> None:
        self._creds = credentials
        self._timeout = timeout

    def flow_name(self) -> str:
        return "username-password"

    def authenticate(self) -> TokenCache:
        logger.info(
            "UserPassFlow: authenticating %s @ %s",
            self._creds.username,
            self._creds.domain,
        )

        payload = {
            "grant_type": _GRANT_TYPE,
            "client_id": self._creds.consumer_key,
            "client_secret": self._creds.consumer_secret,
            "username": self._creds.username,
            # Salesforce expects password + security_token concatenated
            "password": self._creds.password + self._creds.security_token,
        }

        response = requests.post(
            self._creds.token_url,
            data=payload,
            timeout=self._timeout,
        )

        self._raise_for_auth_error(response)

        body = response.json()
        cache = TokenCache(
            access_token=body["access_token"],
            instance_url=body["instance_url"].rstrip("/"),
        )

        logger.info(
            "UserPassFlow: token acquired — instance=%s remaining=%.0fs",
            cache.instance_url,
            cache.remaining_seconds(),
        )
        return cache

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

        raise AuthenticationError(
            flow="username-password",
            status_code=response.status_code,
            error=error,
            description=description,
        )


class AuthenticationError(Exception):
    def __init__(self, flow: str, status_code: int, error: str, description: str) -> None:
        self.flow = flow
        self.status_code = status_code
        self.error = error
        self.description = description
        super().__init__(f"[{flow}] HTTP {status_code} — {error}: {description}")
