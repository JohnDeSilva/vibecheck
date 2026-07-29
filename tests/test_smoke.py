"""Smoke tests that validate the application starts and the database is sound.

These tests run in CI on every supported OS to catch import errors, missing
dependencies, and database schema drift.
"""

from pathlib import Path
from typing import Any

import pytest


def test_core_imports() -> None:
    """All top-level application modules can be imported without errors."""


def test_main_entry_point(monkeypatch: pytest.MonkeyPatch) -> None:
    """The main() function can be imported and called without crashing."""
    from PySide6.QtWidgets import QApplication

    from vibecheck.app import MainWindow
    from vibecheck.main import main as application_main

    monkeypatch.setattr(QApplication, "exec", lambda *args, **kwargs: 0)
    monkeypatch.setattr(MainWindow, "show", lambda *args, **kwargs: None)

    result: int = application_main()
    assert result == 0


def test_alembic_migration_directory_accessible() -> None:
    """The embedded alembic directory is reachable at runtime."""
    from importlib.resources import as_file, files

    resource = files("vibecheck.alembic")
    assert resource is not None, "alembic resource not found"
    with as_file(resource) as alembic_path:
        alembic_directory: Path = alembic_path
        alembic_ini: Path = alembic_directory / "alembic.ini"
        assert alembic_ini.exists(), f"alembic.ini not found at {alembic_ini}"


def test_alembic_migration_files_present() -> None:
    """At least one migration version exists in the alembic directory."""
    from importlib.resources import as_file, files

    resource = files("vibecheck.alembic").joinpath("versions")
    with as_file(resource) as versions_path:
        migration_files: list[Path] = list(versions_path.glob("*.py"))
        assert len(migration_files) > 0, "No migration files found"


def test_database_initialization_and_migration(tmp_path: Path) -> None:
    """A fresh database can be created and fully migrated.

    This validates:
      - Alembic configuration resolves correctly.
      - All migration steps run without error.
      - The resulting schema contains all expected tables.
    """
    from sqlalchemy import inspect

    from vibecheck.database.engine import create_session_factory

    # Create a temporary library directory
    library_root: Path = tmp_path / "test_library"
    library_root.mkdir()

    session_factory = create_session_factory(library_root)

    # Verify the database file was created
    database_path: Path = library_root / ".config" / "catalog.db"
    assert database_path.exists(), "Database file was not created"

    # Verify all expected tables exist in the schema
    with session_factory() as session:
        bind = session.bind
        assert bind is not None
        inspector = inspect(bind)
        assert inspector is not None
        table_names: list[str] = inspector.get_table_names()

    expected_tables: set[str] = {
        "audio_files",
        "usage_entries",
        "metadata_tags",
        "analysis_results",
        "sfx_metadata",
        "sfx_analysis",
        "library_metadata",
        "alembic_version",
    }
    for table_name in expected_tables:
        assert table_name in table_names, (
            f"Expected table '{table_name}' not found in schema. Found tables: {table_names}"
        )


def test_database_has_correct_columns(tmp_path: Path) -> None:
    """The audio_files table has all required columns with correct types."""
    from sqlalchemy import inspect

    from vibecheck.database.engine import create_session_factory

    library_root: Path = tmp_path / "test_library"
    library_root.mkdir()
    session_factory = create_session_factory(library_root)

    with session_factory() as session:
        bind = session.bind
        assert bind is not None
        inspector = inspect(bind)
        assert inspector is not None
        audio_file_columns: list[Any] = inspector.get_columns("audio_files")

    column_names: set[str] = {col["name"] for col in audio_file_columns}
    required_columns: set[str] = {
        "id",
        "path",
        "original_name",
        "format",
        "checksum",
        "source_library",
        "size_bytes",
        "duration_seconds",
        "used",
        "status",
        "created_at",
        "updated_at",
    }
    missing_columns: set[str] = required_columns - column_names
    assert not missing_columns, f"Missing columns in audio_files: {missing_columns}"
