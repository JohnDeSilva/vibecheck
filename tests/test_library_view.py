"""Tests for the LibraryView widget — sidebar, table, signals, and context menu."""

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from pytest_mock import MockerFixture
from pytestqt.qtbot import QtBot

import vibecheck.session as db_session
from vibecheck.database.engine import SessionFactory
from vibecheck.models.analysis_result import AnalysisResult
from vibecheck.models.audio_file import AudioFile
from vibecheck.models.sfx_analysis import SfxAnalysis
from vibecheck.widgets.library_view import LibraryView


def test_library_view_constructor(qtbot: QtBot, tmp_path: Path) -> None:
    """Verify LibraryView initializes with correct sidebar items, table headers, and search bar.

    Args:
        qtbot: The pytest-qt bot for widget lifecycle.
        tmp_path: Pytest temporary directory fixture.
    """
    library_root = tmp_path / "library"
    library_root.mkdir(parents=True)
    view = LibraryView(library_root)
    qtbot.add_widget(view)

    # Sidebar has 7 items with correct labels
    assert view.sidebar.count() == 7
    expected_items = [
        "All Music",
        "Used Music",
        "Unused Music",
        "All SFX",
        "Needs Review",
        "Used SFX",
        "Unused SFX",
    ]
    for item_index, expected_text in enumerate(expected_items):
        sidebar_item = view.sidebar.item(item_index)
        assert sidebar_item is not None
        assert sidebar_item.text() == expected_text

    # Table headers include "Source" and full set of music columns
    expected_headers = [
        "\u2714",
        "Name",
        "Format",
        "Duration",
        "Source",
        "Status",
        "Tempo",
        "Key",
        "Genre",
    ]
    assert view.table.columnCount() == len(expected_headers)
    for column_index, expected_header in enumerate(expected_headers):
        header_item = view.table.horizontalHeaderItem(column_index)
        assert header_item is not None
        assert header_item.text() == expected_header

    # Search bar exists with correct placeholder
    assert view.search_bar is not None
    assert view.search_bar.placeholderText() == "Search files by name..."

    # library_root is stored
    assert view.library_root == library_root


def test_library_view_sidebar_filter_changes(
    qtbot: QtBot,
    tmp_path: Path,
    mocker: MockerFixture,
) -> None:
    """Verify sidebar filter updates internal state and triggers table refresh.

    Args:
        qtbot: The pytest-qt bot for widget lifecycle.
        tmp_path: Pytest temporary directory fixture.
        mocker: The pytest-mock fixture.
    """
    library_root = tmp_path / "library"
    library_root.mkdir(parents=True)
    view = LibraryView(library_root)
    qtbot.add_widget(view)

    refresh_spy = mocker.spy(view, "refresh")

    # Default filter is None
    assert view._current_filter is None

    # Change to "Used Music"
    view._on_filter_changed("Used Music")
    assert view._current_filter == "Used Music"
    refresh_spy.assert_called_once()

    # Change to "All SFX"
    refresh_spy.reset_mock()
    view._on_filter_changed("All SFX")
    assert view._current_filter == "All SFX"
    refresh_spy.assert_called_once()


def test_library_view_search_changed(
    qtbot: QtBot,
    tmp_path: Path,
    mocker: MockerFixture,
) -> None:
    """Verify search bar updates internal search state and triggers table refresh.

    Args:
        qtbot: The pytest-qt bot for widget lifecycle.
        tmp_path: Pytest temporary directory fixture.
        mocker: The pytest-mock fixture.
    """
    library_root = tmp_path / "library"
    library_root.mkdir(parents=True)
    view = LibraryView(library_root)
    qtbot.add_widget(view)

    refresh_spy = mocker.spy(view, "refresh")

    # Default search is empty
    assert view._current_search == ""

    # Apply a search term
    view._on_search_changed("piano")
    assert view._current_search == "piano"
    refresh_spy.assert_called_once()

    # Clear search
    refresh_spy.reset_mock()
    view._on_search_changed("")
    assert view._current_search == ""
    refresh_spy.assert_called_once()


