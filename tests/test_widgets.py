"""Tests for the PySide6 widgets and dialogs."""

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtMultimedia import QMediaPlayer
from pytest_mock import MockerFixture
from pytestqt.qtbot import QtBot

import vibecheck.session as db_session
from vibecheck.database.engine import SessionFactory
from vibecheck.dialogs.mark_used_dialog import MarkUsedDialog
from vibecheck.dialogs.review_sfx_dialog import ReviewSfxDialog
from vibecheck.dialogs.welcome_dialog import WelcomeDialog
from vibecheck.models.audio_file import AudioFile
from vibecheck.models.metadata_tag import MetadataTag
from vibecheck.widgets.library_view import LibraryView
from vibecheck.widgets.metadata_panel import MetadataPanel
from vibecheck.widgets.playback_bar import PlaybackBar


def test_welcome_dialog_create_new(qtbot: QtBot, tmp_path: Path) -> None:
    """Validate welcome dialog inputs and fields."""
    dialog = WelcomeDialog()
    qtbot.add_widget(dialog)

    # Set library path
    dialog.folder_input.setText(str(tmp_path))

    dialog.create_button.click()

    assert dialog.library_path == tmp_path
    assert dialog.library_type == "unified"


def test_mark_used_dialog(qtbot: QtBot) -> None:
    """Validate mark used dialog validations and inputs."""
    dialog = MarkUsedDialog("song.mp3")
    qtbot.add_widget(dialog)

    dialog.project_input.setText("Promo 2026")
    dialog.role_input.setText("background")
    dialog.notes_input.setText("cut at 10s")

    dialog.ok_button.click()

    project, role, notes = dialog.get_data()
    assert project == "Promo 2026"
    assert role == "background"
    assert notes == "cut at 10s"


def test_review_sfx_dialog(qtbot: QtBot) -> None:
    """Validate SFX prediction review dialog selections."""
    dialog = ReviewSfxDialog("laser.wav", "Weapons", 0.85, "Impact (10%)")
    qtbot.add_widget(dialog)

    assert dialog.category_combo.currentText() == "Weapons"

    # Change selection
    dialog.category_combo.setCurrentText("Impact")
    dialog.confirm_button.click()

    assert dialog.selected_category == "Impact"


def test_playback_bar(
    qtbot: QtBot,
    mocker: MockerFixture,
    tmp_path: Path,
    test_wav_factory: Callable[[Path, float, float], Path],
) -> None:
    """Validate playback bar UI state changes."""
    # Mock media player to prevent initializing native Pipewire/ALSA driver
    mock_player_class = mocker.patch("vibecheck.widgets.playback_bar.QMediaPlayer")
    mocker.patch("vibecheck.widgets.playback_bar.QAudioOutput")

    mock_player = mock_player_class.return_value
    mock_player.playbackState.return_value = QMediaPlayer.PlaybackState.StoppedState

    bar = PlaybackBar()
    qtbot.add_widget(bar)

    wav = test_wav_factory(tmp_path / "play.wav", 1.0, 440.0)
    bar.load_audio(wav)

    assert bar.play_button.text() == "▶"

    bar.toggle_play()
    assert bar.play_button.text() == "⏸"


def test_metadata_panel(
    qtbot: QtBot,
    tmp_path: Path,
    tmp_library_factory: Callable[[Path, str], SessionFactory],
) -> None:
    """Validate metadata panel edits and db updates."""
    lib_dir = tmp_path / "music_lib"
    session_factory = tmp_library_factory(lib_dir, "music")
    db_session.set_session_factory(session_factory)

    # Insert stub file
    with session_factory() as session:
        audio_file = AudioFile(
            path="track.mp3",
            original_name="track.mp3",
            format="mp3",
            size_bytes=1000,
            status="pending",
        )
        session.add(audio_file)
        session.commit()

        tag = MetadataTag(
            file_id=audio_file.id,
            title="Track Title",
            artist="Artist Name",
        )
        session.add(tag)
        session.commit()
        file_id = audio_file.id

    panel = MetadataPanel()
    qtbot.add_widget(panel)

    panel.load_file(file_id)
    assert panel.title_input.text() == "Track Title"
    assert panel.artist_input.text() == "Artist Name"

    # Update metadata
    panel.title_input.setText("New Track Title")
    panel.artist_input.setText("Awesome Artist")
    panel.save_button.click()

    # Verify changes committed to DB
    with session_factory() as session:
        updated_tag = session.get(MetadataTag, file_id)
        assert updated_tag is not None
        assert updated_tag.title == "New Track Title"
        assert updated_tag.artist == "Awesome Artist"


def test_library_view_filtering(
    qtbot: QtBot,
    tmp_path: Path,
    tmp_library_factory: Callable[[Path, str], SessionFactory],
) -> None:
    """Validate sidebar clicks filter file list in LibraryView."""
    lib_dir = tmp_path / "music_lib"
    session_factory = tmp_library_factory(lib_dir, "music")
    db_session.set_session_factory(session_factory)

    # Insert files with different statuses
    with session_factory() as session:
        file1 = AudioFile(
            path="f1.wav",
            original_name="f1.wav",
            format="wav",
            size_bytes=100,
            status="needs_review",
            type="sfx",
        )
        file2 = AudioFile(
            path="f2.wav",
            original_name="f2.wav",
            format="wav",
            size_bytes=100,
            status="analysis_done",
            type="music",
        )
        session.add(file1)
        session.add(file2)
        session.commit()

    view = LibraryView(lib_dir)
    qtbot.add_widget(view)

    view.refresh()
    assert view.table.rowCount() == 1  # only file2 (music) is shown in All Music view

    # Click "Needs Review" filter (which triggers SFX view type)
    items = view.sidebar.findItems("Needs Review", Qt.MatchFlag.MatchExactly)
    assert len(items) == 1
    view.sidebar.setCurrentItem(items[0])
    assert view.table.rowCount() == 1  # only file1 (sfx needs_review) is shown
    col1_item = view.table.item(0, 1)
    assert col1_item is not None
    assert col1_item.text() == "f1.wav"
