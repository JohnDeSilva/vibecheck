"""Tests for the loguru logger configuration module.

Validates that console and file sinks are configured correctly, that library-
specific log handlers are managed, and that the module-level handler ID
tracking works as expected.
"""

from pathlib import Path

import pytest
from loguru import logger

from vibecheck.utils.logger import (
    configure_library_logger,
    configure_logger,
)

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def _reset_logger_state() -> None:
    """Reset the module-level _library_log_handler_id before every test.

    This prevents state leakage between tests since logger is a module-level
    singleton and _library_log_handler_id is a global module variable.
    """
    import vibecheck.utils.logger as logger_module

    logger_module._library_log_handler_id = None


# ---------------------------------------------------------------------------
# _library_log_handler_id initial state
# ---------------------------------------------------------------------------


def test_library_log_handler_id_is_none_by_default() -> None:
    """_library_log_handler_id starts as None before any library logger config."""
    import importlib

    import vibecheck.utils.logger as logger_module

    importlib.reload(logger_module)

    assert logger_module._library_log_handler_id is None


# ---------------------------------------------------------------------------
# configure_logger
# ---------------------------------------------------------------------------


def test_configure_logger_removes_existing_handlers(
    mocker: pytest_mock.MockerFixture,  # type: ignore[name-defined]  # noqa: F821
    tmp_path: Path,
) -> None:
    """configure_logger calls logger.remove() to clear existing handlers."""
    mock_remove = mocker.patch.object(logger, "remove")
    mocker.patch.object(logger, "add", return_value=1)
    mocker.patch(
        "vibecheck.utils.logger.get_app_data_directory",
        return_value=tmp_path,
    )

    configure_logger()

    mock_remove.assert_called_once_with()


def test_configure_logger_adds_console_and_file_sinks(
    mocker: pytest_mock.MockerFixture,  # type: ignore[name-defined]  # noqa: F821
    tmp_path: Path,
) -> None:
    """configure_logger calls logger.add() twice: once for console, once for file."""
    mocker.patch.object(logger, "remove")
    mock_add = mocker.patch.object(logger, "add", return_value=1)
    mocker.patch(
        "vibecheck.utils.logger.get_app_data_directory",
        return_value=tmp_path,
    )

    configure_logger()

    assert mock_add.call_count == 2


def test_configure_logger_creates_log_directory(
    mocker: pytest_mock.MockerFixture,  # type: ignore[name-defined]  # noqa: F821
    tmp_path: Path,
) -> None:
    """configure_logger creates the logs directory under app data."""
    mocker.patch.object(logger, "remove")
    mocker.patch.object(logger, "add", return_value=1)
    mocker.patch(
        "vibecheck.utils.logger.get_app_data_directory",
        return_value=tmp_path,
    )

    log_directory: Path = tmp_path / "logs"
    assert not log_directory.exists()

    configure_logger()

    assert log_directory.is_dir()


def test_configure_logger_sets_console_log_level_info(
    mocker: pytest_mock.MockerFixture,  # type: ignore[name-defined]  # noqa: F821
    tmp_path: Path,
) -> None:
    """The console handler uses level='INFO' and outputs to sys.stdout."""
    import sys

    mocker.patch.object(logger, "remove")
    mock_add = mocker.patch.object(logger, "add", return_value=1)
    mocker.patch(
        "vibecheck.utils.logger.get_app_data_directory",
        return_value=tmp_path,
    )

    configure_logger()

    # First call should be the console handler
    first_call_args, first_call_kwargs = mock_add.call_args_list[0]
    assert first_call_args[0] is sys.stdout
    assert first_call_kwargs.get("level") == "INFO"


