from dataclasses import dataclass

from fin_dbt.config.loader import Operation
from fin_dbt.db.conn import PostgresConnectionManager
from fin_dbt.pipeline.task import Task
from fin_dbt.processors.base import BaseProcessor, ProcessorRegistry


@dataclass
class Deps:
    conn_manager: PostgresConnectionManager


class PipelineBuilder:
    def __init__(self, pipelines_map: dict[Operation, list[str]]) -> None:
        self.pipelines_map = pipelines_map

    def build_task(self, operation: Operation, deps: Deps) -> Task:
        names = self.pipelines_map.get(operation, [])
        processors = [self._make_processor(name, deps) for name in names]
        return Task(processors)

    def _make_processor(self, name: str, deps: Deps) -> BaseProcessor:
        cls = ProcessorRegistry.get_processor(name)
        if cls is None:
            raise ValueError(f"Unknown processor name: {name}")
        reqs = getattr(cls, "requires", [])
        kwargs = {r: getattr(deps, r) for r in reqs}
        return cls(**kwargs)
