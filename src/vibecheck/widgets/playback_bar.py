"""Playback control bar widget using QtMultimedia."""

from pathlib import Path

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QSlider, QWidget


class PlaybackBar(QWidget):
    """Media player toolbar with play/pause, position seek, and volume control."""

    # Signals
    positionChanged = Signal(int)  # ms
    durationChanged = Signal(int)  # ms
    playingStateChanged = Signal(bool)

    def __init__(self) -> None:
        """Initialize the PlaybackBar widget."""
        super().__init__()
        self.player = QMediaPlayer()
        self.audio_output = QAudioOutput()
        self.player.setAudioOutput(self.audio_output)

        self._setup_ui()
        self._connect_signals()

    def _setup_ui(self) -> None:
        """Create button, time labels, seek slider, and volume slider."""
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 5, 10, 5)

        # Play/Pause Button
        self.play_button = QPushButton("▶")
        self.play_button.setFixedWidth(40)
        layout.addWidget(self.play_button)

        # Time labels and seek slider
        self.time_label = QLabel("00:00 / 00:00")
        layout.addWidget(self.time_label)

        self.seek_slider = QSlider(Qt.Orientation.Horizontal)
        self.seek_slider.setRange(0, 0)
        layout.addWidget(self.seek_slider)

        # Volume control
        self.volume_label = QLabel("🔊")
        layout.addWidget(self.volume_label)

        self.volume_slider = QSlider(Qt.Orientation.Horizontal)
        self.volume_slider.setRange(0, 100)
        self.volume_slider.setValue(70)
        self.volume_slider.setFixedWidth(100)
        self.audio_output.setVolume(0.7)  # Float 0.0 to 1.0
        layout.addWidget(self.volume_slider)

    def _connect_signals(self) -> None:
        """Wire UI elements and media player changes to slots."""
        self.play_button.clicked.connect(self.toggle_play)

        # Player signals
        self.player.positionChanged.connect(self._on_position_changed)
        self.player.durationChanged.connect(self._on_duration_changed)

        # Seek slider signal
        self.seek_slider.sliderMoved.connect(self.set_position)

        # Volume slider signal
        self.volume_slider.valueChanged.connect(self._on_volume_changed)

    def load_audio(self, file_path: Path) -> None:
        """Load an audio file into the player.

        Args:
            file_path: Absolute path to the file.
        """
        self.player.setSource(QUrl.fromLocalFile(str(file_path.resolve())))
        self.play_button.setText("▶")

    def toggle_play(self) -> None:
        """Toggle play/pause state of the media player."""
        if self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.player.pause()
            self.play_button.setText("▶")
            self.playingStateChanged.emit(False)
        else:
            self.player.play()
            self.play_button.setText("⏸")
            self.playingStateChanged.emit(True)

    def stop(self) -> None:
        """Stop playback and reset the play button state."""
        self.player.stop()
        self.play_button.setText("▶")
        self.playingStateChanged.emit(False)

    def set_position(self, position: int) -> None:
        """Seek to a specific position in milliseconds.

        Args:
            position: Position to seek to.
        """
        self.player.setPosition(position)

    def _on_position_changed(self, position: int) -> None:
        """Update slider and time elapsed labels when play position advances."""
        if not self.seek_slider.isSliderDown():
            self.seek_slider.setValue(position)
        self._update_time_label(position, self.player.duration())
        self.positionChanged.emit(position)

    def _on_duration_changed(self, duration: int) -> None:
        """Update seek slider range when track duration is read."""
        self.seek_slider.setRange(0, duration)
        self._update_time_label(self.player.position(), duration)
        self.durationChanged.emit(duration)

    def _on_volume_changed(self, value: int) -> None:
        """Update sound volume and indicators."""
        volume_float = value / 100.0
        self.audio_output.setVolume(volume_float)
        if value == 0:
            self.volume_label.setText("🔇")
        elif value < 40:
            self.volume_label.setText("🔈")
        else:
            self.volume_label.setText("🔊")

    def _update_time_label(self, position: int, duration: int) -> None:
        """Format position/duration milliseconds into standard time labels."""
        position_seconds = position // 1000
        duration_seconds = duration // 1000
        position_string = f"{position_seconds // 60:02d}:{position_seconds % 60:02d}"
        duration_string = f"{duration_seconds // 60:02d}:{duration_seconds % 60:02d}"
        self.time_label.setText(f"{position_string} / {duration_string}")
