"""Metadata panel widget for sound effects files."""

from loguru import logger
from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QFormLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

import vibecheck.session as db_session
from vibecheck.models.sfx_metadata import SfxMetadata


class SfxMetadataPanel(QWidget):
    """Sidebar panel for editing sound effects metadata details."""

    # Emitted when metadata is saved
    metadataSaved = Signal(int)  # file_id

    def __init__(self) -> None:
        """Initialize the SfxMetadataPanel UI."""
        super().__init__()
        self.file_id: int | None = None
        self._setup_ui()

    def _setup_ui(self) -> None:
        """Construct the SFX metadata form inputs and save button."""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)

        layout.addWidget(QLabel("<h3>SFX Metadata</h3>"))

        self.form_layout = QFormLayout()

        self.description_input = QTextEdit()
        self.description_input.setMaximumHeight(80)
        self.form_layout.addRow("Description:", self.description_input)

        self.source_input = QLineEdit()
        self.form_layout.addRow("Source Library:", self.source_input)

        self.tags_input = QLineEdit()
        self.form_layout.addRow("Original Tags:", self.tags_input)

        layout.addLayout(self.form_layout)

        layout.addSpacing(10)

        # Save button
        self.save_button = QPushButton("Save SFX Metadata")
        self.save_button.clicked.connect(self._on_save_clicked)
        self.save_button.setEnabled(False)
        layout.addWidget(self.save_button)
        layout.addStretch()

    def load_file(self, file_id: int) -> None:
        """Load SFX metadata from the database and populate the inputs.

        Args:
            file_id: The database ID of the file.
        """
        self.file_id = file_id
        self.save_button.setEnabled(True)

        try:
            with db_session.get_session() as session:
                meta = session.get(SfxMetadata, file_id)
                if meta:
                    self.description_input.setText(meta.description or "")
                    self.source_input.setText(meta.source_library or "")
                    self.tags_input.setText(meta.original_tags or "")
                else:
                    self._clear_inputs()
        except Exception as exception:
            logger.error("Failed to load SFX metadata for file ID {}: {}", file_id, exception)
            self._clear_inputs()

    def _clear_inputs(self) -> None:
        """Reset inputs to empty states."""
        self.description_input.clear()
        self.source_input.clear()
        self.tags_input.clear()
        self.save_button.setEnabled(False)

    def _on_save_clicked(self) -> None:
        """Commit the form edits back to the SfxMetadata record in the database."""
        if self.file_id is None:
            return

        try:
            with db_session.get_session() as session:
                meta = session.get(SfxMetadata, self.file_id)
                if not meta:
                    meta = SfxMetadata(file_id=self.file_id)
                    session.add(meta)

                meta.description = self.description_input.toPlainText().strip() or None
                meta.source_library = self.source_input.text().strip() or None
                meta.original_tags = self.tags_input.text().strip() or None

                session.commit()

            self.metadataSaved.emit(self.file_id)
            logger.info("Saved SFX metadata for file ID {}", self.file_id)
        except Exception as exception:
            logger.error("Failed to save SFX metadata for file ID {}: {}", self.file_id, exception)
