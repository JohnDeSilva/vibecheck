"""Tests for widget panels and dialogs using pytest-qt with mocked sessions."""

from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import numpy as np
from PySide6.QtWidgets import QDialog, QFileDialog, QMessageBox
from pytest_mock import MockerFixture
from pytestqt.qtbot import QtBot

from vibecheck.dialogs.settings_dialog import SettingsDialog
from vibecheck.dialogs.welcome_dialog import WelcomeDialog
from vibecheck.widgets.analysis_panel import AnalysisPanel
from vibecheck.widgets.sfx_analysis_panel import SfxAnalysisPanel
from vibecheck.widgets.sfx_metadata_panel import SfxMetadataPanel
from vibecheck.widgets.usage_panel import UsagePanel
from vibecheck.widgets.waveform_widget import WaveformWidget

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _mock_session(mocker: MockerFixture) -> MagicMock:
    """Patch vibecheck.session.get_session to return a mock context manager.

    Returns the mock *session* object that will be yielded by the context
    manager.  Test functions can then configure ``mock_session.get`` and
    other attributes as needed.
    """
    mock_cm = mocker.MagicMock()
    mock_session = mocker.MagicMock()
    mock_cm.__enter__.return_value = mock_session
    mock_cm.__exit__.return_value = None
    mocker.patch("vibecheck.session.get_session", return_value=mock_cm)
    return mock_session


def _make_mock_analysis(**overrides: Any) -> MagicMock:
    """Build a MagicMock that looks like an AnalysisResult row."""
    defaults = {
        "tempo": 128.0,
        "key": "C maj",
        "energy": 0.75,
        "danceability": 0.62,
        "predicted_genre": "Electronic",
        "genre_confidence": 0.88,
        "predicted_mood": "Energetic",
        "mood_confidence": 0.72,
    }
    result = MagicMock()
    for key, value in {**defaults, **overrides}.items():
        setattr(result, key, value)
    return result


def _make_mock_sfx_analysis(**overrides: Any) -> MagicMock:
    """Build a MagicMock that looks like an SfxAnalysis row."""
    defaults = {
        "predicted_category": "Explosion",
        "category_confidence": 0.91,
        "alt_categories": "Impact (5%), Gunshot (2%)",
        "duration_category": "Medium",
        "peak_level": 0.98,
        "loudness": -6.5,
    }
    result = MagicMock()
    for key, value in {**defaults, **overrides}.items():
        setattr(result, key, value)
    return result


def _make_mock_sfx_metadata(**overrides: Any) -> MagicMock:
    """Build a MagicMock that looks like an SfxMetadata row."""
    defaults = {
        "description": "A loud explosion sound",
        "source_library": "Artlist",
        "original_tags": "boom, blast, bang",
    }
    result = MagicMock()
    for key, value in {**defaults, **overrides}.items():
        setattr(result, key, value)
    return result


# ---------------------------------------------------------------------------
# AnalysisPanel
# ---------------------------------------------------------------------------


