import click
from sqlalchemy import text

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

    from fin_dbt.config.settings import Environment, Settings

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