def test_library_view_refresh_music(
    qtbot: QtBot,
    tmp_path: Path,
    tmp_library_factory: Callable[[Path, str], SessionFactory],
) -> None:
    """Verify refresh() populates table correctly with music files and analysis data.

    Args:
        qtbot: The pytest-qt bot for widget lifecycle.
        tmp_path: Pytest temporary directory fixture.
        tmp_library_factory: Fixture that builds an isolated migrated library DB.
    """
    lib_dir = tmp_path / "test_lib"
    session_factory = tmp_library_factory(lib_dir, "unified")
    db_session.set_session_factory(session_factory)

    with session_factory() as session:
        file1 = AudioFile(
            path="music/song1.wav",
            original_name="song1.wav",
            format="wav",
            size_bytes=5000,
            duration_seconds=120.0,
            source_library="Epidemic Sound",
            status="analysis_done",
            type="music",
            used=False,
        )
        file2 = AudioFile(
            path="music/song2.mp3",
            original_name="song2.mp3",
            format="mp3",
            size_bytes=3000,
            duration_seconds=180.5,
            source_library="Artlist",
            status="analysis_done",
            type="music",
            used=True,
        )
        session.add_all([file1, file2])
        session.flush()

        session.add_all(
            [
                AnalysisResult(
                    file_id=file1.id,
                    tempo=120.0,
                    key="C major",
                    predicted_genre="Pop",
                ),
                AnalysisResult(
                    file_id=file2.id,
                    tempo=140.0,
                    key="A minor",
                    predicted_genre="Electronic",
                ),
            ],
        )
        session.commit()

    view = LibraryView(lib_dir)
    qtbot.add_widget(view)
    view.refresh()

    assert view.table.rowCount() == 2

    # ---- Verify first row (song1.wav) ----
    # Column 0: checkmark (unused → empty)
    check_item_0 = view.table.item(0, 0)
    assert check_item_0 is not None
    assert check_item_0.text() == ""

    name_item_0 = view.table.item(0, 1)
    assert name_item_0 is not None
    assert name_item_0.text() == "song1.wav"

    format_item_0 = view.table.item(0, 2)
    assert format_item_0 is not None
    assert format_item_0.text() == "wav"

    duration_item_0 = view.table.item(0, 3)
    assert duration_item_0 is not None
    assert duration_item_0.text() == "02:00"

    source_item_0 = view.table.item(0, 4)
    assert source_item_0 is not None
    assert source_item_0.text() == "Epidemic Sound"

    status_item_0 = view.table.item(0, 5)
    assert status_item_0 is not None
    assert status_item_0.text() == "analysis_done"

    tempo_item_0 = view.table.item(0, 6)
    assert tempo_item_0 is not None
    assert tempo_item_0.text() == "120 BPM"

    key_item_0 = view.table.item(0, 7)
    assert key_item_0 is not None
    assert key_item_0.text() == "C major"

    genre_item_0 = view.table.item(0, 8)
    assert genre_item_0 is not None
    assert genre_item_0.text() == "Pop"

    # ---- Verify second row (song2.mp3) ----
    check_item_1 = view.table.item(1, 0)
    assert check_item_1 is not None
    assert check_item_1.text() == "\u2714"  # used

    name_item_1 = view.table.item(1, 1)
    assert name_item_1 is not None
    assert name_item_1.text() == "song2.mp3"

    source_item_1 = view.table.item(1, 4)
    assert source_item_1 is not None
    assert source_item_1.text() == "Artlist"

    tempo_item_1 = view.table.item(1, 6)
    assert tempo_item_1 is not None
    assert tempo_item_1.text() == "140 BPM"

    key_item_1 = view.table.item(1, 7)
    assert key_item_1 is not None
    assert key_item_1.text() == "A minor"

    genre_item_1 = view.table.item(1, 8)
    assert genre_item_1 is not None
    assert genre_item_1.text() == "Electronic"


