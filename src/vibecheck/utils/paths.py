"""Path resolution and environment overrides for Vibecheck."""

import os
from pathlib import Path


def get_app_data_directory() -> Path:
    """Return the path to the application data directory.

    If a library is open, this is localized inside the library's '.config/' folder.
    Otherwise it defaults to ~/.vibecheck/.
    """
    import vibecheck.session as db_session

    lib_root = db_session.get_library_root()
    if lib_root is not None:
        return lib_root / ".config"

    override_dir = os.getenv("VIBECHECK_DATA_DIR")
    if override_dir:
        return Path(override_dir)
    return Path.home() / ".vibecheck"


def get_database_url(library_root: Path) -> str:
    """Build a SQLite database URL for the given library directory.

    Supports overriding via the VIBECHECK_DATABASE_URL environment variable.
    """
    override_url = os.getenv("VIBECHECK_DATABASE_URL")
    if override_url:
        return override_url
    database_path: Path = library_root / ".config" / "catalog.db"
    return f"sqlite:///{database_path.resolve()}"
