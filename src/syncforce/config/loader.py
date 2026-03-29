from enum import StrEnum
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, Field

from syncforce.utils.logging import get_logger

logger = get_logger(__name__)


class Operation(StrEnum):
    XLS = "xls"
    CUSTOM_XLS = "custom_xls"
    PDF = "pdf"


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


class LoaderConfig(BaseModel):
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


class CustomXlsLoaderConfig(LoaderConfig):
    loader_name: str
    loader_kwargs: dict[str, Any] = Field(default_factory=dict)


class TaskConfig(BaseModel):
    name: str
    operation: Operation
    loader: LoaderConfig = Field(default_factory=LoaderConfig)
    custom_loader: CustomXlsLoaderConfig | None = None

    column_config: dict[str, ColumnConfig] = Field(default_factory=dict)
    output_dir: Path | None = None
    source_dir: Path | None = None
    archive_dir: Path | None = None
    tmp_dir: Path | None = None

    table_name: str | None = None

    latest_file_tag: Literal["yesterday", "today", "all"] | None = None
    file_pattern: str | None = None
    target_file: str | None = None
    file_timestamp: bool = False
    tags: set[str] = Field(default_factory=set)

    enabled: bool = True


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


class ProcessorsPipelineConfig(BaseModel):
    operation: Operation
    processors: list[str]

    # @model_validator(mode="after")
    # def validate_processors(self) -> "ProcessorsPipelineConfig":
    #     if self.operation == Operation.XLS and self.processors:
    #         raise ValueError("Processors are not allowed for XLS operation")
    #     if self.operation == Operation.CUSTOM_XLS and not self.processors:
    #         raise ValueError("Processors are required for CUSTOM_XLS operation")
    #     if self.operation == Operation.PDF and self.processors:
    #         raise ValueError("Processors are not allowed for PDF operation")
    #     return self


def get_processors_pipeline_config(config_dir: Path | None = None) -> list[ProcessorsPipelineConfig]:

    base_dir = Path.cwd() if config_dir is None else Path(config_dir)
    config_path = (base_dir / "pipelines.yaml").resolve()

    if not config_path.exists():
        raise FileNotFoundError(f"Config file not found: {config_path}")

    with open(config_path, encoding="utf-8") as f:
        config_data = yaml.safe_load(f)

    logger.debug("processors_pipeline_configured", path=config_path, data=config_data)

    processors_pipeline_data = config_data.get("pipelines", [])
    processors_pipeline = [
        ProcessorsPipelineConfig(**processor_pipeline_data) for processor_pipeline_data in processors_pipeline_data
    ]

    logger.debug("processors_pipeline_loaded", processors_pipeline=processors_pipeline)

    return processors_pipeline
