from abc import abstractmethod
from datetime import datetime
from functools import cached_property

import structlog

from syncforce.core.context import TaskContext
from syncforce.core.result import ProcessorResult, Stats
from syncforce.utils.logging import get_logger


class ProcessorError(Exception):
    def __init__(self, message: str, processor_name: str, task_id: str) -> None:
        self.message = message
        self.processor_name = processor_name
        self.task_id = task_id

    def __str__(self) -> str:
        return f"ProcessorError: {self.message} (processor: {self.processor_name}, task_id: {self.task_id})"


def requires(*args: str) -> None:
    def decorator(cls: type[BaseProcessor]) -> type[BaseProcessor]:
        cls.requires = args
        return cls

    return decorator


class BaseProcessor:
    name: str = ""  # each processor must have a name

    def __init_subclass__(cls, **kwargs: object) -> None:
        super().__init_subclass__(**kwargs)
        if not cls.name:
            raise ValueError("Processor must have a name")
        if hasattr(cls, "name") and cls.name:
            ProcessorRegistry.register(cls.name, cls)

        if not hasattr(cls, "requires"):
            cls.requires = ()
        else:
            for req in cls.requires:
                if req not in ["db_conn", "sf_conn"]:
                    raise ValueError(f"Unknown dependency: {req}")

    @cached_property
    def logger(self) -> structlog.BoundLogger:
        return get_logger().bind(processor_name=self.name)

    async def process(self, ctx: TaskContext) -> ProcessorResult:
        started_at = datetime.now()
        try:
            stats = await self._process(ctx)
            return ProcessorResult.success(
                name=self.name,
                stats=stats,
                started_at=started_at,
                completed_at=datetime.now(),
            )
        except Exception as e:
            self.logger.error("Error processing task", error=str(e))
            return ProcessorResult.error(
                name=self.name,
                started_at=started_at,
                completed_at=datetime.now(),
                error=str(e),
            )

    @abstractmethod
    async def _process(self, ctx: TaskContext) -> Stats:
        pass


class ProcessorRegistry:
    _processors: dict[str, type[BaseProcessor]] = {}

    @classmethod
    def register(cls, name: str, processor: type[BaseProcessor]) -> None:
        if name in cls._processors:
            raise ValueError(f"Processor {name} already registered")
        cls._processors[name] = processor

    @classmethod
    def get_processor(cls, name: str) -> type[BaseProcessor]:
        if name not in cls._processors:
            raise ValueError(f"Processor {name} not registered")
        return cls._processors[name]
