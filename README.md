# ⚡ SyncForce

A Python CLI application for syncing data between **Salesforce** and **PostgreSQL**, with **dbt** for transformations. Extracts data from Salesforce, lands it into Postgres, and transforms it through a layered dbt project.

---

## Architecture

```
┌─────────────┐      ┌──────────────────┐      ┌──────────────┐      ┌─────────────┐
│  Salesforce  │ ───▶ │  SyncForce CLI   │ ───▶ │  PostgreSQL  │ ───▶ │     dbt     │
│   (Source)   │      │  Extract & Load  │      │  (Raw Layer) │      │ (Transform) │
└─────────────┘      └──────────────────┘      └──────────────┘      └─────────────┘
                              │                                        │
                              │  Polars for data processing            │  staging → intermediate
                              │  YAML-driven pipelines & tasks         │  → core → marts
                              ▼                                        ▼
```

## Features

- **Salesforce Authentication** — supports **Username-Password** and **JWT Bearer** flows with automatic token caching
- **PostgreSQL Integration** — bulk loads via ADBC driver, managed connections with SQLAlchemy
- **YAML-Driven Pipelines** — declarative task and pipeline definitions with column mapping, file patterns, and tags
- **dbt Transformations** — layered model architecture (staging → intermediate → core → marts) with Elementary for observability
- **Async Orchestration** — concurrent task execution with structured logging via `structlog`
- **Environment Management** — Pydantic settings with `.env` / `.env.prod` support and nested config via `__` delimiter

## Tech Stack

| Category       | Libraries                                         |
|----------------|---------------------------------------------------|
| Data           | Polars, ADBC Driver                               |
| Database       | SQLAlchemy, psycopg2, PostgreSQL                  |
| Salesforce     | simple-salesforce, PyJWT, cryptography, requests   |
| Transforms     | dbt-core, dbt-postgres                            |
| Config         | Pydantic, pydantic-settings, python-dotenv, PyYAML |
| CLI / Logging  | Click, Rich, structlog                            |
| Quality        | Ruff, mypy, Bandit, pre-commit, pytest            |

## Installation

Requires **Python ≥ 3.12** and [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/miroslawsteblik/syncforce.git
cd syncforce
uv sync
```

## Configuration

### Environment Variables

Copy the example and fill in your credentials:

```bash
cp .env.example .env
```

Key variables (use `__` as nested delimiter):

```env
# PostgreSQL
POSTGRES__HOST=localhost
POSTGRES__PORT=5432
POSTGRES__USER=your_user
POSTGRES__PASSWORD=your_password
POSTGRES__DATABASE=your_db

# Salesforce
SALESFORCE__AUTH_METHOD=user_pass          # or "jwt"
SALESFORCE__USERNAME=user@example.com
SF_PASSWORD=your_password
SF_SECURITY_TOKEN=your_token
SF_CONSUMER_KEY=your_consumer_key
SF_CONSUMER_SECRET=your_consumer_secret
SALESFORCE__DOMAIN=test                    # "test" for sandbox, "login" for production
```

### Task Definitions — `tasks.yaml`

Define extraction tasks with source/target directories, file patterns, column mappings, and tags:

```yaml
version: 1

tasks:
  - name: csv_test
    operation: xls
    source_dir: raw
    output_dir: processed
    file_pattern: "*.csv"
    table_name: source_pyload.csv_test
    column_config:
      id:
        source: id
        target: id
        type: string
        required: true
    tags: [test, csv, daily]
```

### Pipeline Definitions — `pipelines.yaml`

Chain processors into ordered pipelines per operation type:

```yaml
version: 1

pipelines:
  - operation: xls
    processors:
      - discover_csv_files
      - read_csv
      - write_csv
      - insert_db
```

## Usage

```bash
# Test database connection
syncf test-db

# Test Salesforce connection
syncf test-sf

# Show task configurations
syncf show-config
syncf show-config --include-disabled --tags daily

# Run pipeline tasks
syncf run --operation xls
syncf run --operation xls --name csv_test --tags daily
```

## dbt

The dbt project uses a layered model architecture:

```
dbt/
├── models/
│   ├── staging/        # 1:1 source mirrors, light cleaning
│   ├── intermediate/   # business logic joins
│   ├── core/           # canonical entities
│   └── marts/          # consumption-ready aggregates
├── seeds/
├── snapshots/
├── tests/
└── macros/
```

Run dbt separately:

```bash
dbt run --profiles-dir .
dbt test --profiles-dir .
```

## Project Structure

```
syncforce/
├── src/syncforce/
│   ├── app/            # CLI and orchestrator
│   ├── config/         # Pydantic settings & YAML loader
│   ├── core/           # Runtime, paths, context
│   ├── db/             # PostgreSQL auth & connection manager
│   ├── salesforce/     # Auth flows (JWT, user-pass), connection manager
│   ├── pipeline/       # Pipeline builder & task runner
│   ├── processors/     # Discover, read, write, insert processors
│   ├── transformer/    # dbt integration
│   └── utils/          # Logging, dates, job context
├── dbt/                # dbt models, seeds, snapshots, macros
├── queries/            # SQL query files
├── tasks.yaml          # Task definitions
├── pipelines.yaml      # Pipeline definitions
├── pyproject.toml
└── dbt_project.yml
```

## Development

```bash
# Install dev dependencies
uv sync --group dev

# Run linting
ruff check src/
ruff format src/

# Run tests
pytest

# Pre-commit hooks (ruff, bandit, secret detection)
pre-commit install
pre-commit run --all-files
```

## License

Private project — all rights reserved.