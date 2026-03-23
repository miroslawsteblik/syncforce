from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

from ..core.context import TaskContext
from ..core.result import Stats
from ..processors.base import BaseProcessor
from ..utils.dates import extract_date_from_path


@dataclass
class CSVFile:
    path: Path
    name: str
    size: int
    modified_at: datetime
    filedate: date  # date from filename

    @classmethod
    def from_path(cls, path: Path) -> "CSVFile":
        return cls(
            path=path,
            name=path.name,
            size=path.stat().st_size,
            modified_at=datetime.fromtimestamp(path.stat().st_mtime),
            filedate=extract_date_from_path(path),
        )


class CSVFilesDiscoverProcessor(BaseProcessor):
    name = "discover_csv_files"

    async def _process(self, ctx: TaskContext) -> Stats:

        source_dir = ctx.paths.source_dir
        if not source_dir.exists():
            raise FileNotFoundError(f"Source directory not found: {source_dir}")

        pattern = ctx.file_pattern
        if pattern is None:
            raise ValueError("File pattern not found")

        tag = ctx.file_tag
        if tag is None:
            raise ValueError("File tag not found")

        matches = self._discover(source_dir, pattern)

        selected = self._select_latest(matches, tag)

        ctx.csv_sources = selected

        count = len(selected)
        if count == 0:
            raise ValueError(f"No files selected for tag {tag}")
        elif count == 1:
            f = selected[0]
            self.logger.debug(
                "file_discovered", file_name=f.name, file_path=f.path, file_size=f.size, file_date=f.filedate
            )
            return Stats(metadata={"file_name": f.name, "count": 1})
        else:
            self.logger.debug("files_discovered", count=count)
            return Stats(metadata={"file_name": "multiple_files", "count": count})

    def _discover(self, directory: Path, pattern: str) -> list[CSVFile]:
        """Discover CSV files matching the pattern."""
        paths = sorted((p for p in directory.glob(pattern) if p.is_file()), key=lambda p: p.stat().st_mtime)
        return [CSVFile.from_path(p) for p in paths]

    def _select_latest(self, files: list[CSVFile], tag: str) -> list[CSVFile]:
        """Select the latest file based on the tag."""
        if not files:
            raise ValueError("No files found")

        if tag == "latest":
            return [max(files, key=lambda x: x.modified_at)]

        if tag == "all":
            return files

        if tag in ("today", "yesterday"):
            target = datetime.now().date() if tag == "today" else datetime.now().date() - timedelta(days=1)
            return [f for f in files if f.filedate == target]

        raise ValueError(f"Unknown tag: {tag}")