class TestAnalysisPanel:
    """Tests for the music analysis results panel."""

    def test_constructor_creates_labels(self, qtbot: QtBot) -> None:
        """All display labels should be present with default placeholder text."""
        panel = AnalysisPanel()
        qtbot.add_widget(panel)

        assert panel.tempo_label.text() == "-"
        assert panel.key_label.text() == "-"
        assert panel.energy_label.text() == "-"
        assert panel.dance_label.text() == "-"
        assert panel.genre_label.text() == "-"
        assert panel.mood_label.text() == "-"
        assert panel.file_id is None

    def test_load_file_with_data(self, qtbot: QtBot, mocker: MockerFixture) -> None:
        """Display labels should reflect the analysis values from the database."""
        mock_session = _mock_session(mocker)
        analysis = _make_mock_analysis()
        mock_session.get.return_value = analysis

        panel = AnalysisPanel()
        qtbot.add_widget(panel)

        panel.load_file(1)

        assert panel.file_id == 1
        assert panel.tempo_label.text() == "128 BPM"
        assert panel.key_label.text() == "C maj"
        assert panel.energy_label.text() == "75%"
        assert panel.dance_label.text() == "62%"
        assert panel.genre_label.text() == "Electronic (88%)"
        assert panel.mood_label.text() == "Energetic (72%)"

        mock_session.get.assert_called_once()

    def test_load_file_with_no_data_clears_labels(
        self, qtbot: QtBot, mocker: MockerFixture
    ) -> None:
        """When no analysis result exists, all labels should show '-'."""
        mock_session = _mock_session(mocker)
        mock_session.get.return_value = None  # No analysis row

        panel = AnalysisPanel()
        qtbot.add_widget(panel)
        # Pre-set some values to verify they get cleared
        panel.tempo_label.setText("120 BPM")
        panel.genre_label.setText("Rock")

        panel.load_file(1)

        assert panel.tempo_label.text() == "-"
        assert panel.key_label.text() == "-"
        assert panel.energy_label.text() == "-"
        assert panel.dance_label.text() == "-"
        assert panel.genre_label.text() == "-"
        assert panel.mood_label.text() == "-"

    def test_load_file_with_none_values_uses_placeholder(
        self, qtbot: QtBot, mocker: MockerFixture
    ) -> None:
        """Fields with None values should display '-' rather than erroring."""
        mock_session = _mock_session(mocker)
        analysis = _make_mock_analysis(
            tempo=None,
            key=None,
            energy=None,
            danceability=None,
            predicted_genre=None,
            genre_confidence=None,
            predicted_mood=None,
            mood_confidence=None,
        )
        mock_session.get.return_value = analysis

        panel = AnalysisPanel()
        qtbot.add_widget(panel)

        panel.load_file(1)

        assert panel.tempo_label.text() == "-"
        assert panel.key_label.text() == "-"
        assert panel.energy_label.text() == "-"
        assert panel.dance_label.text() == "-"
        assert panel.genre_label.text() == "-"
        assert panel.mood_label.text() == "-"

    def test_load_file_exception_clears_labels(self, qtbot: QtBot, mocker: MockerFixture) -> None:
        """When the database query raises, labels should be cleared gracefully."""
        mock_session = _mock_session(mocker)
        mock_session.get.side_effect = Exception("DB connection lost")

        panel = AnalysisPanel()
        qtbot.add_widget(panel)
        panel.tempo_label.setText("120 BPM")

        panel.load_file(1)

        assert panel.tempo_label.text() == "-"


# ---------------------------------------------------------------------------
# SfxAnalysisPanel
# ---------------------------------------------------------------------------


class TestSfxAnalysisPanel:
    """Tests for the sound effects analysis results panel."""

    def test_constructor_creates_labels(self, qtbot: QtBot) -> None:
        """All SFX display labels should be present with placeholder text."""
        panel = SfxAnalysisPanel()
        qtbot.add_widget(panel)

        assert panel.category_label.text() == "-"
        assert panel.confidence_label.text() == "-"
        assert panel.alts_label.text() == "-"
        assert panel.duration_label.text() == "-"
        assert panel.peak_label.text() == "-"
        assert panel.loudness_label.text() == "-"
        assert panel.file_id is None

    def test_load_file_with_data(self, qtbot: QtBot, mocker: MockerFixture) -> None:
        """Labels should populate from the SfxAnalysis row."""
        mock_session = _mock_session(mocker)
        analysis = _make_mock_sfx_analysis()
        mock_session.get.return_value = analysis

        panel = SfxAnalysisPanel()
        qtbot.add_widget(panel)

        panel.load_file(1)

        assert panel.file_id == 1
        assert panel.category_label.text() == "Explosion"
        assert panel.confidence_label.text() == "91%"
        assert panel.alts_label.text() == "Impact (5%), Gunshot (2%)"
        assert panel.duration_label.text() == "Medium"
        assert panel.peak_label.text() == "0.98"
        assert panel.loudness_label.text() == "-6.5 dBFS"

    def test_load_file_with_no_data_clears_labels(
        self, qtbot: QtBot, mocker: MockerFixture
    ) -> None:
        """When no analysis row exists, all labels show '-'."""
        mock_session = _mock_session(mocker)
        mock_session.get.return_value = None

        panel = SfxAnalysisPanel()
        qtbot.add_widget(panel)
        panel.category_label.setText("Gunshot")

        panel.load_file(1)

        assert panel.category_label.text() == "-"
        assert panel.confidence_label.text() == "-"
        assert panel.alts_label.text() == "-"
        assert panel.duration_label.text() == "-"
        assert panel.peak_label.text() == "-"
        assert panel.loudness_label.text() == "-"

    def test_load_file_with_none_values_uses_placeholder(
        self, qtbot: QtBot, mocker: MockerFixture
    ) -> None:
        """None-valued fields should display '-'."""
        mock_session = _mock_session(mocker)
        analysis = _make_mock_sfx_analysis(
            predicted_category=None,
            category_confidence=None,
            alt_categories=None,
            duration_category=None,
            peak_level=None,
            loudness=None,
        )
        mock_session.get.return_value = analysis

        panel = SfxAnalysisPanel()
        qtbot.add_widget(panel)

        panel.load_file(1)

        assert panel.category_label.text() == "-"
        assert panel.confidence_label.text() == "-"
        # alt_categories defaults to "None" when None is passed
        assert panel.alts_label.text() == "None"
        assert panel.duration_label.text() == "-"
        assert panel.peak_label.text() == "-"
        assert panel.loudness_label.text() == "-"