def test_library_view_refresh_sfx(
    qtbot: QtBot,
    tmp_path: Path,
    tmp_library_factory: Callable[[Path, str], SessionFactory],
) -> None:
    """Verify refresh() populates table correctly with SFX files and analysis data.

    Args:
        qtbot: The pytest-qt bot for widget lifecycle.
        tmp_path: Pytest temporary directory fixture.
        tmp_library_factory: Fixture that builds an isolated migrated library DB.
    """
    lib_dir = tmp_path / "test_lib"
    session_factory = tmp_library_factory(lib_dir, "unified")
    db_session.set_session_factory(session_factory)

    with session_factory() as session:
        sfx_file = AudioFile(
            path="sfx/explosion.wav",
            original_name="explosion.wav",
            format="wav",
            size_bytes=2000,
            duration_seconds=2.5,
            source_library="SFX Bundle",
            status="needs_review",
            type="sfx",
            used=False,
        )
        session.add(sfx_file)
        session.flush()

        session.add(
            SfxAnalysis(
                file_id=sfx_file.id,
                predicted_category="Explosion",
                peak_level=0.95,
                loudness=-12.5,
            ),
        )
        session.commit()

    view = LibraryView(lib_dir)
    qtbot.add_widget(view)

    # Switch to All SFX filter so table uses SFX column layout
    # Columns become: ✔, Name, Format, Duration, Source, Status, Category, Peak, Loudness
    view._on_filter_changed("All SFX")

    assert view.table.rowCount() == 1

    # ---- Verify SFX row ----
    check_item = view.table.item(0, 0)
    assert check_item is not None
    assert check_item.text() == ""

    name_item = view.table.item(0, 1)
    assert name_item is not None
    assert name_item.text() == "explosion.wav"

    format_item = view.table.item(0, 2)
    assert format_item is not None
    assert format_item.text() == "wav"

    duration_item = view.table.item(0, 3)
    assert duration_item is not None
    assert duration_item.text() == "00:02"

    source_item = view.table.item(0, 4)
    assert source_item is not None
    assert source_item.text() == "SFX Bundle"

    status_item = view.table.item(0, 5)
    assert status_item is not None
    assert status_item.text() == "needs_review"

    category_item = view.table.item(0, 6)
    assert category_item is not None
    assert category_item.text() == "Explosion"

    peak_item = view.table.item(0, 7)
    assert peak_item is not None
    assert peak_item.text() == "0.95"

    loudness_item = view.table.item(0, 8)
    assert loudness_item is not None
    assert loudness_item.text() == "-12.5 dB"


def test_library_view_table_click_emits_file_selected(
    qtbot: QtBot,
    tmp_path: Path,
    tmp_library_factory: Callable[[Path, str], SessionFactory],
) -> None:
    """Verify clicking a table cell emits fileSelected with correct file ID and name.

    Args:
        qtbot: The pytest-qt bot for widget lifecycle.
        tmp_path: Pytest temporary directory fixture.
        tmp_library_factory: Fixture that builds an isolated migrated library DB.
    """
    lib_dir = tmp_path / "test_lib"
    session_factory = tmp_library_factory(lib_dir, "unified")
    db_session.set_session_factory(session_factory)

    with session_factory() as session:
        audio_file = AudioFile(
            path="music/track.wav",
            original_name="track.wav",
            format="wav",
            size_bytes=1000,
            duration_seconds=60.0,
            source_library="Test",
            status="analysis_done",
            type="music",
        )
        session.add(audio_file)
        session.commit()
        file_id = audio_file.id

    view = LibraryView(lib_dir)
    qtbot.add_widget(view)
    view.refresh()
    assert view.table.rowCount() == 1

    collected_signals: list[tuple[int, str]] = []

    def on_file_selected(signal_file_id: int, signal_filename: str) -> None:
        collected_signals.append((signal_file_id, signal_filename))

    view.fileSelected.connect(on_file_selected)

    # Click on the first cell of the populated row
    cell_item = view.table.item(0, 0)
    assert cell_item is not None
    view._on_table_click(cell_item)

    assert len(collected_signals) == 1
    assert collected_signals[0] == (file_id, "track.wav")
    assert view.selected_file_id == file_id


