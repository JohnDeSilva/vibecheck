"""Waveform visualization widget using pyqtgraph."""

from pathlib import Path

import numpy as np
import pyqtgraph as pg
from loguru import logger
from PySide6.QtCore import Signal
from PySide6.QtWidgets import QVBoxLayout, QWidget

from vibecheck.analyzers.features import load_audio_safely


class WaveformWidget(QWidget):
    """Interactive audio waveform display with a movable playhead line."""

    # Signal emitted when user drags the playhead line to seek
    seekRequested = Signal(int)  # ms

    def __init__(self) -> None:
        """Initialize the WaveformWidget UI."""
        super().__init__()
        self._setup_ui()

        self.audio_data: np.ndarray | None = None
        self.sample_rate = 22050
        self.duration_ms = 0
        self._updating_playhead = False

    def _setup_ui(self) -> None:
        """Construct the plot widget and add the playhead line."""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        # Plot config
        self.plot_widget = pg.PlotWidget()
        self.plot_widget.setBackground("w")
        self.plot_widget.showAxis("left", False)
        self.plot_widget.showAxis("bottom", False)
        self.plot_widget.setMenuEnabled(False)
        self.plot_widget.setMouseEnabled(x=False, y=False)
        layout.addWidget(self.plot_widget)

        # Create movable playhead
        self.playhead = pg.InfiniteLine(pos=0, angle=90, movable=True, pen=pg.mkPen("r", width=2))
        self.playhead.sigPositionChanged.connect(self._on_playhead_dragged)
        self.plot_widget.addItem(self.playhead)

    def load_audio(self, file_path: Path) -> None:
        """Load and plot the audio file waveform.

        Args:
            file_path: Absolute path to the audio file.
        """
        self.plot_widget.clear()
        self.plot_widget.addItem(self.playhead)

        try:
            y, sr = load_audio_safely(file_path)
            self.audio_data = y
            self.sample_rate = sr
            self.duration_ms = int((len(y) / sr) * 1000)

            # Downsample signal to keep plotting high-performance
            max_points = 2000
            if len(y) > max_points:
                step = len(y) // max_points
                y_downsampled = y[::step]
            else:
                y_downsampled = y

            # Draw waveform centered at y=0
            x = np.linspace(0, self.duration_ms, len(y_downsampled))
            self.plot_widget.plot(x, y_downsampled, pen=pg.mkPen("b", width=1))
            self.plot_widget.setXRange(0, self.duration_ms, padding=0)
            self.plot_widget.setYRange(-1.1, 1.1, padding=0)
            self.set_playhead_position(0)

        except Exception as exception:
            logger.error("Failed to render waveform for {}: {}", file_path, exception)

    def set_playhead_position(self, position_ms: int) -> None:
        """Update the vertical playhead line position without triggering seek signals.

        Args:
            position_ms: Playhead position in milliseconds.
        """
        self._updating_playhead = True
        self.playhead.setValue(position_ms)
        self._updating_playhead = False

    def _on_playhead_dragged(self, line: pg.InfiniteLine) -> None:
        """Emit seek signal when the user drags the playhead line."""
        if self._updating_playhead or self.duration_ms == 0:
            return
        pos = float(line.value())
        # Clamp position to valid range
        pos = max(0.0, min(pos, float(self.duration_ms)))
        self.seekRequested.emit(int(pos))
