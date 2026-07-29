"""Tests for the Send2Trash wrapper utility.

Covers success, non-existent file, and exception handling branches
of the move_to_trash function.
"""

from pathlib import Path

import pytest

from vibecheck.utils.trash import move_to_trash

# ---------------------------------------------------------------------------
# move_to_trash — success
# ---------------------------------------------------------------------------


def test_move_to_trash_returns_true_for_existing_file(
    mocker: pytest_mock.MockerFixture,  # type: ignore[name-defined]  # noqa: F821
    tmp_path: Path,
) -> None:
    """move_to_trash returns True when the file exists and send2trash succeeds."""
    test_file: Path = tmp_path / "test_file.txt"
    test_file.write_text("content")

    mock_send2trash = mocker.patch("vibecheck.utils.trash.send2trash", return_value=None)

    result: bool = move_to_trash(test_file)
    assert result is True
    mock_send2trash.assert_called_once_with(str(test_file.resolve()))


def test_move_to_trash_calls_send2trash_with_resolved_path(
    mocker: pytest_mock.MockerFixture,  # type: ignore[name-defined]  # noqa: F821
    tmp_path: Path,
) -> None:
    """send2trash is called with the resolved absolute path string."""
    test_file: Path = tmp_path / "some_file.wav"
    test_file.write_text("data")

    mock_send2trash = mocker.patch("vibecheck.utils.trash.send2trash", return_value=None)

    move_to_trash(test_file)

    expected_path: str = str(test_file.resolve())
    mock_send2trash.assert_called_once_with(expected_path)


def test_move_to_trash_works_with_directories(
    mocker: pytest_mock.MockerFixture,  # type: ignore[name-defined]  # noqa: F821
    tmp_path: Path,
) -> None:
    """move_to_trash also handles directories."""
    test_directory: Path = tmp_path / "some_directory"
    test_directory.mkdir()

    mock_send2trash = mocker.patch("vibecheck.utils.trash.send2trash", return_value=None)

    result: bool = move_to_trash(test_directory)
    assert result is True
    mock_send2trash.assert_called_once_with(str(test_directory.resolve()))


# ---------------------------------------------------------------------------
# move_to_trash — file does not exist
# ---------------------------------------------------------------------------


def test_move_to_trash_returns_false_when_file_does_not_exist(
    mocker: pytest_mock.MockerFixture,  # type: ignore[name-defined]  # noqa: F821
    tmp_path: Path,
) -> None:
    """move_to_trash returns False when the file does not exist."""
    missing_file: Path = tmp_path / "nonexistent.txt"
    assert not missing_file.exists()

    mock_send2trash = mocker.patch("vibecheck.utils.trash.send2trash")

    result: bool = move_to_trash(missing_file)
    assert result is False
    mock_send2trash.assert_not_called()


def test_move_to_trash_does_not_call_send2trash_for_missing_file(
    mocker: pytest_mock.MockerFixture,  # type: ignore[name-defined]  # noqa: F821
    tmp_path: Path,
) -> None:
    """send2trash must NOT be called when the file is missing."""
    missing_file: Path = tmp_path / "ghost.mp3"

    mock_send2trash = mocker.patch("vibecheck.utils.trash.send2trash")

    move_to_trash(missing_file)
    mock_send2trash.assert_not_called()


def test_move_to_trash_returns_false_when_path_is_empty_string_path(
    mocker: pytest_mock.MockerFixture,  # type: ignore[name-defined]  # noqa: F821
) -> None:
    """move_to_trash returns False for a non-existent Path even if it looks valid."""
    # A Path with an empty string resolved to cwd usually doesn't exist at the
    # intended location.  Use a clearly non-existent absolute path.
    non_existent = Path("/dev/null/nonexistent_path_xyzzy")
    if non_existent.exists():
        pytest.skip("Path unexpectedly exists on this system")

    mock_send2trash = mocker.patch("vibecheck.utils.trash.send2trash")

    result: bool = move_to_trash(non_existent)
    assert result is False
    mock_send2trash.assert_not_called()


# ---------------------------------------------------------------------------
# move_to_trash — send2trash raises an exception
# ---------------------------------------------------------------------------


def test_move_to_trash_returns_false_when_send2trash_raises_os_error(
    mocker: pytest_mock.MockerFixture,  # type: ignore[name-defined]  # noqa: F821
    tmp_path: Path,
) -> None:
    """move_to_trash returns False when send2trash raises OSError."""
    test_file: Path = tmp_path / "protected.wav"
    test_file.write_text("content")

    mocker.patch(
        "vibecheck.utils.trash.send2trash",
        side_effect=OSError(13, "Permission denied"),
    )

    result: bool = move_to_trash(test_file)
    assert result is False


def test_move_to_trash_returns_false_when_send2trash_raises_runtime_error(
    mocker: pytest_mock.MockerFixture,  # type: ignore[name-defined]  # noqa: F821
    tmp_path: Path,
) -> None:
    """move_to_trash returns False when send2trash raises RuntimeError."""
    test_file: Path = tmp_path / "locked.sfx"
    test_file.write_text("content")

    mocker.patch(
        "vibecheck.utils.trash.send2trash",
        side_effect=RuntimeError("Trash service unavailable"),
    )

    result: bool = move_to_trash(test_file)
    assert result is False


def test_move_to_trash_catches_generic_exception(
    mocker: pytest_mock.MockerFixture,  # type: ignore[name-defined]  # noqa: F821
    tmp_path: Path,
) -> None:
    """Any exception from send2trash is caught and results in False."""
    test_file: Path = tmp_path / "weird.file"
    test_file.write_text("data")

    mocker.patch(
        "vibecheck.utils.trash.send2trash",
        side_effect=Exception("Unexpected failure"),
    )

    result: bool = move_to_trash(test_file)
    assert result is False


# ---------------------------------------------------------------------------
# Edge cases
# ---------------------------------------------------------------------------


def test_move_to_trash_accepts_non_absolute_path(
    mocker: pytest_mock.MockerFixture,  # type: ignore[name-defined]  # noqa: F821
    tmp_path: Path,
) -> None:
    """move_to_trash works with a relative path as long as it's resolvable."""
    # Create a file in a known directory and pass a relative path to it
    original_cwd: Path = Path.cwd()
    target_dir: Path = tmp_path / "relative_test"
    target_dir.mkdir()
    test_file: Path = target_dir / "rel_file.txt"
    test_file.write_text("relative")

    mock_send2trash = mocker.patch("vibecheck.utils.trash.send2trash", return_value=None)

    # Change to the parent dir and use a relative path
    import os as os_module

    os_module.chdir(str(target_dir))
    try:
        relative_path = Path("rel_file.txt")
        result: bool = move_to_trash(relative_path)
        assert result is True
        # send2trash should be called with the resolved absolute path
        mock_send2trash.assert_called_once_with(str(test_file.resolve()))
    finally:
        os_module.chdir(str(original_cwd))
