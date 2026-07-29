"""Metadata panel widget for displaying and editing music file tags."""

from loguru import logger
from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QFormLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

import vibecheck.session as db_session
from vibecheck.models.metadata_tag import MetadataTag


class MetadataPanel(QWidget):
    """Sidebar panel for editing music file ID3/metadata tags."""

    # Emitted when metadata is saved
    metadataSaved = Signal(int)  # file_id

    def __init__(self) -> None:
        """Initialize the MetadataPanel UI."""
        super().__init__()
        self.file_id: int | None = None
        self._setup_ui()

    def _setup_ui(self) -> None:
        """Construct the metadata panel form layout and labels."""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)

        layout.addWidget(QLabel("<h3>File Metadata</h3>"))

        self.form_layout = QFormLayout()

        self.title_input = QLineEdit()
        self.form_layout.addRow("Title:", self.title_input)

        self.artist_input = QLineEdit()
        self.form_layout.addRow("Artist:", self.artist_input)

        self.album_input = QLineEdit()
        self.form_layout.addRow("Album:", self.album_input)

        self.genre_input = QLineEdit()
        self.form_layout.addRow("Genre:", self.genre_input)

        self.mood_input = QLineEdit()
        self.form_layout.addRow("Mood:", self.mood_input)

        self.year_input = QLineEdit()
        self.form_layout.addRow("Year:", self.year_input)

        layout.addLayout(self.form_layout)

        # Tech details labels (read-only)
        self.tech_layout = QFormLayout()
        self.bitrate_label = QLabel("-")
        self.tech_layout.addRow("Bitrate:", self.bitrate_label)
        self.sample_rate_label = QLabel("-")
        self.tech_layout.addRow("Sample Rate:", self.sample_rate_label)
        self.channels_label = QLabel("-")
        self.tech_layout.addRow("Channels:", self.channels_label)
        layout.addLayout(self.tech_layout)

        layout.addSpacing(10)

        # Save button
        self.save_button = QPushButton("Save Tags")
        self.save_button.clicked.connect(self._on_save_clicked)
        self.save_button.setEnabled(False)
        layout.addWidget(self.save_button)
        layout.addStretch()

    def load_file(self, file_id: int) -> None:
        """Load file tags from the database and populate the inputs.

        Args:
            file_id: The database ID of the file.
        """
        self.file_id = file_id
        self.save_button.setEnabled(True)

        try:
            with db_session.get_session() as session:
                tag = session.get(MetadataTag, file_id)
                if tag:
                    self.title_input.setText(tag.title or "")
                    self.artist_input.setText(tag.artist or "")
                    self.album_input.setText(tag.album or "")
                    self.genre_input.setText(tag.genre or "")
                    self.mood_input.setText(tag.mood or "")
                    self.year_input.setText(str(tag.year) if tag.year is not None else "")

                    self.bitrate_label.setText(f"{tag.bitrate} kbps" if tag.bitrate else "-")
                    self.sample_rate_label.setText(
                        f"{tag.sample_rate} Hz" if tag.sample_rate else "-"
                    )
                    self.channels_label.setText(str(tag.channels) if tag.channels else "-")
                else:
                    self._clear_inputs()
        except Exception as exception:
            logger.error("Failed to load metadata for file ID {}: {}", file_id, exception)
            self._clear_inputs()

    def _clear_inputs(self) -> None:
        """Reset all inputs to empty states."""
        self.title_input.clear()
        self.artist_input.clear()
        self.album_input.clear()
        self.genre_input.clear()
        self.mood_input.clear()
        self.year_input.clear()
        self.bitrate_label.setText("-")
        self.sample_rate_label.setText("-")
        self.channels_label.setText("-")
        self.save_button.setEnabled(False)

    def _on_save_clicked(self) -> None:
        """Commit the form edits back to the MetadataTag record in the database."""
        if self.file_id is None:
            return

        try:
            with db_session.get_session() as session:
                tag = session.get(MetadataTag, self.file_id)
                if not tag:
                    tag = MetadataTag(file_id=self.file_id)
                    session.add(tag)

                tag.title = self.title_input.text().strip() or None
                tag.artist = self.artist_input.text().strip() or None
                tag.album = self.album_input.text().strip() or None
                tag.genre = self.genre_input.text().strip() or None
                tag.mood = self.mood_input.text().strip() or None

                year_text = self.year_input.text().strip()
                tag.year = int(year_text) if year_text.isdigit() else None

                session.commit()

            self.metadataSaved.emit(self.file_id)
            logger.info("Saved metadata tags for file ID {}", self.file_id)
        except Exception as exception:
            logger.error("Failed to save metadata tags for file ID {}: {}", self.file_id, exception)
