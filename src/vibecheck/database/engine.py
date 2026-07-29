"""Database engine factory and session management.

Provides a SessionFactory that creates SQLAlchemy sessions with dependency
injection friendly interfaces.  Callers receive a session instance via a
context manager that handles commit/rollback automatically.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Protocol

from loguru import logger
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from vibecheck.database.migrations import run_migrations


class SessionFactory(Protocol):
    """Callable that yields a SQLAlchemy Session as a context manager.

    Usage::

        with session_factory() as session:
            session.add(some_object)
    """

    def __call__(self) -> Iterator[Session]: ...


def _build_database_url(library_root: Path) -> str:
    """Build a SQLite database URL for the given library directory."""
    database_path: Path = library_root / "catalog.db"
    return f"sqlite:///{database_path.resolve()}"


def create_session_factory(library_root: Path) -> SessionFactory:
    """Create a configured SessionFactory for a library's catalog database.

    The factory will:
      1. Run any pending Alembic migrations on open.
      2. Provide per-call sessions that auto-commit or rollback on exit.

    Args:
        library_root: Absolute path to the library root directory.

    Returns:
        A context-manager callable that yields SQLAlchemy Session objects.
    """
    database_url: str = _build_database_url(library_root)
    logger.info("Opening database at {}", database_url)

    engine = create_engine(
        database_url,
        connect_args={"check_same_thread": False},
        echo=False,
    )

    run_migrations(database_url)

    session_maker: sessionmaker[Session] = sessionmaker(bind=engine)

    @contextmanager
    def session_factory() -> Iterator[Session]:
        session: Session = session_maker()
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    return session_factory