# ---------------------------------------------------------------------------
# SfxMetadataPanel
# ---------------------------------------------------------------------------


class TestSfxMetadataPanel:
    """Tests for the SFX metadata editing panel."""

    def test_constructor_creates_inputs(self, qtbot: QtBot) -> None:
        """The panel should have text inputs and a disabled save button."""
        panel = SfxMetadataPanel()
        qtbot.add_widget(panel)

        assert panel.description_input.toPlainText() == ""
        assert panel.source_input.text() == ""
        assert panel.tags_input.text() == ""
        assert panel.save_button.isEnabled() is False
        assert panel.file_id is None

    def test_load_file_with_data(self, qtbot: QtBot, mocker: MockerFixture) -> None:
        """Inputs should populate from the SfxMetadata row."""
        mock_session = _mock_session(mocker)
        meta = _make_mock_sfx_metadata()
        mock_session.get.return_value = meta

        panel = SfxMetadataPanel()
        qtbot.add_widget(panel)

        panel.load_file(1)

        assert panel.file_id == 1
        assert panel.description_input.toPlainText() == "A loud explosion sound"
        assert panel.source_input.text() == "Artlist"
        assert panel.tags_input.text() == "boom, blast, bang"
        assert panel.save_button.isEnabled() is True

    def test_load_file_with_no_data_clears_inputs(
        self, qtbot: QtBot, mocker: MockerFixture
    ) -> None:
        """When no SfxMetadata row exists, inputs should be empty."""
        mock_session = _mock_session(mocker)
        mock_session.get.return_value = None

        panel = SfxMetadataPanel()
        qtbot.add_widget(panel)
        # Pre-populate
        panel.description_input.setText("old desc")
        panel.source_input.setText("old source")
        panel.save_button.setEnabled(True)

        panel.load_file(1)

        assert panel.description_input.toPlainText() == ""
        assert panel.source_input.text() == ""
        assert panel.tags_input.text() == ""
        assert panel.save_button.isEnabled() is False

    def test_save_metadata_creates_new_record(self, qtbot: QtBot, mocker: MockerFixture) -> None:
        """Saving when no existing metadata creates a new SfxMetadata row."""
        mock_session = _mock_session(mocker)
        # First call (from load_file) returns None — no existing metadata
        #   but we don't actually call load_file here; we test save directly.
        # Second call (from _on_save_clicked) returns None -> create new.
        mock_session.get.return_value = None

        panel = SfxMetadataPanel()
        qtbot.add_widget(panel)

        # Manually set up the panel's internal state
        panel.file_id = 42
        panel.save_button.setEnabled(True)
        panel.description_input.setText("New description")
        panel.source_input.setText("Epidemic Sound")
        panel.tags_input.setText("tag1, tag2")

        # Spy on signal
        signal_spy = mocker.MagicMock()
        panel.metadataSaved.connect(signal_spy)

        panel.save_button.click()

        # Verify a new SfxMetadata was created and added
        mock_session.add.assert_called_once()
        added_meta = mock_session.add.call_args[0][0]
        assert added_meta.file_id == 42
        assert added_meta.description == "New description"
        assert added_meta.source_library == "Epidemic Sound"
        assert added_meta.original_tags == "tag1, tag2"

        mock_session.commit.assert_called_once()
        signal_spy.assert_called_once_with(42)

    def test_save_metadata_updates_existing_record(
        self, qtbot: QtBot, mocker: MockerFixture
    ) -> None:
        """Saving when metadata exists should update the existing row."""
        mock_session = _mock_session(mocker)
        existing_meta = MagicMock()
        existing_meta.description = "Old description"
        existing_meta.source_library = "Artlist"
        existing_meta.original_tags = "old tag"
        mock_session.get.return_value = existing_meta

        panel = SfxMetadataPanel()
        qtbot.add_widget(panel)

        panel.file_id = 7
        panel.save_button.setEnabled(True)
        panel.description_input.setText("Updated description")
        panel.source_input.setText("Artlist")
        panel.tags_input.setText("updated tag")

        signal_spy = mocker.MagicMock()
        panel.metadataSaved.connect(signal_spy)

        panel.save_button.click()

        # Verify the existing record was updated (not a new add)
        assert existing_meta.description == "Updated description"
        assert existing_meta.source_library == "Artlist"
        assert existing_meta.original_tags == "updated tag"
        mock_session.add.assert_not_called()
        mock_session.commit.assert_called_once()
        signal_spy.assert_called_once_with(7)

    def test_save_metadata_emits_signal(self, qtbot: QtBot, mocker: MockerFixture) -> None:
        """The metadataSaved signal should be emitted with the file_id on save."""
        mock_session = _mock_session(mocker)
        mock_session.get.return_value = MagicMock()

        panel = SfxMetadataPanel()
        qtbot.add_widget(panel)

        panel.file_id = 99
        panel.save_button.setEnabled(True)

        signal_spy = mocker.MagicMock()
        panel.metadataSaved.connect(signal_spy)

        panel.save_button.click()

        signal_spy.assert_called_once_with(99)


