from dataclasses import dataclass

import polars as pl

from syncforce.core.context import TaskContext
from syncforce.core.result import Stats
from syncforce.processors.base import BaseProcessor
from syncforce.processors.discover_files import CSVFile


@dataclass
class CSVOptions:
    has_header: bool = True
    infer_schema_length: int | None = None
    separator: str = ","
    header: bool = True
    infer_schema_length: int = 100
    encoding: str = "utf-8"
    quotechar: str = '"'
    commentchar: str = "#"
    skip_rows: int = 0
    null_values: list[str] | None = None
    decimal_point: str = "."
    thousands_separator: str | None = None
    date_format: str | None = None
    datetime_format: str | None = None
    time_format: str | None = None
    columns: list[str] | None = None
    schema: pl.Schema | None = None
    dtype: dict[str, pl.DataType] | None = None
    parse_dates: bool = False


class ReadCSVProcessor(BaseProcessor):
    name = "read_csv"

    async def _process(self, ctx: TaskContext) -> Stats:

        if ctx.csv_sources is None:
            raise ValueError("No CSV sources found")

        if ctx.data is not None:
            raise ValueError("Data already exists")

        file = ctx.csv_sources[0]

        ctx.data = pl.read_csv(file.path)

        return Stats(rows_processed=len(ctx.data))

    def _load_csv(self, file: CSVFile) -> pl.DataFrame:
        options = CSVOptions()

        kwargs = {
            "source": file.path,
            "has_header": options.has_header,
            "infer_schema_length": options.infer_schema_length,
            "sep": options.separator,
            "quote": options.quotechar,
            "comment": options.commentchar,
            "skip_rows": options.skip_rows,
            "encoding": options.encoding,
            "null_values": options.null_values,
            "decimal_point": options.decimal_point,
            "thousands_separator": options.thousands_separator,
            "date_format": options.date_format,
            "datetime_format": options.datetime_format,
            "time_format": options.time_format,
            "columns": options.columns,
            "schema": options.schema,
            "dtype": options.dtype,
            "parse_dates": options.parse_dates,
        }

        return pl.read_csv(**kwargs)
