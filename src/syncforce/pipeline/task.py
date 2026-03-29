from datetime import datetime

from syncforce.core.context import TaskContext
from syncforce.core.result import Status, TaskResult
from syncforce.processors.base import BaseProcessor
from syncforce.utils.job_context import async_job_context
from syncforce.utils.logging import get_logger

logger = get_logger(__name__)


class Task:
    def __init__(self, processors: list[BaseProcessor]) -> None:
        self.processors = processors

    @property
    def name(self) -> str:
        return self.processors[0].name

    async def run(self, context: TaskContext) -> TaskResult:
        result = TaskResult(
            status=Status.PENDING,
            name=context.config.name,
            started_at=datetime.now(),
        )
        logger.debug("task_started", task=context.config.name, processors=[p.name for p in self.processors])

        async with async_job_context(context.config.name) as job_context:
            job_context.set_status(Status.RUNNING)

            try:
                for processor in self.processors:
                    pr = await processor.process(context)
                    result.add_processor_result(pr)
                    if pr.status in (Status.FAILED, Status.PARTIAL_SUCCESS, Status.ERROR):
                        result.status = Status.FAILED
                        job_context.set_status(Status.FAILED)
                        result.completed_at = datetime.now()
                        return result

                result.status = Status.SUCCESS
                job_context.set_status(Status.SUCCESS)
                result.completed_at = datetime.now()
                return result
            except Exception as e:
                logger.error("task_failed", task=context.config.name, error=str(e))
                result.status = Status.FAILED
                job_context.set_status(Status.FAILED)
                result.completed_at = datetime.now()
                return result
