import asyncio
import uuid

from structlog._generic import BoundLogger

from syncforce.config.loader import (
    Destination,
    ExtractorConfig,
    LoaderConfig,
    Source,
    TaskConfig,
)
from syncforce.config.settings import Settings
from syncforce.core.context import TaskContext
from syncforce.core.paths import AppPaths
from syncforce.core.result import OrchestrationResult, Status, TaskResult
from syncforce.db.conn import DatabaseConnectionManager
from syncforce.pipeline.builder import Deps, PipelineBuilder
from syncforce.salesforce.conn import SalesforceConnectionManager
from syncforce.utils.logging import get_logger


class Orchestrator:
    def __init__(
        self,
        db_manager: DatabaseConnectionManager,
        sf_manager: SalesforceConnectionManager,
        configs: list[TaskConfig],
        extractors: list[ExtractorConfig],
        loaders: list[LoaderConfig],
        settings: Settings,
    ) -> None:
        self.db_manager: DatabaseConnectionManager = db_manager
        self.sf_manager: SalesforceConnectionManager = sf_manager
        self.configs: list[TaskConfig] = configs
        self.extractors: list[ExtractorConfig] = extractors
        self.writers: list[LoaderConfig] = loaders
        self.settings: Settings = settings
        self.logger: BoundLogger = get_logger(__name__)

    async def run(
        self,
        source: Source,
        destination: Destination,
        name: str | None = None,
        tags: list[str] | set[str] | None = None,
        include_disabled: bool = False,
    ) -> OrchestrationResult:

        result = OrchestrationResult(mode=source, status=Status.RUNNING)

        tasks: list[TaskConfig] = [c for c in self.configs if c.source == source]

        if name:
            tasks: list[TaskConfig] = [t for t in tasks if t.name == name]

        if tags:
            tag_set = set(tags)
            tasks: list[TaskConfig] = [t for t in tasks if t.tags and set(t.tags).intersection(tag_set)]

        if not include_disabled:
            tasks: list[TaskConfig] = [t for t in tasks if t.enabled]

        if not tasks:
            result.status = Status.FAILED
            result.message = "No tasks found"
            return result

        semaphore = asyncio.Semaphore(10)

        extractor_map: dict[Source, list[str]] = {p.source: p.processors for p in self.extractors}
        loader_map: dict[Destination, str] = {w.destination: w.processor for w in self.writers}

        builder = PipelineBuilder(extractor_map, loader_map)
        deps = Deps(self.db_manager, sf_conn=self.sf_manager)
        app_paths = AppPaths.from_settings(self.settings, uuid.uuid4().hex)

        async def _run_one(task: TaskConfig) -> TaskResult:
            async with semaphore:
                try:
                    job = builder.build_task(source, destination, deps)
                    context = TaskContext(
                        config=task,
                        source=source,
                        settings=self.settings,
                        app_paths=app_paths,
                    )

                    return await job.run(context)
                except Exception as e:
                    self.logger.error(f"Error running task {task.name}: {e}")
                    task_result = TaskResult(
                        name=task.name,
                        status=Status.FAILED,
                        error=str(e),
                    )
                    return task_result

        results = await asyncio.gather(*[_run_one(task) for task in tasks])

        success = all(r.status == Status.SUCCESS for r in results)
        result.status = Status.SUCCESS if success else Status.FAILED
        result.message = "All tasks completed successfully" if success else "Some tasks failed"
        result.results = list(results)
        return result

        success = all(r.status == Status.SUCCESS for r in results)
        result.status = Status.SUCCESS if success else Status.FAILED
        result.message = "All tasks completed successfully" if success else "Some tasks failed"
        result.results = list(results)
        return result
        result.status = Status.SUCCESS if success else Status.FAILED
        result.message = "All tasks completed successfully" if success else "Some tasks failed"
        result.results = list(results)
        return result
