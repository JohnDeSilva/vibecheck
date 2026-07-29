"""Sound effects analysis results display panel."""

from loguru import logger
from PySide6.QtWidgets import QFormLayout, QLabel, QVBoxLayout, QWidget

import vibecheck.session as db_session
from vibecheck.models.sfx_analysis import SfxAnalysis


class SfxAnalysisPanel(QWidget):
    """Sidebar panel showing predicted category, peak, loudness, and duration category for SFX."""

    def __init__(self) -> None:
        """Initialize the SfxAnalysisPanel UI."""
        super().__init__()
        self.file_id: int | None = None
        self._setup_ui()

    def _setup_ui(self) -> None:
        """Construct display labels for SFX characteristics."""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)

        layout.addWidget(QLabel("<h3>AI Analysis Results</h3>"))

        self.form_layout = QFormLayout()

        self.category_label = QLabel("-")
        self.form_layout.addRow("Predicted Category:", self.category_label)

        self.confidence_label = QLabel("-")
        self.form_layout.addRow("Confidence Score:", self.confidence_label)

        self.alts_label = QLabel("-")
        self.alts_label.setWordWrap(True)
        self.form_layout.addRow("Alternative Matches:", self.alts_label)

        self.duration_label = QLabel("-")
        self.form_layout.addRow("Duration Profile:", self.duration_label)

        self.peak_label = QLabel("-")
        self.form_layout.addRow("Peak Amplitude:", self.peak_label)

        self.loudness_label = QLabel("-")
        self.form_layout.addRow("RMS Loudness:", self.loudness_label)

        layout.addLayout(self.form_layout)
        layout.addStretch()

    def load_file(self, file_id: int) -> None:
        """Load SFX analysis details from database.

        Args:
            file_id: The database ID of the file.
        """
        self.file_id = file_id

        try:
            with db_session.get_session() as session:
                result = session.get(SfxAnalysis, file_id)
                if result:
                    self.category_label.setText(result.predicted_category or "-")
                    self.confidence_label.setText(
                        f"{int(result.category_confidence * 100)}%"
                        if result.category_confidence is not None
                        else "-"
                    )
                    self.alts_label.setText(result.alt_categories or "None")
                    self.duration_label.setText(result.duration_category or "-")
                    self.peak_label.setText(
                        f"{result.peak_level:.2f}" if result.peak_level is not None else "-"
                    )
                    self.loudness_label.setText(
                        f"{result.loudness:.1f} dBFS" if result.loudness is not None else "-"
                    )
                else:
                    self._clear_labels()
        except Exception as exception:
            logger.error("Failed to load SFX analysis for file ID {}: {}", file_id, exception)
            self._clear_labels()

    def _clear_labels(self) -> None:
        """Reset display labels to placeholders."""
        self.category_label.setText("-")
        self.confidence_label.setText("-")
        self.alts_label.setText("-")
        self.duration_label.setText("-")
        self.peak_label.setText("-")
        self.loudness_label.setText("-")
