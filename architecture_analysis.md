# SyncForce — Architecture Analysis

## Overview
SyncForce is a well-structured Python CLI for **extracting data from Salesforce**, **landing it into PostgreSQL**, and **transforming it via dbt**. The codebase follows solid engineering practices — Pydantic settings, structured logging, a processor-registry pipeline pattern, and clean separation of concerns.

**Overall impression: this is well above average for a personal/team project.** The bones are strong. Below I'll call out what's working well and where I see specific opportunities for improvement.

---

## Architecture Diagram

```mermaid
graph TB
    subgraph CLI["app/ — CLI Layer"]
        Main["main.py"] --> CLI_Mod["cli.py (Click)"]
        CLI_Mod --> Orch["orchestrator.py"]
    end

    subgraph Config["config/ — Configuration"]
        Settings["settings.py (Pydantic)"]
        Loader["loader.py (YAML)"]
    end

    subgraph Core["core/ — Runtime & Context"]
        Runtime["runtime.py"]
        Context["context.py"]
        Paths["paths.py"]
        Result["result.py"]
    end

    subgraph Pipeline["pipeline/ — Execution Engine"]
        Builder["builder.py"]
        Task["task.py"]
    end

    subgraph Processors["processors/ — Steps"]
        Base["base.py + Registry"]
        Discover["discover_files.py"]
        Read["read_files.py"]
        Write["write_csv.py"]
        Insert["insert_db.py"]
    end

    subgraph SF["salesforce/ — Auth & Connection"]
        Factory["factory.py"]
        Auth["auth.py"]
        Conn_SF["conn.py"]
        Creds["credentials.py"]
        Flows["flows/ (JWT, UserPass)"]
    end

    subgraph DB["db/ — Database"]
        PGConn["conn.py (SQLAlchemy)"]
    end

    CLI_Mod --> Settings
    CLI_Mod --> Loader
    CLI_Mod --> Factory
    CLI_Mod --> PGConn
    Orch --> Builder
    Builder --> Task
    Task --> Base
    Runtime --> Settings
    Runtime --> Paths
    Factory --> Auth
    Auth --> Flows
    Conn_SF --> Auth
```

---

## What's Working Well

