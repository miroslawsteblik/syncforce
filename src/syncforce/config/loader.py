from enum import StrEnum
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, Field

from syncforce.utils.logging import get_logger

logger = get_logger(__name__)


class Source(StrEnum):
    """Describes the data SOURCE — drives which pipeline/processors are used."""

    XLS = "xls"
    CUSTOM_XLS = "custom_xls"
    PDF = "pdf"
    SALESFORCE = "salesforce"  # pull from SF API
    DATABASE = "database"  # pull from DB


class Destination(StrEnum):
    """Describes the data TARGET — where records are written."""

    DATABASE = "database"
    SALESFORCE = "salesforce"


class WriteMode(StrEnum):
    INSERT = "insert"
    UPSERT = "upsert"
    UPDATE = "update"
    DELETE = "delete"


class ColumnType(StrEnum):
    DATE = "date"
    DATETIME = "datetime"
    BOOLEAN = "boolean"
    DECIMAL = "decimal"
    CURRENCY = "currency"
    STRING = "string"
    INT = "int"
    FLOAT = "float"


class ColumnConfig(BaseModel):
    source: str
    target: str
    type: ColumnType
    required: bool = False


class XlsLoaderConfig(BaseModel):
    excel_sheet: list[str] | int = 0
    skip_rows: int = 0
    header_row: int = 0
    use_cols: list[str] | None = None
    load_all_cols: bool = False

    # @model_validator(mode="after")
    # def validate_columns(self) -> "LoaderConfig":
    #     if self.use_cols is None and not self.load_all_cols:
    #         raise ValueError("Either use_cols or load_all_cols must be set")
    #     return self


class CustomXlsLoaderConfig(XlsLoaderConfig):
    loader_name: str
    loader_kwargs: dict[str, Any] = Field(default_factory=dict)


class TaskConfig(BaseModel):
    name: str
    source: Source
    destination: Destination
    enabled: bool = True
    tags: set[str] = Field(default_factory=set)

    # -- File source fields (xls / custom_xls / pdf) --
    xlsloader: XlsLoaderConfig = Field(default_factory=XlsLoaderConfig)
    custom_loader: CustomXlsLoaderConfig | None = None
    source_dir: Path | None = None
    file_pattern: str | None = None
    latest_file_tag: Literal["yesterday", "today", "all"] | None = None
    archive_dir: Path | None = None
    tmp_dir: Path | None = None
    output_dir: Path | None = None  # intermediate output if needed
    target_file: str | None = None
    file_timestamp: bool = False

    # -- Salesforce source fields (operation=salesforce) --
    sf_object: str | None = None
    soql_fields: list[str] | None = None  # None = all fields
    soql_where: str | None = None
    soql_limit: int | None = None  # for testing/debug
    incremental: bool = False
    incremental_field: str | None = None  # e.g. LastModifiedDate
    incremental_lookback: str = "1d"

    # -- Database source fields (operation=database) --
    db_query: str | None = None  # raw SQL; None = SELECT * FROM table_name
    db_schema: str | None = None

    # -- Shared destination fields --
    table_name: str | None = None  # DB target table OR DB source table
    column_config: dict[str, ColumnConfig] = Field(default_factory=dict)
    write_mode: WriteMode = WriteMode.UPSERT
    upsert_key: str | None = None  # SF external ID field OR DB PK column
    batch_size: int = 200
    use_bulk_api: bool = False  # SF bulk API only


def get_task_config(config_dir: Path | None = None) -> list[TaskConfig]:

    base_dir = Path.cwd() if config_dir is None else Path(config_dir)
    config_path = (base_dir / "tasks.yaml").resolve()

    if not config_path.exists():
        raise FileNotFoundError(f"Config file not found: {config_path}")

    with open(config_path, encoding="utf-8") as f:
        config_data = yaml.safe_load(f)

    logger.debug("tasks_configured", path=config_path, data=config_data)

    tasks_data = config_data.get("tasks", [])
    tasks = [TaskConfig(**task_data) for task_data in tasks_data]

    logger.debug("tasks_loaded", tasks=tasks)

    return tasks


class ExtractorConfig(BaseModel):
    source: Source
    processors: list[str]  # source/transform steps only


class LoaderConfig(BaseModel):
    destination: Destination
    processor: str  # single writer processor name


class PipelinesFile(BaseModel):
    pipelines: list[ExtractorConfig]
    writers: list[LoaderConfig]

    # @model_validator(mode="after")
    # def validate_processors(self) -> "ProcessorsPipelineConfig":
    #     if self.operation == Operation.XLS and self.processors:
    #         raise ValueError("Processors are not allowed for XLS operation")
    #     if self.operation == Operation.CUSTOM_XLS and not self.processors:
    #         raise ValueError("Processors are required for CUSTOM_XLS operation")
    #     if self.operation == Operation.PDF and self.processors:
    #         raise ValueError("Processors are not allowed for PDF operation")
    #     return self


def get_pipeline_config(
    config_dir: Path | None = None,
) -> tuple[list[ExtractorConfig], list[LoaderConfig]]:

    base_dir = Path.cwd() if config_dir is None else Path(config_dir)
    config_path = (base_dir / "pipelines.yaml").resolve()

    if not config_path.exists():
        raise FileNotFoundError(f"Config file not found: {config_path}")

    with open(config_path, encoding="utf-8") as f:
        config_data = yaml.safe_load(f)

    extractors: list[ExtractorConfig] = [ExtractorConfig(**p) for p in config_data.get("extractors", [])]
    loaders: list[LoaderConfig] = [LoaderConfig(**w) for w in config_data.get("loaders", [])]
    logger.debug("pipeline.config.loaded", extractors=extractors, loaders=loaders)
    return extractors, loaders