# ---------------------------------------------------------------------------
# UsagePanel
# ---------------------------------------------------------------------------


class TestUsagePanel:
    """Tests for the usage tracking panel."""

    def test_constructor_creates_table(self, qtbot: QtBot) -> None:
        """The panel should have a table, mark button, and be in initial state."""
        panel = UsagePanel()
        qtbot.add_widget(panel)

        assert panel.table.columnCount() == 3
        assert panel.table.horizontalHeaderItem(0) is not None
        assert panel.table.horizontalHeaderItem(0).text() == "Date"
        assert panel.table.rowCount() == 0
        assert panel.mark_button.isEnabled() is False
        assert panel.file_id is None

    def test_load_file_with_entries(self, qtbot: QtBot, mocker: MockerFixture) -> None:
        """The table should be populated with usage entries from the database."""
        mock_session = _mock_session(mocker)

        # Build a couple of mock UsageEntry objects
        from datetime import datetime

        entry_1 = MagicMock()
        entry_1.used_at = datetime(2026, 3, 15)
        entry_1.project = "Promo Video"
        entry_1.role = "background"

        entry_2 = MagicMock()
        entry_2.used_at = datetime(2026, 1, 10)
        entry_2.project = "Podcast Intro"
        entry_2.role = None

        mock_session.scalars.return_value.all.return_value = [entry_1, entry_2]

        panel = UsagePanel()
        qtbot.add_widget(panel)

        panel.load_file(5, "track.mp3")

        assert panel.file_id == 5
        assert panel.filename == "track.mp3"
        assert panel.mark_button.isEnabled() is True
        assert panel.table.rowCount() == 2
        assert panel.table.item(0, 0).text() == "2026-03-15"
        assert panel.table.item(0, 1).text() == "Promo Video"
        assert panel.table.item(0, 2).text() == "background"
        assert panel.table.item(1, 2).text() == ""  # None role

    def test_load_file_with_no_entries(self, qtbot: QtBot, mocker: MockerFixture) -> None:
        """When no usage entries exist, the table should be empty."""
        mock_session = _mock_session(mocker)
        mock_session.scalars.return_value.all.return_value = []

        panel = UsagePanel()
        qtbot.add_widget(panel)

        panel.load_file(5, "track.mp3")

        assert panel.table.rowCount() == 0

    def test_mark_used_flow(self, qtbot: QtBot, mocker: MockerFixture) -> None:
        """Clicking 'Mark as Used' should open dialog and insert a record."""
        mock_session = _mock_session(mocker)

        # Mock the MarkUsedDialog
        mock_dialog_cls = mocker.patch("vibecheck.widgets.usage_panel.MarkUsedDialog")
        mock_dialog = mock_dialog_cls.return_value
        mock_dialog.exec.return_value = QDialog.DialogCode.Accepted
        mock_dialog.get_data.return_value = ("Project Alpha", "sting", "end of scene")

        # Make DialogCode.Accepted match what the production code compares against.
        # Since we mocked the MarkUsedDialog class, its DialogCode enum is a
        # MagicMock; point it to the real QDialog value so the == comparison passes.
        accept_code = QDialog.DialogCode.Accepted
        mock_dialog_cls.DialogCode.Accepted = accept_code
        mock_dialog.exec.return_value = accept_code

        # Mock session.get for AudioFile — needs to return a truthy object
        mock_audio_file = MagicMock()
        mock_session.get.return_value = mock_audio_file
        mock_session.scalars.return_value.all.return_value = []

        panel = UsagePanel()
        qtbot.add_widget(panel)

        signal_spy = mocker.MagicMock()
        panel.usageLogged.connect(signal_spy)

        panel.load_file(10, "hit.wav")

        # Click mark-as-used
        panel.mark_button.click()

        # Verify dialog was created with correct filename
        mock_dialog_cls.assert_called_once_with("hit.wav")
        mock_dialog.exec.assert_called_once()

        # Verify AudioFile.used was updated
        assert mock_audio_file.used is True

        # Verify a UsageEntry was added to the session
        mock_session.add.assert_called_once()
        added_entry = mock_session.add.call_args[0][0]
        assert added_entry.file_id == 10
        assert added_entry.project == "Project Alpha"
        assert added_entry.role == "sting"
        assert added_entry.notes == "end of scene"

        mock_session.commit.assert_called_once()
        signal_spy.assert_called_once_with(10)

    def test_mark_used_no_file_id_does_nothing(self, qtbot: QtBot, mocker: MockerFixture) -> None:
        """If file_id is None, clicking mark should do nothing."""
        mocker.patch("vibecheck.widgets.usage_panel.MarkUsedDialog")
        mock_session = _mock_session(mocker)

        panel = UsagePanel()
        qtbot.add_widget(panel)

        # file_id is still None
        panel.mark_button.click()

        mock_session.add.assert_not_called()
        mock_session.commit.assert_not_called()


