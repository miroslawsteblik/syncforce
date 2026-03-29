import tempfile
from pathlib import Path

from syncforce.config.settings import AuthMethod, Settings

from .auth import SalesforceAuthenticator
from .conn import SalesforceConnectionManager
from .credentials import JWTCredentials, UserPassCredentials


def build_userpass_manager(settings: Settings) -> SalesforceConnectionManager:

    credentials = UserPassCredentials(
        username=settings.salesforce.username,
        password=settings.salesforce.password.get_secret_value(),
        security_token=settings.salesforce.security_token.get_secret_value(),
        consumer_key=settings.salesforce.consumer_key.get_secret_value(),
        consumer_secret=settings.salesforce.consumer_secret.get_secret_value(),
        domain=settings.salesforce.domain,
    )

    auth = SalesforceAuthenticator.from_userpass(
        credentials=credentials,
        cache_to_disk=True,
        cache_dir=Path(tempfile.gettempdir()),
    )

    return SalesforceConnectionManager(authenticator=auth, api_version=settings.salesforce.api_version)


def build_jwt_manager(settings: Settings) -> SalesforceConnectionManager:

    credentials = JWTCredentials(
        username=settings.salesforce.username,
        consumer_key=settings.salesforce.consumer_key.get_secret_value(),
        private_key_path=settings.salesforce.private_key_path,
        domain=settings.salesforce.domain,
    )

    auth = SalesforceAuthenticator.from_jwt(
        credentials=credentials,
        cache_to_disk=True,
        cache_dir=Path(tempfile.gettempdir()),
    )

    return SalesforceConnectionManager(authenticator=auth, api_version=settings.salesforce.api_version)


def build_salesforce_manager(settings: Settings) -> SalesforceConnectionManager:
    if settings.salesforce.auth_method == AuthMethod.USER_PASS:
        return build_userpass_manager(settings)
    elif settings.salesforce.auth_method == AuthMethod.JWT:
        return build_jwt_manager(settings)
    else:
        raise ValueError(f"Unknown Salesforce auth method: {settings.salesforce.auth_method}")
