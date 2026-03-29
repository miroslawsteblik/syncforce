from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from syncforce.config.loader import Operation


class Status(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    PARTIAL_SUCCESS = "partial_success"
    SKIPPED = "skipped"
    CANCELLED = "cancelled"
    WARNING = "warning"
    ERROR = "error"


@dataclass(kw_only=True)
class BaseResult:
    status: Status
    started_at: datetime | None = None
    completed_at: datetime | None = None
    error: str | None = None

    @property
    def duration(self) -> float | None:
        if self.completed_at is None or self.started_at is None:
            return None
        return (self.completed_at - self.started_at).total_seconds()


@dataclass
class Stats:
    rows_processed: int = 0
    rows_loaded: int = 0
    rows_failed: int = 0
    rows_skipped: int = 0
    rows_cancelled: int = 0
    rows_warning: int = 0
    rows_error: int = 0
    metadata: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def records(
        cls,
        rows_processed: int,
        rows_loaded: int,
        rows_failed: int,
        rows_skipped: int,
        rows_cancelled: int,
        rows_warning: int,
        rows_error: int,
        metadata: dict[str, Any] | None = None,
    ) -> Stats:
        return cls(
            rows_processed=rows_processed,
            rows_loaded=rows_loaded,
            rows_failed=rows_failed,
            rows_skipped=rows_skipped,
            rows_cancelled=rows_cancelled,
            rows_warning=rows_warning,
            rows_error=rows_error,
            metadata=metadata if metadata is not None else {},
        )


@dataclass(kw_only=True)
class ProcessorResult(BaseResult):
    name: str
    stats: Stats = field(default_factory=Stats)

    @classmethod
    def success(
        cls,
        name: str,
        stats: Stats,
        started_at: datetime,
        completed_at: datetime,
        error: str | None = None,
    ) -> ProcessorResult:
        return cls(
            name=name,
            status=Status.SUCCESS,
            stats=stats,
            started_at=started_at,
            completed_at=completed_at,
            error=error,
        )

    @classmethod
    def failed(
        cls,
        name: str,
        stats: Stats,
        started_at: datetime,
        completed_at: datetime,
        error: str | None = None,
    ) -> ProcessorResult:
        return cls(
            name=name,
            status=Status.FAILED,
            stats=stats,
            started_at=started_at,
            completed_at=completed_at,
            error=error,
        )

    @classmethod
    def skipped(
        cls,
        name: str,
        stats: Stats,
        started_at: datetime,
        completed_at: datetime,
        error: str | None = None,
    ) -> ProcessorResult:
        return cls(
            name=name,
            status=Status.SKIPPED,
            stats=stats,
            started_at=started_at,
            completed_at=completed_at,
            error=error,
        )

    @classmethod
    def cancelled(
        cls,
        name: str,
        stats: Stats,
        started_at: datetime,
        completed_at: datetime,
        error: str | None = None,
    ) -> ProcessorResult:
        return cls(
            name=name,
            status=Status.CANCELLED,
            stats=stats,
            started_at=started_at,
            completed_at=completed_at,
            error=error,
        )

    @classmethod
    def warning(
        cls,
        name: str,
        stats: Stats,
        started_at: datetime,
        completed_at: datetime,
        error: str | None = None,
    ) -> ProcessorResult:
        return cls(
            name=name,
            status=Status.WARNING,
            stats=stats,
            started_at=started_at,
            completed_at=completed_at,
            error=error,
        )

    @classmethod
    def error(
        cls,
        name: str,
        started_at: datetime,
        completed_at: datetime,
        error: str | None = None,
    ) -> ProcessorResult:
        return cls(
            name=name,
            status=Status.ERROR,
            started_at=started_at,
            completed_at=completed_at,
            error=error,
        )


@dataclass(kw_only=True)
class TaskResult(BaseResult):
    name: str
    processor_results: list[ProcessorResult] = field(default_factory=list)
    task_id: str = field(default_factory=lambda: uuid.uuid4().hex)

    def add_processor_result(self, processor_result: ProcessorResult) -> None:
        self.processor_results.append(processor_result)
        self.update_status()

    def update_status(self) -> Status:
        if not self.processor_results:
            return self.status

        statuses = [pr.status for pr in self.processor_results]

        if all(s == Status.SUCCESS for s in statuses):
            self.status = Status.SUCCESS
        elif any(s in (Status.FAILED, Status.ERROR) for s in statuses):
            self.status = Status.FAILED
        elif any(s == Status.PARTIAL_SUCCESS for s in statuses):
            self.status = Status.PARTIAL_SUCCESS
        elif any(s == Status.CANCELLED for s in statuses):
            self.status = Status.CANCELLED
        elif any(s == Status.WARNING for s in statuses):
            self.status = Status.WARNING
        elif any(s == Status.SKIPPED for s in statuses):
            self.status = Status.SKIPPED
        else:
            self.status = Status.PENDING
        return self.status


@dataclass(kw_only=True)
class OrchestrationResult:
    mode: Operation
    status: Status
    message: str | None = None
    results: list[TaskResult] = field(default_factory=list)
