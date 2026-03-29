from dataclasses import dataclass

from syncforce.config.loader import Destination, Source
from syncforce.db.conn import DatabaseConnectionManager
from syncforce.pipeline.task import Task
from syncforce.processors.base import BaseProcessor, ProcessorRegistry
from syncforce.salesforce.conn import SalesforceConnectionManager


@dataclass
class Deps:
    db_conn: DatabaseConnectionManager
    sf_conn: SalesforceConnectionManager


class PipelineBuilder:
    def __init__(
        self,
        extractor_map: dict[Source, list[str]],
        loader_map: dict[Destination, str],
    ) -> None:
        self.extractor_map: dict[Source, list[str]] = extractor_map
        self.loader_map: dict[Destination, str] = loader_map

    def build_task(self, source: Source, destination: Destination, deps: Deps) -> Task:
        extr_names = self.extractor_map.get(source, [])
        load_names = self.loader_map.get(destination, [])
        processors: list[BaseProcessor] = [self._make_processor(name, deps) for name in [*extr_names, *load_names]]
        return Task(processors)

    def _make_processor(self, name: str, deps: Deps) -> BaseProcessor:
        cls: type[BaseProcessor] = ProcessorRegistry.get_processor(name)

        if cls is None:
            raise ValueError(f"Unknown processor name: {name}")
        reqs = getattr(cls, "requires", [])
        kwargs = {r: getattr(deps, r) for r in reqs}
        return cls(**kwargs)