| Area | Details |
|------|---------|
| **Processor Registry** | Auto-registration via [__init_subclass__](file:///home/steblik/dev/my_projects/syncforce/src/syncforce/processors/base.py#25-31) + the [ProcessorRegistry](file:///home/steblik/dev/my_projects/syncforce/src/syncforce/processors/base.py#60-74) is elegant. Adding a new processor is a single class definition |
| **Pydantic Settings** | Nested config with `env_nested_delimiter="__"`, `SecretStr` for secrets, and model validators is production-grade |
| **Salesforce Auth** | Clean separation of `Credentials → Flow → Authenticator → ConnectionManager → Factory`. Thread-safe, disk-cached tokens, JWT + UserPass flows |
| **Pipeline Builder** | YAML-driven pipeline definitions → [PipelineBuilder](file:///home/steblik/dev/my_projects/syncforce/src/syncforce/pipeline/builder.py#14-30) → [Task](file:///home/steblik/dev/my_projects/syncforce/src/syncforce/pipeline/task.py#12-51) with dependency injection via [Deps](file:///home/steblik/dev/my_projects/syncforce/src/syncforce/pipeline/builder.py#9-12) is a nice lightweight pattern |
| **Result Model** | Three-tier result hierarchy (`ProcessorResult → TaskResult → OrchestrationResult`) with proper status aggregation |
| **Structured Logging** | `structlog` with bound loggers and per-processor context is excellent for debugging pipelines |
| **Token Cache** | File-permission hardened (`0o600`), expiry-aware, memory + disk two-tier caching |

---

## Suggestions for Improvement

### 1. 🐛 Bugs / Correctness Issues

#### [cli.py](file:///home/steblik/dev/my_projects/syncforce/src/syncforce/app/cli.py) — [run](file:///home/steblik/dev/my_projects/syncforce/src/syncforce/app/orchestrator.py#26-89) command references `ctx.obj["postgres_manager"]` but [cli()](file:///home/steblik/dev/my_projects/syncforce/src/syncforce/app/cli.py#20-36) sets `ctx.obj["db_conn"]`
The key mismatch means `syncf run` will crash with a `KeyError`. The [run](file:///home/steblik/dev/my_projects/syncforce/src/syncforce/app/orchestrator.py#26-89) command also passes `ctx.obj["settings"]` which is never set on `ctx.obj`.

#### [context.py](file:///home/steblik/dev/my_projects/syncforce/src/syncforce/core/context.py) — [target_file](file:///home/steblik/dev/my_projects/syncforce/src/syncforce/core/context.py#44-49) property has inverted logic
```python
@property
def target_file(self) -> str | None:
    if self.config.target_file is None:       # ← when config has NO target
        return self.config.target_file ...     #    returns None (correct by luck)
    return self._target_file                   # ← when config HAS a target, returns private field (always None initially)
```
This will always return `None` when `config.target_file` is set, which is the opposite of what's intended.

#### [read_files.py](file:///home/steblik/dev/my_projects/syncforce/src/syncforce/processors/read_files.py) — [CSVOptions](file:///home/steblik/dev/my_projects/syncforce/src/syncforce/processors/read_files.py#11-32) has duplicate `infer_schema_length` field
The field is declared twice (lines 14 and 17) with different types. The second shadows the first. Also, [_load_csv()](file:///home/steblik/dev/my_projects/syncforce/src/syncforce/processors/read_files.py#51-76) is defined but never called — [_process()](file:///home/steblik/dev/my_projects/syncforce/src/syncforce/processors/discover_files.py#33-65) uses `pl.read_csv(file.path)` directly, bypassing all the options.

#### [AppPaths](file:///home/steblik/dev/my_projects/syncforce/src/syncforce/core/paths.py#19-79) inconsistency in [context.py](file:///home/steblik/dev/my_projects/syncforce/src/syncforce/core/context.py) vs [paths.py](file:///home/steblik/dev/my_projects/syncforce/src/syncforce/core/paths.py)
`TaskContext.paths` calls [AppPaths(settings=self.settings)](file:///home/steblik/dev/my_projects/syncforce/src/syncforce/core/paths.py#19-79) as a constructor, but [AppPaths](file:///home/steblik/dev/my_projects/syncforce/src/syncforce/core/paths.py#19-79) is a `@dataclass(slots=True)` requiring 4 fields ([settings](file:///home/steblik/dev/my_projects/syncforce/src/syncforce/core/paths.py#27-43), `base_dir`, `tmp_root`, [run_id](file:///home/steblik/dev/my_projects/syncforce/src/syncforce/core/runtime.py#22-27), `run_tmp_dir`). This will raise `TypeError` at runtime. The class method [from_settings()](file:///home/steblik/dev/my_projects/syncforce/src/syncforce/core/paths.py#27-43) should be used instead.

---

### 2. 🏗️ Architecture / Design

#### Module-level singleton instantiation in [runtime.py](file:///home/steblik/dev/my_projects/syncforce/src/syncforce/core/runtime.py)
```python
settings = Settings()    # ← executes on import, reads .env, validates paths
runtime = Runtime(settings)
```
This runs at **import time**, which means:
- Tests can't easily inject different settings
- Any import error in settings cascades to import failures everywhere
- No way to switch [.env](file:///home/steblik/dev/my_projects/syncforce/.env) files (the `--prod` flag in CLI is commented out)

**Suggestion:** Use a lazy initialization pattern or a simple `get_runtime()` factory with `@lru_cache`.

#### Empty `transformer/` package
The package exists but is completely empty. Either implement dbt integration here or remove it to avoid confusion.

#### [Deps](file:///home/steblik/dev/my_projects/syncforce/src/syncforce/pipeline/builder.py#9-12) dataclass is too minimal
[Deps](file:///home/steblik/dev/my_projects/syncforce/src/syncforce/pipeline/builder.py#9-12) only holds `conn_manager`, but processors also need Salesforce connections for future extract tasks. Consider expanding this to a proper service container:
```python
@dataclass
class Deps:
    db: PostgresConnectionManager
    sf: SalesforceConnectionManager | None = None
    settings: Settings
```

#### No Salesforce extraction processor yet
The [processors/](file:///home/steblik/dev/my_projects/syncforce/src/syncforce/config/loader.py#115-136) package handles CSV discovery → read → write → DB insert, but there's no Salesforce extraction step. The `SalesforceConnectionManager.query_bulk()` is ready but has no corresponding processor.

---

### 3. 🧪 Testing

#### No tests exist
There's `pytest` in dev dependencies but no `tests/` directory. Priority test targets:
1. **[dates.py](file:///home/steblik/dev/my_projects/syncforce/src/syncforce/utils/dates.py)** — 860 lines of regex-heavy parsing logic, perfect for unit tests
2. **Processor pipeline** — mock [TaskContext](file:///home/steblik/dev/my_projects/syncforce/src/syncforce/core/context.py#16-98) and verify processor chain execution
3. **Salesforce auth flows** — mock HTTP responses, verify token caching behavior
4. **Settings validation** — test model validators with edge cases

---

### 4. 🔧 Code Quality

#### Inconsistent logging
- [salesforce/auth.py](file:///home/steblik/dev/my_projects/syncforce/src/syncforce/salesforce/auth.py) and [salesforce/conn.py](file:///home/steblik/dev/my_projects/syncforce/src/syncforce/salesforce/conn.py) use `logging.getLogger(__name__)` directly
- Everything else uses `structlog` via [get_logger(__name__)](file:///home/steblik/dev/my_projects/syncforce/src/syncforce/utils/logging.py#47-49)
- These should all use the structured logger for consistency

#### `datetime.now()` without timezone
Multiple files use `datetime.now()` (non-timezone-aware). For a pipeline that may deal with Salesforce data across time zones, use `datetime.now(tz=timezone.utc)` or `datetime.now(tz=ZoneInfo("UTC"))`.

#### [insert_db.py](file:///home/steblik/dev/my_projects/syncforce/src/syncforce/processors/insert_db.py) — DSN string manipulation is fragile
```python
uri = self.conn_manager.authenticator.get_dsn().replace("+psycopg2", "")
```
This relies on string matching to convert the SQLAlchemy URL to an ADBC-compatible one. Better to have a dedicated `get_adbc_dsn()` method on [PostgresAuthenticator](file:///home/steblik/dev/my_projects/syncforce/src/syncforce/db/conn.py#25-45).

#### [orchestrator.py](file:///home/steblik/dev/my_projects/syncforce/src/syncforce/app/orchestrator.py) — hardcoded semaphore value
```python
semaphore = asyncio.Semaphore(10)  # Using fixed constant
```
This should come from settings (the comment even acknowledges this).

---

### 5. 📦 Dependency & Build

#### Missing `tests/` directory in the repo
No test directory, no `conftest.py`, no test configuration in [pyproject.toml](file:///home/steblik/dev/my_projects/syncforce/pyproject.toml) (`[tool.pytest.ini_options]`).

#### [dates.py](file:///home/steblik/dev/my_projects/syncforce/src/syncforce/utils/dates.py) is 860 lines
This is a utility file that's grown very large. Consider splitting into:
- `dates/patterns.py` — [DatePattern](file:///home/steblik/dev/my_projects/syncforce/src/syncforce/utils/dates.py#262-352), `COMMON_DATE_PATTERNS`
- `dates/extractor.py` — [DateExtractor](file:///home/steblik/dev/my_projects/syncforce/src/syncforce/utils/dates.py#491-656)
- `dates/helpers.py` — quarter/week/fiscal year helpers

#### Commented-out code
Several files have significant blocks of commented-out code ([settings.py](file:///home/steblik/dev/my_projects/syncforce/src/syncforce/config/settings.py), [loader.py](file:///home/steblik/dev/my_projects/syncforce/src/syncforce/config/loader.py), [cli.py](file:///home/steblik/dev/my_projects/syncforce/src/syncforce/app/cli.py)). Clean these up or track them as TODO issues.

---

### 6. 📋 Priority Recommendations

| Priority | Item | Effort |
|----------|------|--------|
| 🔴 High | Fix [cli.py](file:///home/steblik/dev/my_projects/syncforce/src/syncforce/app/cli.py) key mismatch (`db_conn` vs `postgres_manager`) | 5 min |
| 🔴 High | Fix [context.py](file:///home/steblik/dev/my_projects/syncforce/src/syncforce/core/context.py) → [AppPaths](file:///home/steblik/dev/my_projects/syncforce/src/syncforce/core/paths.py#19-79) instantiation (missing args) | 10 min |
| 🔴 High | Fix [target_file](file:///home/steblik/dev/my_projects/syncforce/src/syncforce/core/context.py#44-49) property logic inversion | 5 min |
| 🟡 Medium | Add timezone awareness to all `datetime.now()` calls | 15 min |
| 🟡 Medium | Unify logging to use `structlog` everywhere | 15 min |
| 🟡 Medium | Make [runtime.py](file:///home/steblik/dev/my_projects/syncforce/src/syncforce/core/runtime.py) lazy instead of import-time | 20 min |
| 🟡 Medium | Build out [Deps](file:///home/steblik/dev/my_projects/syncforce/src/syncforce/pipeline/builder.py#9-12) to include SF conn + settings | 15 min |
| 🟢 Low  | Add unit tests starting with [dates.py](file:///home/steblik/dev/my_projects/syncforce/src/syncforce/utils/dates.py) | 2-3 hr |
| 🟢 Low  | Split [dates.py](file:///home/steblik/dev/my_projects/syncforce/src/syncforce/utils/dates.py) into sub-modules | 30 min |
| 🟢 Low  | Remove commented-out code | 15 min |
| 🟢 Low  | Create Salesforce extraction processor | 2-4 hr |
| 🟢 Low  | Implement or remove `transformer/` package | 1 hr |
