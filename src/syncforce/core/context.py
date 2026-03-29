from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

import polars as pl

from ..config.loader import Operation, TaskConfig
from ..config.settings import Settings
from .paths import AppPaths, TaskPaths

if TYPE_CHECKING:
    from ..processors.discover_files import CSVFile


@dataclass(slots=True)
class TaskContext:
    config: TaskConfig
    operation: Operation
    settings: Settings
    _paths: TaskPaths | None = None
    data: pl.DataFrame | None = None
    _target_file: str | None = None
    csv_sources: list[CSVFile] | None = None

    errors: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def paths(self) -> TaskPaths:
        if self._paths is None:
            paths = AppPaths(settings=self.settings)
            self._paths = paths.task_paths(config=self.config, create=True)
        return self._paths

    @property
    def column_config(self) -> dict:
        return self.config.column_config

    @property
    def file_pattern(self) -> str | None:
        return self.config.file_pattern

    @property
    def target_file(self) -> str | None:
        if self.config.target_file is None:
            return self.config.target_file if self.config.target_file else None
        return self._target_file

    @target_file.setter
    def target_file(self, value: str) -> None:
        if self.config.target_file is not None:
            raise ValueError("Target file name is already set")
        self._target_file = value

    @property
    def file_tag(self) -> str | None:
        return self.config.latest_file_tag

    def _get_target_cols(self, required_only: bool) -> list[str]:
        cols = []
        for col_cfg in self.config.column_config.values():
            if required_only and not col_cfg.required:
                continue
            cols.append(col_cfg.target)
        return cols

    def _get_rename_map(self) -> dict[str, str]:
        return {col_cfg.source: col_cfg.target for col_cfg in self.config.column_config.values()}

    def _get_type_map(self) -> dict[str, str]:
        return {col_cfg.target: col_cfg.type for col_cfg in self.config.column_config.values()}

    @property
    def cols_required_list(self) -> list[str]:
        return self._get_target_cols(required_only=True)

    @property
    def cols_all_list(self) -> list[str]:
        return self._get_target_cols(required_only=False)

    @property
    def cols_rename_map(self) -> dict[str, str]:
        return self._get_rename_map()

    @property
    def cols_type_map(self) -> dict[str, str]:
        return self._get_type_map()

    def add_error(self, error: str) -> None:
        self.errors.append(error)

    def add_metadata(self, key: str, value: Any) -> None:  # noqa: ANN401
        self.metadata[key] = value

    def get_metadata(self, key: str) -> Any:  # noqa: ANN401
        return self.metadata.get(key)