def test_configure_logger_sets_file_log_level_debug(
    mocker: pytest_mock.MockerFixture,  # type: ignore[name-defined]  # noqa: F821
    tmp_path: Path,
) -> None:
    """The file handler uses level='DEBUG' with rotation and retention."""
    mocker.patch.object(logger, "remove")
    mock_add = mocker.patch.object(logger, "add", return_value=1)
    mocker.patch(
        "vibecheck.utils.logger.get_app_data_directory",
        return_value=tmp_path,
    )

    configure_logger()

    # Second call should be the file handler
    second_call_args, second_call_kwargs = mock_add.call_args_list[1]
    expected_log_file: Path = tmp_path / "logs" / "vibecheck.log"
    assert second_call_args[0] == expected_log_file
    assert second_call_kwargs.get("level") == "DEBUG"
    assert second_call_kwargs.get("rotation") == "10 MB"
    assert second_call_kwargs.get("retention") == "5 days"


def test_configure_logger_does_not_crash_when_called_twice(
    mocker: pytest_mock.MockerFixture,  # type: ignore[name-defined]  # noqa: F821
    tmp_path: Path,
) -> None:
    """Calling configure_logger twice is safe and removes handlers each time."""
    mock_remove = mocker.patch.object(logger, "remove")
    mock_add = mocker.patch.object(logger, "add", return_value=1)
    mocker.patch(
        "vibecheck.utils.logger.get_app_data_directory",
        return_value=tmp_path,
    )

    configure_logger()
    configure_logger()

    # remove() should have been called twice (once per invocation)
    assert mock_remove.call_count == 2
    # add() should have been called 4 times (2 per invocation)
    assert mock_add.call_count == 4


# ---------------------------------------------------------------------------
# configure_library_logger
# ---------------------------------------------------------------------------


def test_configure_library_logger_adds_file_handler(
    mocker: pytest_mock.MockerFixture,  # type: ignore[name-defined]  # noqa: F821
    tmp_path: Path,
) -> None:
    """configure_library_logger calls logger.add with a library log path."""
    library_root: Path = tmp_path / "test_library"

    mock_remove = mocker.patch.object(logger, "remove")
    mock_add = mocker.patch.object(logger, "add", return_value=42)

    configure_library_logger(library_root)

    expected_log_file: Path = library_root / ".config" / "logs" / "vibecheck.log"
    mock_add.assert_called_once_with(
        expected_log_file,
        format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {name}:{function}:{line} - {message}",
        level="DEBUG",
        rotation="10 MB",
        retention="5 days",
    )
    mock_remove.assert_not_called()  # No existing handler to remove (fixture reset it)


def test_configure_library_logger_removes_existing_handler(
    mocker: pytest_mock.MockerFixture,  # type: ignore[name-defined]  # noqa: F821
    tmp_path: Path,
) -> None:
    """configure_library_logger removes the previous library handler before adding a new one."""
    library_root: Path = tmp_path / "test_library"

    mock_remove = mocker.patch.object(logger, "remove")
    mock_add = mocker.patch.object(logger, "add", return_value=99)

    # First call establishes the handler
    configure_library_logger(library_root)
    mock_remove.assert_not_called()
    assert mock_add.call_count == 1

    # Second call should remove the old one (id=99) before adding a new one
    configure_library_logger(library_root)

    mock_remove.assert_called_once_with(99)
    assert mock_add.call_count == 2


def test_configure_library_logger_creates_log_directory(
    mocker: pytest_mock.MockerFixture,  # type: ignore[name-defined]  # noqa: F821
    tmp_path: Path,
) -> None:
    """configure_library_logger creates the .config/logs directory structure."""
    mocker.patch.object(logger, "remove")
    mocker.patch.object(logger, "add", return_value=42)

    library_root: Path = tmp_path / "test_library"
    log_directory: Path = library_root / ".config" / "logs"
    assert not log_directory.exists()

    configure_library_logger(library_root)

    assert log_directory.is_dir()


