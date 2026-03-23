from dataclasses import dataclass
from pathlib import Path

from fin_dbt.config.loader import TaskConfig
from fin_dbt.config.settings import Settings


@dataclass(slots=True)
class TaskPaths:
    source_dir: Path
    output_dir: Path
    archive_dir: Path
    tmp_dir: Path


@dataclass(slots=True)
class AppPaths:
    settings: Settings

    def task_paths(
        self,
        *,
        config: TaskConfig,
        create: bool = False,
    ) -> TaskPaths:

        if any(path is None for path in [config.source_dir, config.output_dir, config.archive_dir, config.tmp_dir]):
            raise ValueError("All paths must be set")

        full_source_dir = Path(self.settings.paths.base_dir / config.source_dir)
        full_output_dir = Path(self.settings.paths.base_dir / config.output_dir)
        full_archive_dir = Path(self.settings.paths.base_dir / config.archive_dir)
        full_tmp_dir = Path(self.settings.paths.base_dir / config.tmp_dir)

        if create:
            full_source_dir.mkdir(parents=True, exist_ok=True)
            full_output_dir.mkdir(parents=True, exist_ok=True)
            full_archive_dir.mkdir(parents=True, exist_ok=True)
            full_tmp_dir.mkdir(parents=True, exist_ok=True)

        if not full_source_dir.exists():
            raise FileNotFoundError(f"Source directory not found: {full_source_dir}")
        if not full_output_dir.exists():
            raise FileNotFoundError(f"Output directory not found: {full_output_dir}")
        if not full_archive_dir.exists():
            raise FileNotFoundError(f"Archive directory not found: {full_archive_dir}")
        if not full_tmp_dir.exists():
            raise FileNotFoundError(f"Tmp directory not found: {full_tmp_dir}")

        return TaskPaths(
            source_dir=full_source_dir,
            output_dir=full_output_dir,
            archive_dir=full_archive_dir,
            tmp_dir=full_tmp_dir,
        )