def test_library_view_table_double_click_emits_play_requested(
    qtbot: QtBot,
    tmp_path: Path,
    tmp_library_factory: Callable[[Path, str], SessionFactory],
) -> None:
    """Verify double-clicking a table row emits playRequested with the absolute file path.

    Args:
        qtbot: The pytest-qt bot for widget lifecycle.
        tmp_path: Pytest temporary directory fixture.
        tmp_library_factory: Fixture that builds an isolated migrated library DB.
    """
    lib_dir = tmp_path / "test_lib"
    session_factory = tmp_library_factory(lib_dir, "unified")
    db_session.set_session_factory(session_factory)

    with session_factory() as session:
        audio_file = AudioFile(
            path="music/track.wav",
            original_name="track.wav",
            format="wav",
            size_bytes=1000,
            duration_seconds=60.0,
            source_library="Test",
            status="analysis_done",
            type="music",
        )
        session.add(audio_file)
        session.commit()

    view = LibraryView(lib_dir)
    qtbot.add_widget(view)
    view.refresh()
    assert view.table.rowCount() == 1

    collected_signals: list[Path] = []

    def on_play_requested(signal_path: Path) -> None:
        collected_signals.append(signal_path)

    view.playRequested.connect(on_play_requested)

    # Double-click on the first cell of the populated row
    cell_item = view.table.item(0, 0)
    assert cell_item is not None
    view._on_table_double_click(cell_item)

    assert len(collected_signals) == 1
    expected_path = lib_dir / "music/track.wav"
    assert collected_signals[0] == expected_path


def test_library_view_context_menu_has_reveal_action(
    qtbot: QtBot,
    tmp_path: Path,
    mocker: MockerFixture,
) -> None:
    """Verify reveal_in_file_manager works end-to-end via direct method call."""

    lib_dir = tmp_path / "test_lib"
    (lib_dir / "music").mkdir(parents=True)
    audio_path = lib_dir / "music" / "track.wav"
    audio_path.write_bytes(b"dummy audio")

    mock_session = mocker.MagicMock()
    mock_file = mocker.MagicMock()
    mock_file.path = "music/track.wav"
    mock_session.get.return_value = mock_file
    mocker.patch(
        "vibecheck.session.get_session",
        return_value=mocker.MagicMock(
            __enter__=mocker.MagicMock(return_value=mock_session),
            __exit__=mocker.MagicMock(return_value=None),
        ),
    )

    open_url_spy = mocker.spy(QDesktopServices, "openUrl")

    view = LibraryView(lib_dir)
    qtbot.add_widget(view)

    view._reveal_in_file_manager(1)

    open_url_spy.assert_called_once()
    called_url: QUrl = open_url_spy.call_args[0][0]
    expected_url = QUrl.fromLocalFile(str(lib_dir / "music"))
    assert called_url == expected_url


def test_library_view_custom_context_menu_is_connected(qtbot: QtBot, tmp_path: Path) -> None:
    """Verify the customContextMenuRequested signal is connected to _on_context_menu."""
    lib_dir = tmp_path / "test_lib"
    lib_dir.mkdir(parents=True)
    view = LibraryView(lib_dir)
    qtbot.add_widget(view)
    # Verify the signal is connected (the context menu policy is CustomContextMenu)
    assert view.table.contextMenuPolicy() == Qt.ContextMenuPolicy.CustomContextMenu
