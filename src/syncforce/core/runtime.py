import uuid

from syncforce.config.settings import Settings
from syncforce.core.paths import AppPaths
from syncforce.utils.logging import get_logger, setup_logging


class Runtime:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.paths: AppPaths | None = None
        self._bootstrapped = False
        self._run_id = None
        self._logger = None

    @property
    def logger(self):
        if self._logger is None:
            self._logger = get_logger(__name__)
        return self._logger

    @property
    def run_id(self) -> str:
        if self._run_id is None:
            self._run_id = uuid.uuid4().hex
        return self._run_id

    def bootstrap(self) -> None:
        if self._bootstrapped:
            return

        self.paths = AppPaths.from_settings(self.settings, self.run_id)
        setup_logging(
            log_dir=self.settings.logging.logs_dir,
            log_level=self.settings.logging.level,
        )
        self._bootstrapped = True
        self.logger.info("Runtime bootstrapped", run_id=self.run_id, settings=self.settings.model_dump(mode="json"))

    def shutdown(self) -> None:
        if self.paths:
            self.paths.cleanup()
        self._bootstrapped = False
        self._run_id = None
        self._logger = None

    def __enter__(self) -> "Runtime":
        self.bootstrap()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.shutdown()


settings = Settings()
runtime = Runtime(settings)
