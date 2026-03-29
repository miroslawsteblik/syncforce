from abc import ABC, abstractmethod

import requests

from .token_cache import TokenCache


class BaseAuthFlow(ABC):
    def __init__(self, timeout: int = 30) -> None:
        self.timeout = timeout

    @abstractmethod
    def authenticate(self) -> TokenCache:
        raise NotImplementedError

    def flow_name(self) -> str:
        raise NotImplementedError

    def _build_session(self) -> requests.Session:
        session = requests.Session()
        session.headers.update(
            {
                "User-Agent": "pgf/1.0.0",
            }
        )
        return session
