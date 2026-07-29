"""Music analysis results display panel."""

from loguru import logger
from PySide6.QtWidgets import QFormLayout, QLabel, QVBoxLayout, QWidget

import vibecheck.session as db_session
from vibecheck.models.analysis_result import AnalysisResult


class AnalysisPanel(QWidget):
    """Sidebar panel showing tempo, key, energy, and predictions for music files."""

    def __init__(self) -> None:
        """Initialize the AnalysisPanel UI."""
        super().__init__()
        self.file_id: int | None = None
        self._setup_ui()

    def _setup_ui(self) -> None:
        """Construct display labels for music characteristics."""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)

        layout.addWidget(QLabel("<h3>AI Analysis Results</h3>"))

        self.form_layout = QFormLayout()

        self.tempo_label = QLabel("-")
        self.form_layout.addRow("Estimated Tempo:", self.tempo_label)

        self.key_label = QLabel("-")
        self.form_layout.addRow("Musical Key:", self.key_label)

        self.energy_label = QLabel("-")
        self.form_layout.addRow("Energy Level:", self.energy_label)

        self.dance_label = QLabel("-")
        self.form_layout.addRow("Danceability:", self.dance_label)

        self.genre_label = QLabel("-")
        self.form_layout.addRow("Predicted Genre:", self.genre_label)

        self.mood_label = QLabel("-")
        self.form_layout.addRow("Predicted Mood:", self.mood_label)

        layout.addLayout(self.form_layout)
        layout.addStretch()

    def load_file(self, file_id: int) -> None:
        """Load music analysis predictions from database.

        Args:
            file_id: The database ID of the file.
        """
        self.file_id = file_id

        try:
            with db_session.get_session() as session:
                result = session.get(AnalysisResult, file_id)
                if result:
                    self.tempo_label.setText(
                        f"{int(round(result.tempo))} BPM" if result.tempo else "-"
                    )
                    self.key_label.setText(result.key or "-")
                    self.energy_label.setText(
                        f"{int(result.energy * 100)}%" if result.energy is not None else "-"
                    )
                    self.dance_label.setText(
                        f"{int(result.danceability * 100)}%"
                        if result.danceability is not None
                        else "-"
                    )

                    genre_string = "-"
                    if result.predicted_genre:
                        confidence = (
                            f" ({int(result.genre_confidence * 100)}%)"
                            if result.genre_confidence
                            else ""
                        )
                        genre_string = f"{result.predicted_genre}{confidence}"
                    self.genre_label.setText(genre_string)

                    mood_string = "-"
                    if result.predicted_mood:
                        confidence = (
                            f" ({int(result.mood_confidence * 100)}%)"
                            if result.mood_confidence
                            else ""
                        )
                        mood_string = f"{result.predicted_mood}{confidence}"
                    self.mood_label.setText(mood_string)
                else:
                    self._clear_labels()
        except Exception as exception:
            logger.error("Failed to load analysis for file ID {}: {}", file_id, exception)
            self._clear_labels()

    def _clear_labels(self) -> None:
        """Reset all labels to placeholder states."""
        self.tempo_label.setText("-")
        self.key_label.setText("-")
        self.energy_label.setText("-")
        self.dance_label.setText("-")
        self.genre_label.setText("-")
        self.mood_label.setText("-")
