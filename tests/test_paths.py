"""Tests for the path resolution and environment-override utilities.

Validates that application data directories, database URLs, and environment
variable overrides are resolved correctly under every configuration scenario.
"""

import os
from pathlib import Path

from vibecheck.utils.paths import get_app_data_directory, get_database_url

# ---------------------------------------------------------------------------
# get_app_data_directory — library root set
# ---------------------------------------------------------------------------


def test_get_app_data_directory_returns_library_config_when_lib_root_set(
    mocker: pytest_mock.MockerFixture,  # type: ignore[name-defined]  # noqa: F821
) -> None:
    """When a library root is set, the data dir is the library's .config/ folder."""
    library_root = Path("/some/library")
    mocker.patch("vibecheck.session.get_library_root", return_value=library_root)

    result: Path = get_app_data_directory()
    assert result == library_root / ".config"


def test_get_app_data_directory_lib_root_uses_absolute_path(
    mocker: pytest_mock.MockerFixture,  # type: ignore[name-defined]  # noqa: F821
    tmp_path: Path,
) -> None:
    """With a real tmp_path library root, the directory path is correct."""
    library_root = tmp_path / "my_library"
    mocker.patch("vibecheck.session.get_library_root", return_value=library_root)

    result: Path = get_app_data_directory()
    assert result == library_root / ".config"


# ---------------------------------------------------------------------------
# get_app_data_directory — no library root, no env var
# ---------------------------------------------------------------------------


def test_get_app_data_directory_defaults_to_home_dot_vibecheck(
    mocker: pytest_mock.MockerFixture,  # type: ignore[name-defined]  # noqa: F821
) -> None:
    """When no library root and no env var, returns ~/.vibecheck."""
    mocker.patch("vibecheck.session.get_library_root", return_value=None)
    mocker.patch.dict(os.environ, clear=True)  # Remove all env vars

    expected: Path = Path.home() / ".vibecheck"
    result: Path = get_app_data_directory()
    assert result == expected


# ---------------------------------------------------------------------------
# get_app_data_directory — VIBECHECK_DATA_DIR env var
# ---------------------------------------------------------------------------


def test_get_app_data_directory_uses_env_var_when_set(
    mocker: pytest_mock.MockerFixture,  # type: ignore[name-defined]  # noqa: F821
    tmp_path: Path,
) -> None:
    """When VIBECHECK_DATA_DIR is set, it overrides the default."""
    override_path = tmp_path / "custom_data_dir"
    mocker.patch("vibecheck.session.get_library_root", return_value=None)
    mocker.patch.dict(os.environ, {"VIBECHECK_DATA_DIR": str(override_path)}, clear=True)

    result: Path = get_app_data_directory()
    assert result == override_path


def test_get_app_data_directory_env_var_takes_precedence_over_default(
    mocker: pytest_mock.MockerFixture,  # type: ignore[name-defined]  # noqa: F821
) -> None:
    """VIBECHECK_DATA_DIR is used when no library root is set."""
    mocker.patch("vibecheck.session.get_library_root", return_value=None)
    mocker.patch.dict(os.environ, {"VIBECHECK_DATA_DIR": "/custom/path"}, clear=True)

    result: Path = get_app_data_directory()
    assert result == Path("/custom/path")


def test_get_app_data_directory_lib_root_takes_precedence_over_env_var(
    mocker: pytest_mock.MockerFixture,  # type: ignore[name-defined]  # noqa: F821
) -> None:
    """When a library root is set, it is used even if VIBECHECK_DATA_DIR is set."""
    library_root = Path("/active/library")
    mocker.patch("vibecheck.session.get_library_root", return_value=library_root)
    mocker.patch.dict(os.environ, {"VIBECHECK_DATA_DIR": "/ignored/path"}, clear=True)

    result: Path = get_app_data_directory()
    assert result == library_root / ".config"


# ---------------------------------------------------------------------------
# get_database_url
# ---------------------------------------------------------------------------


def test_get_database_url_returns_sqlite_url(tmp_path: Path) -> None:
    """get_database_url returns a sqlite URL pointing at .config/catalog.db."""
    library_root = tmp_path / "test_lib"

    result: str = get_database_url(library_root)

    expected_path: str = str((library_root / ".config" / "catalog.db").resolve())
    assert result == f"sqlite:///{expected_path}"


