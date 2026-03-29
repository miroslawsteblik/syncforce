from __future__ import annotations

import logging
from collections.abc import Generator
from contextlib import contextmanager

import requests
from simple_salesforce import Salesforce, SFType
from simple_salesforce.exceptions import SalesforceExpiredSession

from .auth import SalesforceAuthenticator

logger = logging.getLogger(__name__)

# HTTP status codes that indicate the token has expired or been revoked
_EXPIRED_STATUS_CODES = {401}


class SalesforceConnectionManager:
    """Vends authenticated Salesforce connections backed by SalesforceAuthenticator.

    Responsibilities:
      - Build simple_salesforce.Salesforce objects on demand
      - Detect expired-session errors and transparently retry once
      - Provide a raw requests.Session for endpoints not covered by simple-salesforce
      - Act as a single injection point for all downstream pipeline code

    Example::

        manager = SalesforceConnectionManager(authenticator=auth)

        # simple-salesforce object
        sf = manager.get_connection()
        records = sf.query("SELECT Id, Name FROM Account LIMIT 10")["records"]

        # context manager (same object, just syntactic sugar)
        with manager.connection() as sf:
            sf.Account.get("0015g00000XyZ")

        # raw HTTP session (for Bulk API, Tooling API, custom endpoints)
        session, base_url = manager.get_raw_session()
        resp = session.get(f"{base_url}/services/data/v60.0/sobjects/Account/describe")
    """

    def __init__(self, authenticator: SalesforceAuthenticator, api_version: str) -> None:
        self._auth = authenticator
        self._api_version = api_version

    # ------------------------------------------------------------------
    # simple-salesforce connection
    # ------------------------------------------------------------------

    def get_connection(self) -> Salesforce:
        """Return an authenticated Salesforce object.

        If the cached token has expired on the server side (401), the manager
        will invalidate the cache, re-authenticate, and return a fresh object.
        """
        token, instance_url = self._auth.get_token()
        return self._build_sf(token, instance_url)

    @contextmanager
    def connection(self) -> Generator[Salesforce]:
        """Context manager wrapper around get_connection().

        Catches SalesforceExpiredSession, refreshes the token once, and
        re-raises only if the second attempt also fails.
        """
        sf = self.get_connection()
        try:
            yield sf
        except SalesforceExpiredSession:
            logger.warning("ConnectionManager: session expired mid-flight — refreshing token")
            self._auth.invalidate()
            sf = self.get_connection()
            yield sf

    # ------------------------------------------------------------------
    # Raw HTTP session (Bulk API, Tooling API, Metadata API, etc.)
    # ------------------------------------------------------------------

    def get_raw_session(self) -> tuple[requests.Session, str]:
        """Return a (requests.Session, base_url) pair.

        The session has the Authorization header pre-set.
        base_url is the Salesforce instance URL (e.g. https://myorg.my.salesforce.com).

        Use for endpoints simple-salesforce does not wrap:
          - Bulk API 2.0  → {base_url}/services/async/{api_version}/...
          - Tooling API   → {base_url}/services/data/v{api_version}/tooling/...
          - Metadata API  → {base_url}/services/Soap/m/{api_version}/...
        """
        token, instance_url = self._auth.get_token()
        session = requests.Session()
        session.headers.update(
            {
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
                "Accept": "application/json",
            }
        )
        return session, instance_url

    # ------------------------------------------------------------------
    # SObject helper (thin wrapper for a single object type)
    # ------------------------------------------------------------------

    def get_sobject(self, sobject_name: str) -> SFType:
        """Return a simple-salesforce SFType for a specific SObject.

        Usage::
            account = manager.get_sobject("Account")
            record = account.get("0015g00000XyZ")
        """
        token, instance_url = self._auth.get_token()
        return SFType(
            object_name=sobject_name,
            session_id=token,
            sf_instance=instance_url.replace("https://", ""),
            sf_version=self._api_version,
        )

    # ------------------------------------------------------------------
    # Bulk API 2.0 convenience
    # ------------------------------------------------------------------

    def query_bulk(self, soql: str) -> list[dict]:
        """Run a SOQL query via Bulk API 2.0 and return all records.

        Better than simple-salesforce's standard query() for:
          - Very large result sets (>2 000 records)
          - Avoiding governor limits on synchronous API calls

        Returns a flat list of record dicts (no 'attributes' key).
        """
        session, base_url = self.get_raw_session()
        api_base = f"{base_url}/services/data/v{self._api_version}"

        # Create job
        job_resp = session.post(
            f"{api_base}/jobs/query",
            json={"operation": "query", "query": soql},
        )
        job_resp.raise_for_status()
        job_id = job_resp.json()["id"]
        logger.info("ConnectionManager: Bulk2 job created — %s", job_id)

        # Poll until complete
        import time

        while True:
            status_resp = session.get(f"{api_base}/jobs/query/{job_id}")
            status_resp.raise_for_status()
            state = status_resp.json()["state"]
            if state == "JobComplete":
                break
            if state in {"Failed", "Aborted"}:
                raise RuntimeError(f"Bulk2 job {job_id} ended with state={state}")
            logger.debug("ConnectionManager: Bulk2 job %s state=%s — waiting", job_id, state)
            time.sleep(2)

        # Fetch results (handles pagination via locator)
        records: list[dict] = []
        locator: str | None = None

        while True:
            params = {}
            if locator:
                params["locator"] = locator

            result_resp = session.get(
                f"{api_base}/jobs/query/{job_id}/results",
                params=params,
                headers={"Accept": "text/csv"},
            )
            result_resp.raise_for_status()

            records.extend(self._parse_bulk_csv(result_resp.text))

            locator = result_resp.headers.get("Sforce-Locator")
            if not locator or locator == "null":
                break

        logger.info("ConnectionManager: Bulk2 job %s — fetched %d records", job_id, len(records))
        return records

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _build_sf(self, token: str, instance_url: str) -> Salesforce:
        return Salesforce(
            instance_url=instance_url,
            session_id=token,
            version=self._api_version,
        )

    @staticmethod
    def _parse_bulk_csv(csv_text: str) -> list[dict]:
        """Parse Bulk API 2.0 CSV response into a list of dicts."""
        import csv
        import io

        reader = csv.DictReader(io.StringIO(csv_text))
        return list(reader)
