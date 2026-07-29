"""Usage tracking panel widget to view and add project usage entries."""

from datetime import datetime

from loguru import logger
from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

import vibecheck.session as db_session
from vibecheck.dialogs.mark_used_dialog import MarkUsedDialog
from vibecheck.models.audio_file import AudioFile
from vibecheck.models.repositories import UsageRepository
from vibecheck.models.usage_entry import UsageEntry


class UsagePanel(QWidget):
    """Sidebar panel listing all video projects this audio file has been used in."""

    # Emitted when a new usage entry is successfully recorded
    usageLogged = Signal(int)  # file_id

    def __init__(self) -> None:
        """Initialize the UsagePanel UI."""
        super().__init__()
        self.file_id: int | None = None
        self.filename = ""
        self._setup_ui()

    def _setup_ui(self) -> None:
        """Construct the header controls and usage history table."""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)

        header_layout = QHBoxLayout()
        header_layout.addWidget(QLabel("<h3>Usage Tracking</h3>"))

        self.mark_button = QPushButton("Mark as Used")
        self.mark_button.clicked.connect(self._on_mark_used_clicked)
        self.mark_button.setEnabled(False)
        header_layout.addWidget(self.mark_button)
        layout.addLayout(header_layout)

        # Table for usage logs
        self.table = QTableWidget()
        self.table.setColumnCount(3)
        self.table.setHorizontalHeaderLabels(["Date", "Project", "Role"])
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.table)

    def load_file(self, file_id: int, filename: str) -> None:
        """Load usage log entries for a file.

        Args:
            file_id: The database ID of the file.
            filename: The filename displayed in dialogs.
        """
        self.file_id = file_id
        self.filename = filename
        self.mark_button.setEnabled(True)

        self._refresh_table()

    def _refresh_table(self) -> None:
        """Fetch usage history entries from database and populate table."""
        self.table.setRowCount(0)
        if self.file_id is None:
            return

        try:
            with db_session.get_session() as session:
                repository = UsageRepository(session)
                entries = repository.list_by_file(self.file_id)

                self.table.setRowCount(len(entries))
                for row_idx, entry in enumerate(entries):
                    date_string = entry.used_at.strftime("%Y-%m-%d")

                    self.table.setItem(row_idx, 0, QTableWidgetItem(date_string))
                    self.table.setItem(row_idx, 1, QTableWidgetItem(entry.project))
                    self.table.setItem(row_idx, 2, QTableWidgetItem(entry.role or ""))
        except Exception as exception:
            logger.error("Failed to load usage log for file ID {}: {}", self.file_id, exception)

    def _on_mark_used_clicked(self) -> None:
        """Launch the mark used dialog and commit new usage records to database."""
        if self.file_id is None:
            return

        dialog = MarkUsedDialog(self.filename)
        if dialog.exec() == MarkUsedDialog.DialogCode.Accepted:
            project, role, notes = dialog.get_data()
            try:
                with db_session.get_session() as session:
                    # Update AudioFile used status
                    audio_file = session.get(AudioFile, self.file_id)
                    if audio_file:
                        audio_file.used = True

                    # Insert UsageEntry
                    entry = UsageEntry(
                        file_id=self.file_id,
                        project=project,
                        role=role or None,
                        used_at=datetime.utcnow(),
                        notes=notes or None,
                    )
                    session.add(entry)
                    session.commit()

                logger.info("Marked file ID {} as used in project {}", self.file_id, project)
                self._refresh_table()
                self.usageLogged.emit(self.file_id)
            except Exception as exception:
                logger.error("Failed to mark file ID {} as used: {}", self.file_id, exception)