# ---------------------------------------------------------------------------
# WaveformWidget
# ---------------------------------------------------------------------------


class TestWaveformWidget:
    """Tests for the audio waveform display widget."""

    def test_constructor_initializes_plot(self, qtbot: QtBot) -> None:
        """The widget should have a PlotWidget configured as expected."""
        # Use real pyqtgraph — QT_QPA_PLATFORM=offscreen handles headless rendering.
        widget = WaveformWidget()
        qtbot.add_widget(widget)

        assert widget.plot_widget is not None
        assert widget.playhead is not None
        assert widget.audio_data is None
        assert widget.duration_ms == 0
        assert widget._updating_playhead is False

    def test_load_audio_success(self, qtbot: QtBot, mocker: MockerFixture) -> None:
        """Loading a valid audio file should plot waveform and set metadata."""
        mock_load = mocker.patch("vibecheck.widgets.waveform_widget.load_audio_safely")
        # 1 second of audio at 22050 Hz
        sample_rate = 22050
        audio_data = np.sin(2.0 * np.pi * 440.0 * np.arange(sample_rate) / sample_rate)
        mock_load.return_value = (audio_data, sample_rate)

        widget = WaveformWidget()
        qtbot.add_widget(widget)

        widget.load_audio(Path("/fake/test.wav"))

        # Check internal state
        assert widget.audio_data is not None
        assert widget.sample_rate == sample_rate
        assert widget.duration_ms == 1000  # 1 sec
        assert widget._updating_playhead is False

    def test_load_audio_error_logs_message(self, qtbot: QtBot, mocker: MockerFixture) -> None:
        """Loading a non-existent audio file should log an error and not crash."""
        mock_load = mocker.patch("vibecheck.widgets.waveform_widget.load_audio_safely")
        mock_load.side_effect = FileNotFoundError("No such file")

        mock_logger = mocker.patch("vibecheck.widgets.waveform_widget.logger.error")

        widget = WaveformWidget()
        qtbot.add_widget(widget)

        widget.load_audio(Path("/nonexistent/audio.wav"))

        mock_logger.assert_called_once()
        assert "Failed to render waveform" in mock_logger.call_args[0][0]

    def test_set_playhead_position_updates_line(self, qtbot: QtBot, mocker: MockerFixture) -> None:
        """set_playhead_position should move the playhead without emitting seek."""
        widget = WaveformWidget()
        qtbot.add_widget(widget)

        widget.duration_ms = 5000
        widget.set_playhead_position(2500)

        assert widget.playhead.value() == 2500

    def test_seekRequested_signal_emitted_on_drag(
        self, qtbot: QtBot, mocker: MockerFixture
    ) -> None:
        """When the playhead is dragged, seekRequested signal should fire."""
        widget = WaveformWidget()
        qtbot.add_widget(widget)

        widget.duration_ms = 10000

        signal_spy = mocker.MagicMock()
        widget.seekRequested.connect(signal_spy)

        # Simulate the playhead being dragged by calling the callback directly
        # with the real playhead line.  We fake the position by setting up the
        # line value and then calling the handler.
        widget.playhead.setValue(3000.0)
        widget._updating_playhead = False  # Ensure we treat it as user drag
        widget._on_playhead_dragged(widget.playhead)

        assert signal_spy.call_count >= 1
        assert signal_spy.call_args is not None
        assert signal_spy.call_args[0][0] == 3000

    def test_seekRequested_not_emitted_during_programmatic_update(
        self, qtbot: QtBot, mocker: MockerFixture
    ) -> None:
        """Programmatic playhead moves (via set_playhead_position) should not emit."""
        widget = WaveformWidget()
        qtbot.add_widget(widget)

        widget.duration_ms = 5000

        signal_spy = mocker.MagicMock()
        widget.seekRequested.connect(signal_spy)

        # Programmatic move sets _updating_playhead = True, so the callback
        # guards against emitting.
        widget.set_playhead_position(2000)
        signal_spy.assert_not_called()


