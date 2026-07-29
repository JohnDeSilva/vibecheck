"""SessionFactory provider for dependency injection across the application."""

from contextlib import AbstractContextManager
from pathlib import Path

from sqlalchemy.orm import Session

from vibecheck.database.engine import SessionFactory

_active_session_factory: SessionFactory | None = None
_active_library_root: Path | None = None


def set_library_root(path: Path) -> None:
    """Set the active library root Path for the application."""
    global _active_library_root
    _active_library_root = path


def get_library_root() -> Path | None:
    """Get the active library root Path."""
    return _active_library_root


def set_session_factory(factory: SessionFactory) -> None:
    """Set the active SessionFactory for the application."""
    global _active_session_factory
    _active_session_factory = factory


def get_session_factory() -> SessionFactory:
    """Get the active SessionFactory.

    Raises:
        RuntimeError: If the SessionFactory is not set.
    """
    if _active_session_factory is None:
        raise RuntimeError("SessionFactory has not been initialized. Open a library first.")
    return _active_session_factory


def get_session() -> AbstractContextManager[Session]:
    """Provide a new session context from the active session factory."""
    return get_session_factory()()
