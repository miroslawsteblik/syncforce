import shutil
from dataclasses import dataclass
from pathlib import Path

from syncforce.config.loader import TaskConfig
from syncforce.config.settings import Settings


@dataclass(slots=True)
class TaskPaths:
    source_dir: Path
    output_dir: Path
    archive_dir: Path
    tmp_dir: Path
    queries_dir: Path
    logs_dir: Path


@dataclass(slots=True)
class AppPaths:
    settings: Settings
    base_dir: Path
    tmp_root: Path
    run_id: str
    run_tmp_dir: Path

    @classmethod
    def from_settings(cls, settings: Settings, run_id: str) -> "AppPaths":
        base_dir = Path(settings.paths.base_dir)
        tmp_root = Path(settings.paths.tmp_dir)
        run_tmp_dir = tmp_root / run_id

        tmp_root.mkdir(parents=True, exist_ok=True)
        run_tmp_dir.mkdir(parents=True, exist_ok=True)

        return cls(
            settings=settings,
            base_dir=base_dir,
            tmp_root=tmp_root,
            run_id=run_id,
            run_tmp_dir=run_tmp_dir,
        )

    @staticmethod
    def _resolve_under(base: Path, rel: Path) -> Path:
        if rel.is_absolute():
            raise ValueError(f"Relative path expected, got absolute: {rel}")
        return base / rel

    def _require_path(self, value: Path | None, name: str) -> Path:
        if value is None:
            raise ValueError(f"TaskConfig is missing required path: {name}")
        return value

    def task_paths(self, task_config: TaskConfig, run_id: str | None = None) -> TaskPaths:
        return TaskPaths(
            source_dir=self._resolve_under(self.base_dir, self._require_path(task_config.source_dir, "source_dir")),
            output_dir=self._resolve_under(self.base_dir, self._require_path(task_config.output_dir, "output_dir")),
            archive_dir=self._resolve_under(self.base_dir, self._require_path(task_config.archive_dir, "archive_dir")),
            tmp_dir=self.run_tmp_dir / (run_id or self.run_id),
            queries_dir=self.settings.paths.queries_dir,
            logs_dir=self.settings.logging.logs_dir,
        )

    def cleanup(self, max_age_days: int = 30, keep_runs: int = 3) -> int:
        dirs = [p for p in self.tmp_root.iterdir() if p.is_dir() and p.name != self.run_id]
        dirs.sort(key=lambda p: p.stat().st_mtime, reverse=True)

        to_delete = dirs[keep_runs:]

        deleted_count = 0
        for d in to_delete:
            try:
                shutil.rmtree(d)
                deleted_count += 1
            except OSError:
                continue
        return deleted_count
