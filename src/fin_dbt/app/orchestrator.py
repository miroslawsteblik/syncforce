import asyncio

from fin_dbt.config.loader import Operation, ProcessorsPipelineConfig, TaskConfig
from fin_dbt.config.settings import Settings
from fin_dbt.core.context import TaskContext
from fin_dbt.core.result import OrchestrationResult, Status, TaskResult
from fin_dbt.db.conn import PostgresConnectionManager
from fin_dbt.pipeline.builder import Deps, PipelineBuilder
from fin_dbt.utils.logging import get_logger


class Orchestrator:
    def __init__(
        self,
        conn_manager: PostgresConnectionManager,
        configs: list[TaskConfig],
        pipelines: list[ProcessorsPipelineConfig],
        settings: Settings,
    ) -> None:
        self.conn_manager = conn_manager
        self.configs = configs
        self.pipelines = pipelines
        self.settings = settings
        self.logger = get_logger(__name__)

    async def run(
        self,
        operation: Operation,
        name: str | None = None,
        tags: list[str] | set[str] | None = None,
        include_disabled: bool = False,
    ) -> OrchestrationResult:

        result = OrchestrationResult(mode=operation, status=Status.RUNNING)

        tasks = [c for c in self.configs if c.operation == operation]

        if name:
            tasks = [t for t in tasks if t.name == name]

        if tags:
            tag_set = set(tags)
            tasks = [t for t in tasks if t.tags and set(t.tags).intersection(tag_set)]

        if not include_disabled:
            tasks = [t for t in tasks if t.enabled]

        if not tasks:
            result.status = Status.FAILED
            result.message = "No tasks found"
            return result

        semaphore = asyncio.Semaphore(
            10
        )  # Using fixed constant instead of self.settings.concurrency due to lack of typing

        pipelines_map = {p.operation: p.processors for p in self.pipelines}

        builder = PipelineBuilder(pipelines_map)
        deps = Deps(self.conn_manager)

        async def _run_one(task: TaskConfig) -> TaskResult:
            async with semaphore:
                try:
                    job = builder.build_task(operation, deps)
                    context = TaskContext(
                        config=task,
                        operation=operation,
                        settings=self.settings,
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
