"""Run Alembic database migrations at runtime.

Migrations are embedded as package data so they work both during development
and inside a PyInstaller-frozen executable.
"""

from importlib.resources import as_file, files
from pathlib import Path

from alembic import command
from alembic.config import Config
from loguru import logger


def run_migrations(database_url: str) -> None:
    """Run pending Alembic migrations against the given database URL.

    This is called once at application startup to ensure the schema is up to
    date.  In a frozen app (PyInstaller), the alembic directory is resolved
    from the embedded package data, not from the filesystem.

    Args:
        database_url: Full SQLAlchemy database URL, e.g.
            ``sqlite:///path/to/catalog.db``.
    """
    resource = files("vibecheck.alembic")
    with as_file(resource) as alembic_directory:
        alembic_ini: Path = alembic_directory / "alembic.ini"

        if not alembic_ini.exists():
            logger.error("Alembic configuration not found at {}", alembic_ini)
            return

        logger.info("Running database migrations from {}", alembic_directory)
        alembic_configuration: Config = Config(str(alembic_ini))
        alembic_configuration.set_main_option("script_location", str(alembic_directory))
        alembic_configuration.set_main_option("sqlalchemy.url", database_url)

        command.upgrade(alembic_configuration, "head")
        logger.info("Database migrations complete (head)")
