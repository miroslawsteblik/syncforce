from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from contextvars import ContextVar

from syncforce.core.result import Status
from syncforce.utils.logging import get_logger

logger = get_logger(__name__)

_job_status: ContextVar[Status] = ContextVar("job_status", default=Status.PENDING)


class JobContext:
    def __init__(self, name: str) -> None:
        self.name = name

    def set_status(self, status: Status) -> None:
        _job_status.set(status)
        logger.debug("job_status_changed", job=self.name, status=status.value)


@asynccontextmanager
async def async_job_context(name: str) -> AsyncIterator[JobContext]:
    context = JobContext(name)
    token = _job_status.set(Status.PENDING)
    try:
        yield context
    finally:
        _job_status.reset(token)