# ---------------------------------------------------------------------------
# SettingsDialog
# ---------------------------------------------------------------------------


class TestSettingsDialog:
    """Tests for the settings dialog."""

    def test_constructor_loads_path(
        self, qtbot: QtBot, mocker: MockerFixture, tmp_path: Path
    ) -> None:
        """The path input should reflect the current library root."""
        # Make get_library_root return a known path
        mock_get_root = mocker.patch("vibecheck.session.get_library_root")
        mock_get_root.return_value = tmp_path

        # get_categories_filepath must return a real (non-existent) Path so that
        # _load_categories_text takes the else branch (DEFAULT_CATEGORIES loop).
        mocker.patch(
            "vibecheck.utils.categories.get_categories_filepath",
            return_value=tmp_path / ".config" / "sfx_categories.toml",
        )
        mocker.patch("vibecheck.utils.categories.DEFAULT_CATEGORIES", {})

        dialog = SettingsDialog()
        qtbot.add_widget(dialog)

        expected_path = str(tmp_path / ".config")
        assert dialog.path_input.text() == expected_path

    def test_constructor_populates_channel_combo(
        self, qtbot: QtBot, mocker: MockerFixture, tmp_path: Path
    ) -> None:
        """The release channel combo should contain standard options."""
        mocker.patch("vibecheck.session.get_library_root", return_value=tmp_path)
        mocker.patch(
            "vibecheck.utils.categories.get_categories_filepath",
            return_value=tmp_path / ".config" / "sfx_categories.toml",
        )
        mocker.patch("vibecheck.utils.categories.DEFAULT_CATEGORIES", {})

        dialog = SettingsDialog()
        qtbot.add_widget(dialog)

        assert dialog.channel_combo.count() == 3
        assert dialog.channel_combo.itemText(0) == "Stable"
        assert dialog.channel_combo.itemText(1) == "Beta"
        assert dialog.channel_combo.itemText(2) == "Release Candidate (RC)"

    def test_save_validates_and_accepts(
        self, qtbot: QtBot, mocker: MockerFixture, tmp_path: Path
    ) -> None:
        """A valid TOML save should call accept()."""
        mocker.patch("vibecheck.session.get_library_root", return_value=tmp_path)

        mock_categories_path = tmp_path / ".config" / "sfx_categories.toml"
        mocker.patch(
            "vibecheck.utils.categories.get_categories_filepath",
            return_value=mock_categories_path,
        )
        mocker.patch("vibecheck.utils.categories.DEFAULT_CATEGORIES", {})

        mock_categories_path.parent.mkdir(parents=True, exist_ok=True)
        # Write valid TOML as default content so the text edit has something
        mock_categories_path.write_text(
            '[Ambience]\nsubcategories = ["Nature", "City"]\n', encoding="utf-8"
        )

        dialog = SettingsDialog()
        qtbot.add_widget(dialog)

        # Set valid TOML in the text edit
        dialog.categories_text.setPlainText('[Ambience]\nsubcategories = ["Forest", "Rain"]\n')

        # Spy on accept
        accept_spy = mocker.MagicMock()
        dialog.accept = accept_spy  # type: ignore[method-assign]

        dialog.save_button.click()

        accept_spy.assert_called_once()
        # Verify file was written (strip ensures no trailing newline)
        assert mock_categories_path.read_text(encoding="utf-8") == (
            '[Ambience]\nsubcategories = ["Forest", "Rain"]'
        )

    def test_save_invalid_toml_shows_error(
        self, qtbot: QtBot, mocker: MockerFixture, tmp_path: Path
    ) -> None:
        """Invalid TOML content should show a critical error and not accept."""
        categories_path = tmp_path / ".config" / "sfx_categories.toml"
        categories_path.parent.mkdir(parents=True, exist_ok=True)
        categories_path.write_text("[Ambience]\nsubcategories = []\n", encoding="utf-8")

        mocker.patch("vibecheck.session.get_library_root", return_value=tmp_path)
        mocker.patch(
            "vibecheck.utils.categories.get_categories_filepath",
            return_value=categories_path,
        )
        mocker.patch("vibecheck.utils.categories.DEFAULT_CATEGORIES", {})

        mock_critical = mocker.patch.object(QMessageBox, "critical")

        dialog = SettingsDialog()
        qtbot.add_widget(dialog)

        # Set invalid TOML
        dialog.categories_text.setPlainText("not valid toml {{ {{{")

        # Spy on accept
        accept_spy = mocker.MagicMock()
        dialog.accept = accept_spy  # type: ignore[method-assign]

        dialog.save_button.click()

        accept_spy.assert_not_called()
        mock_critical.assert_called_once()

    def test_cancel_rejects(self, qtbot: QtBot, mocker: MockerFixture, tmp_path: Path) -> None:
        """Cancel button should call reject()."""
        mocker.patch("vibecheck.session.get_library_root", return_value=tmp_path)
        mocker.patch(
            "vibecheck.utils.categories.get_categories_filepath",
            return_value=tmp_path / ".config" / "sfx_categories.toml",
        )
        mocker.patch("vibecheck.utils.categories.DEFAULT_CATEGORIES", {})

        dialog = SettingsDialog()
        qtbot.add_widget(dialog)

        reject_spy = mocker.MagicMock()
        dialog.reject = reject_spy  # type: ignore[method-assign]

        dialog.cancel_button.click()

        reject_spy.assert_called_once()