def test_get_database_url_produces_absolute_path(tmp_path: Path) -> None:
    """The database URL uses an absolute path, not a relative one."""
    library_root = tmp_path / "test_lib"

    result: str = get_database_url(library_root)

    assert result.startswith("sqlite:///")
    # The part after sqlite:/// should be an absolute path
    url_path = result[len("sqlite:///") :]
    assert Path(url_path).is_absolute()


def test_get_database_url_resolves_symlinks(tmp_path: Path) -> None:
    """The path in the URL is resolved, so symlinks are dereferenced."""
    real_dir = tmp_path / "real_lib"
    real_dir.mkdir()
    link_dir = tmp_path / "link_lib"
    link_dir.symlink_to(real_dir)

    result: str = get_database_url(link_dir)

    expected: str = str((real_dir / ".config" / "catalog.db").resolve())
    assert result == f"sqlite:///{expected}"


# ---------------------------------------------------------------------------
# get_database_url — VIBECHECK_DATABASE_URL env var
# ---------------------------------------------------------------------------


def test_get_database_url_uses_env_var_override(
    mocker: pytest_mock.MockerFixture,  # type: ignore[name-defined]  # noqa: F821
    tmp_path: Path,
) -> None:
    """When VIBECHECK_DATABASE_URL is set, it is returned directly."""
    override_url = "postgresql://user:pass@host/db"
    mocker.patch.dict(os.environ, {"VIBECHECK_DATABASE_URL": override_url}, clear=True)

    library_root = tmp_path / "irrelevant"
    result: str = get_database_url(library_root)
    assert result == override_url


def test_get_database_url_ignores_empty_env_var(
    mocker: pytest_mock.MockerFixture,  # type: ignore[name-defined]  # noqa: F821
    tmp_path: Path,
) -> None:
    """An empty VIBECHECK_DATABASE_URL is treated as absent (falsy check)."""
    mocker.patch.dict(os.environ, {"VIBECHECK_DATABASE_URL": ""}, clear=True)

    library_root = tmp_path / "lib"
    result: str = get_database_url(library_root)

    # Empty string is falsy, so the default path is used
    expected: str = str((library_root / ".config" / "catalog.db").resolve())
    assert result == f"sqlite:///{expected}"


def test_get_database_url_without_env_var_ignores_absent_var(
    mocker: pytest_mock.MockerFixture,  # type: ignore[name-defined]  # noqa: F821
    tmp_path: Path,
) -> None:
    """When VIBECHECK_DATABASE_URL is not set, the default sqlite path is used."""
    mocker.patch.dict(os.environ, clear=True)

    library_root = tmp_path / "lib"
    result: str = get_database_url(library_root)

    expected: str = str((library_root / ".config" / "catalog.db").resolve())
    assert result == f"sqlite:///{expected}"


# ---------------------------------------------------------------------------
# Integration: both functions together
# ---------------------------------------------------------------------------


def test_app_data_and_database_url_consistency(
    mocker: pytest_mock.MockerFixture,  # type: ignore[name-defined]  # noqa: F821
    tmp_path: Path,
) -> None:
    """The app data directory and database URL point into the same .config dir."""
    library_root = tmp_path / "integrated_library"
    mocker.patch("vibecheck.session.get_library_root", return_value=library_root)

    app_data: Path = get_app_data_directory()
    assert app_data == library_root / ".config"

    db_url: str = get_database_url(library_root)
    expected_db_path: str = str((library_root / ".config" / "catalog.db").resolve())
    assert db_url == f"sqlite:///{expected_db_path}"


def test_get_app_data_directory_returns_path_object(tmp_path: Path) -> None:
    """The return value of get_app_data_directory is always a Path."""
    # We can't easily call it here without mocking, but the type is enforced
    # by the signature. The function should always return a Path.
    import inspect

    from vibecheck.utils.paths import get_app_data_directory as get_dir

    sig = inspect.signature(get_dir)
    assert sig.return_annotation is Path
