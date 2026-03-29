from datetime import datetime

import polars as pl

from syncforce.core.context import TaskContext
from syncforce.core.result import Stats
from syncforce.db.conn import PostgresConnectionManager
from syncforce.processors.base import BaseProcessor


class InsertDB(BaseProcessor):
    name = "insert_db"
    requires = ["conn_manager"]

    def __init__(self, conn_manager: PostgresConnectionManager) -> None:
        self.conn_manager = conn_manager

    async def _process(self, context: TaskContext) -> Stats:
        result = await self._insert_db(context)
        return result

    async def _insert_db(self, context: TaskContext) -> Stats:
        if context.data is None:
            raise ValueError("No data to insert")

        if context.config.table_name is None:
            raise ValueError("Table name not found")

        table_name = context.config.table_name

        df = context.data
        df = self._add_metadata(df, context)

        uri = self.conn_manager.authenticator.get_dsn().replace("+psycopg2", "")

        result = df.write_database(
            connection=uri,
            table_name=table_name,
            engine="adbc",
            if_table_exists="replace",
        )

        if result is None:
            raise ValueError("Failed to insert data, returned None")

        return Stats(rows_loaded=len(df))

    def _add_metadata(self, df: pl.DataFrame, context: TaskContext) -> pl.DataFrame:
        df = df.with_columns(
            pl.lit(datetime.now()).alias("ingested_at"),
            # pl.lit(context.config.name).alias("task_name"),
            # pl.lit(context.target_file).alias("target_file"),
        )
        return df
