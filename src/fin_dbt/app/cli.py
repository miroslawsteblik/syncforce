import asyncio

import click
from rich import box
from rich.console import Console
from rich.table import Table
from sqlalchemy import text

from fin_dbt.app.orchestrator import Orchestrator
from fin_dbt.config.loader import Operation, get_processors_pipeline_config, get_task_config
from fin_dbt.config.settings import Environment, Settings
from fin_dbt.db.conn import PostgresAuthenticator, PostgresConnectionManager
from fin_dbt.utils.logging import get_logger, setup_logging

logger = get_logger(__name__)


@click.group()
@click.option("--prod", "is_prod", is_flag=True, help="Run in production mode.")
@click.pass_context
def cli(ctx: click.Context, is_prod: bool) -> None:
    """CLI for fin_dbt"""
    ctx.ensure_object(dict)
    env_file = ".env.prod" if is_prod else ".env"

    settings = Settings(_env_file=env_file)
    settings.environment = Environment.PRODUCTION if is_prod else Environment.DEVELOPMENT
    ctx.obj["settings"] = settings
    auth = PostgresAuthenticator(settings)
    ctx.obj["postgres_manager"] = PostgresConnectionManager(auth)

    setup_logging(level=settings.logging.level)
    logger.info("CLI started", settings=settings.model_dump())


@cli.command()
@click.pass_context
def test_connection(ctx: click.Context) -> None:
    """Test connection to database"""
    postgres_manager: PostgresConnectionManager = ctx.obj["postgres_manager"]
    try:
        with postgres_manager.connect() as conn:
            result = conn.execute(text("SELECT 1"))
            if result.scalar() == 1:
                click.echo("Connection successful")
            else:
                click.echo("Connection failed")
    except Exception as e:
        click.echo(f"Connection failed: {e}")
    finally:
        postgres_manager.disconnect()


@cli.command()
@click.option("--include-disabled", "include_disabled", is_flag=True, help="Include disabled tasks.")
@click.option("--tags", "tags", multiple=True, help="Filter by tags.")
@click.pass_context
def show_config(ctx: click.Context, include_disabled: bool = False, tags: tuple[str, ...] = ()) -> None:
    """Show task configurations"""

    task_configs = get_task_config()

    tasks = list(task_configs)
    if not include_disabled:
        tasks = [t for t in tasks if t.enabled]

    if tags:
        tag_set = set(tags)
        tasks = [t for t in tasks if set(t.tags).intersection(tag_set)]

    if not tasks:
        click.echo("No tasks found")
        return

    title = f"Tasks ({len(tasks)} total)"

    table = Table(title=title, box=box.ROUNDED, show_header=True, header_style="bold")

    table.add_column("#", style="dim", width=5)
    table.add_column("Name", style="dim", width=20)
    table.add_column("Operation", style="dim", width=20)
    table.add_column("Source Dir", style="dim", width=20)
    table.add_column("Output Dir", style="dim", width=20)
    table.add_column("Archive Dir", style="dim", width=20)
    table.add_column("Tmp Dir", style="dim", width=20)
    table.add_column("File Pattern", style="dim", width=20)
    table.add_column("Latest File Tag", style="dim", width=20)
    table.add_column("Table Name", style="dim", width=20)
    table.add_column("Target File Name", style="dim", width=20)
    table.add_column("Enabled", style="dim", width=20)
    table.add_column("Tags", style="dim", width=20)

    for count, task in enumerate(tasks, 1):
        table.add_row(
            str(count),
            task.name,
            task.operation,
            str(task.source_dir),
            str(task.output_dir),
            str(task.archive_dir),
            str(task.tmp_dir),
            str(task.file_pattern),
            str(task.latest_file_tag),
            task.table_name,
            task.target_file,
            str(task.enabled),
            ", ".join(task.tags) if task.tags else "",
        )

    console = Console()
    console.print(table)


@cli.command()
@click.option("--name", "name", type=str, help="Task name.")
@click.option("--operation", "-op", type=str, required=True, help="Operation.")
@click.option("--include-disabled", "include_disabled", is_flag=True, help="Include disabled tasks.")
@click.option("--tags", "tags", multiple=True, help="Filter by tags.")
@click.pass_context
def run(
    ctx: click.Context,
    name: str | None = None,
    include_disabled: bool = False,
    tags: tuple[str, ...] = (),
    operation: str | None = None,
) -> None:
    """Run tasks"""

    operation = Operation(operation)
    postgres_manager = ctx.obj["postgres_manager"]
    task_configs = get_task_config()
    pipeline_configs = get_processors_pipeline_config()

    tags_set = set(tags) if tags else None

    valid_tasks = [
        t
        for t in task_configs
        if t.operation == operation
        and (include_disabled or t.enabled)
        and (not tags_set or set(t.tags).intersection(tags_set))
    ]
    if name is not None and not [t for t in valid_tasks if t.name == name]:
        raise ValueError(f"Task {name} not found")

    orchestrator = Orchestrator(postgres_manager, task_configs, pipeline_configs, ctx.obj["settings"])

    result = asyncio.run(
        orchestrator.run(
            name=name,
            operation=operation,
            tags=tags_set,
            include_disabled=include_disabled,
        )
    )

    print(result)
