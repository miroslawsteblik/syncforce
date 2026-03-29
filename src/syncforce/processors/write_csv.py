import asyncio

from syncforce.core.context import TaskContext
from syncforce.core.result import Stats
from syncforce.processors.base import BaseProcessor


class WriteCSV(BaseProcessor):
    name = "write_csv"

    async def _process(self, ctx: TaskContext) -> Stats:

        if ctx.data is None:
            raise ValueError("No data to write")

        if ctx.config.target_file is None:
            raise ValueError("Target file not found")

        target_file = ctx.config.target_file
        output_dir = ctx.paths.output_dir
        output_path = output_dir / target_file

        await asyncio.to_thread(ctx.data.write_csv, output_path)
        self.logger.info("write_csv", path=output_path, rows_loaded=len(ctx.data))

        return Stats(rows_loaded=len(ctx.data))