def test_configure_library_logger_sets_correct_level_and_rotation(
    mocker: pytest_mock.MockerFixture,  # type: ignore[name-defined]  # noqa: F821
    tmp_path: Path,
) -> None:
    """The library log handler uses DEBUG level, 10 MB rotation, 5-day retention."""
    mocker.patch.object(logger, "remove")
    mock_add = mocker.patch.object(logger, "add", return_value=42)

    library_root: Path = tmp_path / "some_library"
    configure_library_logger(library_root)

    _call_args, call_kwargs = mock_add.call_args
    assert call_kwargs.get("level") == "DEBUG"
    assert call_kwargs.get("rotation") == "10 MB"
    assert call_kwargs.get("retention") == "5 days"


# ---------------------------------------------------------------------------
# configure_library_logger — updates module-level handler id
# ---------------------------------------------------------------------------


def test_configure_library_logger_updates_handler_id(
    mocker: pytest_mock.MockerFixture,  # type: ignore[name-defined]  # noqa: F821
    tmp_path: Path,
) -> None:
    """After calling configure_library_logger, _library_log_handler_id is updated."""
    import importlib

    import vibecheck.utils.logger as logger_module

    importlib.reload(logger_module)

    mocker.patch.object(logger, "remove")
    mocker.patch.object(logger, "add", return_value=77)

    # The reload resets _library_log_handler_id to None
    assert logger_module._library_log_handler_id is None

    library_root: Path = tmp_path / "another_library"
    logger_module.configure_library_logger(library_root)

    assert logger_module._library_log_handler_id == 77


def test_configure_library_logger_resets_handler_id_on_remove(
    mocker: pytest_mock.MockerFixture,  # type: ignore[name-defined]  # noqa: F821
    tmp_path: Path,
) -> None:
    """When the existing handler is removed, the id is updated to the new value."""
    import importlib

    import vibecheck.utils.logger as logger_module

    importlib.reload(logger_module)

    mock_remove = mocker.patch.object(logger, "remove")
    mock_add = mocker.patch.object(logger, "add", return_value=55)

    logger_module.configure_library_logger(tmp_path / "first")
    assert logger_module._library_log_handler_id == 55

    # Second call with a new return value
    mock_add.return_value = 66
    logger_module.configure_library_logger(tmp_path / "second")

    assert logger_module._library_log_handler_id == 66
    mock_remove.assert_called_once_with(55)


# ---------------------------------------------------------------------------
# Integration: configure_logger then configure_library_logger
# ---------------------------------------------------------------------------


def test_configure_both_does_not_raise(
    mocker: pytest_mock.MockerFixture,  # type: ignore[name-defined]  # noqa: F821
    tmp_path: Path,
) -> None:
    """Calling configure_logger followed by configure_library_logger is safe."""
    mock_remove = mocker.patch.object(logger, "remove")
    mock_add = mocker.patch.object(logger, "add", return_value=1)
    mocker.patch(
        "vibecheck.utils.logger.get_app_data_directory",
        return_value=tmp_path,
    )

    configure_logger()

    library_root: Path = tmp_path / "lib"
    configure_library_logger(library_root)

    # No exception means success
    # configure_logger: remove called once, add called twice
    # configure_library_logger: remove not called (handlers reset by fixture),
    #   add called once
    # Total: remove=1, add=3
    assert mock_remove.call_count == 1
    assert mock_add.call_count == 3


def test_log_directory_is_created_by_both_functions(
    mocker: pytest_mock.MockerFixture,  # type: ignore[name-defined]  # noqa: F821
    tmp_path: Path,
) -> None:
    """Both configure functions create their respective log directories."""
    mocker.patch.object(logger, "remove")
    mocker.patch.object(logger, "add", return_value=1)
    mocker.patch(
        "vibecheck.utils.logger.get_app_data_directory",
        return_value=tmp_path,
    )

    configure_logger()
    assert (tmp_path / "logs").is_dir()

    library_root: Path = tmp_path / "lib_with_logs"
    configure_library_logger(library_root)
    assert (library_root / ".config" / "logs").is_dir()
