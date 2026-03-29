from dataclasses import dataclass
from pathlib import Path

from syncforce.config.loader import Source
from syncforce.core.context import TaskContext
from syncforce.core.result import Stats
from syncforce.processors.base import BaseProcessor


@dataclass
class QueryConfig:
    name: str  # this must matach the config name and .sql file name
    query_file: Path
    query_text: str


def validate_soql(query: str) -> bool:
    query: str = query.strip()

    if "--" in query or "/*" in query or "*/" in query:
        raise ValueError("Comments are not allowed in SOQL queries")

    if not query.lower().startswith("select"):
        raise ValueError("Query must start with SELECT")

    if "from" not in query.lower():
        raise ValueError("Query must contain FROM")

    invalid_keywords = ["join", "union", "delete"]
    for keyword in invalid_keywords:
        if keyword in query.lower():
            raise ValueError(f"Query must not contain {keyword}")
    return True


class QueryBuilderProcessor(BaseProcessor):
    name = "build_query"

    async def _process(self, ctx: TaskContext) -> Stats:
        build: QueryConfig = self.build_query(ctx, name=ctx.config.name)
        ctx.query = build.query_text
        return Stats(metadata={"query": build.query_text})

    def build_query(
        self,
        ctx: TaskContext,
        name: str,
        **kwargs: object,
    ) -> QueryConfig:

        try:
            query_file = self._get_query_file(ctx, name)
            query_text = query_file.read_text(encoding="utf-8")

            if ctx.source == Source.SALESFORCE:
                is_valid = validate_soql(query_text)
                if not is_valid:
                    raise ValueError("Invalid SOQL query")
            return QueryConfig(
                query_text=query_text,
                query_file=query_file,
                name=name,
            )
        except Exception as e:
            raise ValueError(f"Error building query: {e}") from e

    def _get_query_file(self, ctx: TaskContext, name: str) -> Path:
        query_file = Path(ctx.paths.queries_dir) / f"{name}.sql"
        if not query_file:
            raise FileNotFoundError(f"Query file not found: {query_file}")
        return query_file