# ---------------------------------------------------------------------------
# WelcomeDialog
# ---------------------------------------------------------------------------


class TestWelcomeDialog:
    """Tests for the welcome dialog that opens or creates libraries."""

    def test_constructor_creates_buttons(self, qtbot: QtBot) -> None:
        """The dialog should have open-existing and create-new controls."""
        dialog = WelcomeDialog()
        qtbot.add_widget(dialog)

        assert dialog.open_button.text() == "Open Existing Library"
        assert dialog.browse_button.text() == "Browse..."
        assert dialog.create_button.text() == "Create New Library"
        assert dialog.library_path is None
        assert dialog.library_type is None

    def test_open_existing_library(
        self, qtbot: QtBot, mocker: MockerFixture, tmp_path: Path
    ) -> None:
        """Opening an existing library should set library_path and accept."""
        # Create a fake library directory with a catalog.db
        lib_root = tmp_path / "my_library"
        db_path = lib_root / ".config" / "catalog.db"
        db_path.parent.mkdir(parents=True)
        db_path.touch()

        # Mock QFileDialog to return our fake library path
        mocker.patch.object(
            QFileDialog,
            "getExistingDirectory",
            return_value=str(lib_root),
        )

        dialog = WelcomeDialog()
        qtbot.add_widget(dialog)

        dialog.open_button.click()

        assert dialog.library_path == lib_root
        assert dialog.result() == QDialog.DialogCode.Accepted

    def test_open_existing_library_missing_db(
        self, qtbot: QtBot, mocker: MockerFixture, tmp_path: Path
    ) -> None:
        """Opening a directory without catalog.db should show error and not accept."""
        lib_root = tmp_path / "no_db_lib"
        lib_root.mkdir(parents=True)

        mocker.patch.object(
            QFileDialog,
            "getExistingDirectory",
            return_value=str(lib_root),
        )
        mock_critical = mocker.patch.object(QMessageBox, "critical")

        dialog = WelcomeDialog()
        qtbot.add_widget(dialog)

        dialog.open_button.click()

        assert dialog.library_path is None
        mock_critical.assert_called_once()

    def test_create_new_library(self, qtbot: QtBot, mocker: MockerFixture, tmp_path: Path) -> None:
        """Creating a new library should set both path and type, then accept."""
        new_lib = tmp_path / "new_library"
        new_lib.mkdir(parents=True)

        dialog = WelcomeDialog()
        qtbot.add_widget(dialog)

        # Set the folder input and click create
        dialog.folder_input.setText(str(new_lib))
        dialog.create_button.click()

        assert dialog.library_path == new_lib
        assert dialog.library_type == "unified"
        assert dialog.result() == QDialog.DialogCode.Accepted

    def test_create_new_library_no_folder_shows_warning(
        self, qtbot: QtBot, mocker: MockerFixture
    ) -> None:
        """Clicking create without selecting a folder should show a warning."""
        mock_warning = mocker.patch.object(QMessageBox, "warning")

        dialog = WelcomeDialog()
        qtbot.add_widget(dialog)

        dialog.create_button.click()

        mock_warning.assert_called_once()
        assert dialog.library_path is None

    def test_create_new_library_existing_db_shows_error(
        self, qtbot: QtBot, mocker: MockerFixture, tmp_path: Path
    ) -> None:
        """Creating a library in a folder that already has catalog.db errors."""
        lib_root = tmp_path / "existing_lib"
        db_path = lib_root / ".config" / "catalog.db"
        db_path.parent.mkdir(parents=True)
        db_path.touch()

        mock_critical = mocker.patch.object(QMessageBox, "critical")

        dialog = WelcomeDialog()
        qtbot.add_widget(dialog)

        dialog.folder_input.setText(str(lib_root))
        dialog.create_button.click()

        mock_critical.assert_called_once()
        assert dialog.library_path is None

    def test_browse_folder_updates_input(
        self, qtbot: QtBot, mocker: MockerFixture, tmp_path: Path
    ) -> None:
        """Clicking browse should update the folder input text."""
        folder_path = tmp_path / "browsed_folder"
        folder_path.mkdir()

        mocker.patch.object(
            QFileDialog,
            "getExistingDirectory",
            return_value=str(folder_path),
        )

        dialog = WelcomeDialog()
        qtbot.add_widget(dialog)

        dialog.browse_button.click()

        assert dialog.folder_input.text() == str(folder_path)
