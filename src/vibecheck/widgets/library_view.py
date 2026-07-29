"""Library view widget displaying files, categories, and controls."""

from pathlib import Path

from loguru import logger
from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtGui import QDragEnterEvent, QDropEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QLineEdit,
    QListWidget,
    QMenu,
    QMessageBox,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

import vibecheck.session as db_session
from vibecheck.models.analysis_result import AnalysisResult
from vibecheck.models.audio_file import AudioFile
from vibecheck.models.repositories import AudioFileRepository
from vibecheck.models.sfx_analysis import SfxAnalysis
from vibecheck.utils.trash import move_to_trash


class LibraryView(QWidget):
    """Component layout split into sidebar categories and a main files list table."""

    # Signals
    fileSelected = Signal(int, str)  # file_id, filename
    playRequested = Signal(Path)  # absolute path to play
    # list of Path objects dragged-dropped, import_type ("music" | "sfx")
    importRequested = Signal(list, str)
    reviewRequested = Signal(int)  # file_id to review SFX category
    trashRequested = Signal(int)  # file_id to move to trash

    def __init__(self, library_root: Path) -> None:
        """Initialize the LibraryView.

        Args:
            library_root: Absolute Path to the library folder.
        """
        super().__init__()
        self.library_root = library_root
        self.selected_file_id: int | None = None
        self._current_filter: str | None = None
        self._current_search: str = ""

        self._setup_ui()
        self._connect_signals()

    def _setup_ui(self) -> None:
        """Construct the sidebar layout and table with type-specific columns."""
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)

        # Search bar at the top
        self.search_bar = QLineEdit()
        self.search_bar.setPlaceholderText("Search files by name...")
        main_layout.addWidget(self.search_bar)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        main_layout.addWidget(splitter)

        # 1. Sidebar Category/Filter list
        self.sidebar = QListWidget()
        self.sidebar.setFixedWidth(150)
        self._populate_sidebar()
        splitter.addWidget(self.sidebar)

        # 2. Main File List Table
        self.table = QTableWidget()
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setDragDropMode(QAbstractItemView.DragDropMode.DropOnly)
        self.table.setAcceptDrops(True)

        # Override drag and drop event handlers
        self.table.dragEnterEvent = self._table_drag_enter  # type: ignore[method-assign]
        self.table.dropEvent = self._table_drop  # type: ignore[method-assign]

        self.headers = [
            "✔",
            "Name",
            "Format",
            "Duration",
            "Source",
            "Status",
            "Tempo",
            "Key",
            "Genre",
        ]
        self.table.setColumnCount(len(self.headers))
        self.table.setHorizontalHeaderLabels(self.headers)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setStretchLastSection(True)
        splitter.addWidget(self.table)

        splitter.setSizes([150, 600])

    def _populate_sidebar(self) -> None:
        """Add default filters to the sidebar."""
        self.sidebar.addItem("All Music")
        self.sidebar.addItem("Used Music")
        self.sidebar.addItem("Unused Music")
        self.sidebar.addItem("All SFX")
        self.sidebar.addItem("Needs Review")
        self.sidebar.addItem("Used SFX")
        self.sidebar.addItem("Unused SFX")

    def _connect_signals(self) -> None:
        """Wire sidebar text selection, table click, double click, and context menus."""
        self.sidebar.currentTextChanged.connect(self._on_filter_changed)
        self.table.itemClicked.connect(self._on_table_click)
        self.table.itemDoubleClicked.connect(self._on_table_double_click)

        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._on_context_menu)

        self.search_bar.textChanged.connect(self._on_search_changed)

    def refresh(self) -> None:
        """Fetch all files and repopulate the table based on active filter."""
        self.table.setRowCount(0)

        filter_text = self._current_filter or "All Music"
        is_sfx_view = "SFX" in filter_text or "Review" in filter_text
        view_type = "sfx" if is_sfx_view else "music"

        # Update columns dynamically based on active filter type
        self.headers = ["✔", "Name", "Format", "Duration", "Source", "Status"]
        if view_type == "music":
            self.headers.extend(["Tempo", "Key", "Genre"])
        else:
            self.headers.extend(["Category", "Peak", "Loudness"])

        self.table.setColumnCount(len(self.headers))
        self.table.setHorizontalHeaderLabels(self.headers)

        try:
            with db_session.get_session() as session:
                repository = AudioFileRepository(session)
                files = repository.list_all()

                # Filter records based on sidebar choice
                filtered_files = []
                for file_record in files:
                    # Filter by unified type
                    if file_record.type != view_type:
                        continue

                    # Filter by status
                    if filter_text == "Needs Review":
                        if file_record.status != "needs_review":
                            continue
                    elif "Used" in filter_text:
                        if not file_record.used:
                            continue
                    elif "Unused" in filter_text:
                        if file_record.used:
                            continue
                    filtered_files.append(file_record)

                # Apply search text filter
                if self._current_search:
                    search_lower = self._current_search.lower()
                    filtered_files = [
                        f for f in filtered_files if search_lower in f.original_name.lower()
                    ]

                self.table.setRowCount(len(filtered_files))

                for row_idx, file_record in enumerate(filtered_files):
                    check_item = QTableWidgetItem("✔" if file_record.used else "")
                    check_item.setData(Qt.ItemDataRole.UserRole, file_record.id)
                    check_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                    self.table.setItem(row_idx, 0, check_item)

                    self.table.setItem(row_idx, 1, QTableWidgetItem(file_record.original_name))
                    self.table.setItem(row_idx, 2, QTableWidgetItem(file_record.format))

                    duration_string = ""
                    if file_record.duration_seconds is not None:
                        seconds = int(file_record.duration_seconds)
                        duration_string = f"{seconds // 60:02d}:{seconds % 60:02d}"
                    self.table.setItem(row_idx, 3, QTableWidgetItem(duration_string))
                    source_text = file_record.source_library or ""
                    self.table.setItem(row_idx, 4, QTableWidgetItem(source_text))
                    self.table.setItem(row_idx, 5, QTableWidgetItem(file_record.status))

                    # Type-specific column data
                    if view_type == "music":
                        analysis = session.get(AnalysisResult, file_record.id)
                        tempo_string = (
                            f"{int(round(analysis.tempo))} BPM"
                            if (analysis and analysis.tempo)
                            else ""
                        )
                        key_string = analysis.key if (analysis and analysis.key) else ""
                        genre_string = (
                            analysis.predicted_genre
                            if (analysis and analysis.predicted_genre)
                            else ""
                        )

                        self.table.setItem(row_idx, 6, QTableWidgetItem(tempo_string))
                        self.table.setItem(row_idx, 7, QTableWidgetItem(key_string))
                        self.table.setItem(row_idx, 8, QTableWidgetItem(genre_string))
                    else:
                        sfx = session.get(SfxAnalysis, file_record.id)
                        category_string = (
                            sfx.predicted_category if (sfx and sfx.predicted_category) else ""
                        )
                        peak_string = (
                            f"{sfx.peak_level:.2f}" if (sfx and sfx.peak_level is not None) else ""
                        )
                        loudness_string = (
                            f"{sfx.loudness:.1f} dB" if (sfx and sfx.loudness is not None) else ""
                        )

                        self.table.setItem(row_idx, 6, QTableWidgetItem(category_string))
                        self.table.setItem(row_idx, 7, QTableWidgetItem(peak_string))
                        self.table.setItem(row_idx, 8, QTableWidgetItem(loudness_string))

        except Exception as exception:
            logger.error("Failed to refresh files table: {}", exception)

    def _on_filter_changed(self, text: str) -> None:
        """Trigger update when filter text selection changes."""
        self._current_filter = text
        self.refresh()

    def _on_search_changed(self, search_text: str) -> None:
        """Update the current filter and refresh when search text changes."""
        self._current_search = search_text
        self.refresh()

    def _on_table_click(self, item: QTableWidgetItem) -> None:
        """Get selected row file ID and emit selected signal."""
        row = item.row()
        item_0 = self.table.item(row, 0)
        item_1 = self.table.item(row, 1)
        if item_0 is None or item_1 is None:
            return
        file_id = item_0.data(Qt.ItemDataRole.UserRole)
        filename = item_1.text()
        self.selected_file_id = file_id
        self.fileSelected.emit(file_id, filename)

    def _on_table_double_click(self, item: QTableWidgetItem) -> None:
        """Trigger absolute path playback signal on row double click."""
        row = item.row()
        item_0 = self.table.item(row, 0)
        if item_0 is None:
            return
        file_id = item_0.data(Qt.ItemDataRole.UserRole)
        try:
            with db_session.get_session() as session:
                file_record = session.get(AudioFile, file_id)
                if file_record:
                    absolute_path = self.library_root / file_record.path
                    self.playRequested.emit(absolute_path)
        except Exception as exception:
            logger.error("Failed to load file for playback: {}", exception)

    def _on_context_menu(self, pos: QPoint) -> None:
        """Generate context menu options (Mark as Used, Review SFX, Move to Trash)."""
        item = self.table.itemAt(pos)
        if not item:
            return

        row = item.row()
        item_0 = self.table.item(row, 0)
        item_1 = self.table.item(row, 1)
        item_5 = self.table.item(row, 5)
        if item_0 is None or item_1 is None or item_5 is None:
            return
        file_id = item_0.data(Qt.ItemDataRole.UserRole)
        filename = item_1.text()
        status = item_5.text()

        # Check DB to determine if file is SFX
        is_sfx = False
        try:
            with db_session.get_session() as session:
                f = session.get(AudioFile, file_id)
                if f and f.type == "sfx":
                    is_sfx = True
        except Exception as exception:
            logger.error("Failed to check type for context menu: {}", exception)

        menu = QMenu(self)

        mark_used_action = menu.addAction("Mark as Used...")

        review_action = None
        if is_sfx and status == "needs_review":
            review_action = menu.addAction("Review SFX Category...")

        trash_action = menu.addAction("Move to Trash")
        reveal_action = menu.addAction("Reveal in File Manager")

        action = menu.exec(self.table.mapToGlobal(pos))
        if action == mark_used_action:
            from datetime import datetime

            from vibecheck.dialogs.mark_used_dialog import MarkUsedDialog
            from vibecheck.models.usage_entry import UsageEntry

            dialog = MarkUsedDialog(filename)
            if dialog.exec() == MarkUsedDialog.DialogCode.Accepted:
                project, role, notes = dialog.get_data()
                try:
                    with db_session.get_session() as session:
                        file_record = session.get(AudioFile, file_id)
                        if file_record:
                            file_record.used = True
                        entry = UsageEntry(
                            file_id=file_id,
                            project=project,
                            role=role or None,
                            used_at=datetime.utcnow(),
                            notes=notes or None,
                        )
                        session.add(entry)
                        session.commit()
                    self.refresh()
                    self.fileSelected.emit(file_id, filename)
                except Exception as exception:
                    logger.error("Context menu mark used failed: {}", exception)

        elif review_action and action == review_action:
            self.reviewRequested.emit(file_id)

        elif action == trash_action:
            reply = QMessageBox.question(
                self,
                "Move to Trash",
                f"Are you sure you want to move '{filename}' to the system trash?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if reply == QMessageBox.StandardButton.Yes:
                self._trash_file(file_id)

        elif action == reveal_action:
            self._reveal_in_file_manager(file_id)

    def _reveal_in_file_manager(self, file_id: int) -> None:
        """Open the file's containing folder in the system file manager."""
        try:
            with db_session.get_session() as session:
                file_record = session.get(AudioFile, file_id)
                if file_record:
                    absolute_path = self.library_root / file_record.path
                    from PySide6.QtCore import QUrl
                    from PySide6.QtGui import QDesktopServices

                    QDesktopServices.openUrl(QUrl.fromLocalFile(str(absolute_path.parent)))
        except Exception as exception:
            logger.error("Failed to reveal file in file manager: {}", exception)

    def _trash_file(self, file_id: int) -> None:
        """Call trash wrapper and delete the audio file record from the database."""
        try:
            with db_session.get_session() as session:
                file_record = session.get(AudioFile, file_id)
                if file_record:
                    absolute_path = self.library_root / file_record.path
                    if move_to_trash(absolute_path):
                        session.delete(file_record)
                        session.commit()
                        logger.info("Successfully trashed and deleted file ID {}", file_id)
                        self.refresh()
                        self._clear_selection()
                    else:
                        QMessageBox.critical(self, "Error", "Failed to move file to trash.")
        except Exception as exception:
            logger.error("Failed to trash file ID {}: {}", file_id, exception)

    def _clear_selection(self) -> None:
        """Clear current selected row indices."""
        self.selected_file_id = None
        self.table.clearSelection()

    def _table_drag_enter(self, event: QDragEnterEvent) -> None:
        """Accept proposed drops if URLs are present."""
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def _table_drop(self, event: QDropEvent) -> None:
        """Retrieve local paths from dropped URLs and emit importRequested signal."""
        paths = []
        for url in event.mimeData().urls():
            local_path = Path(url.toLocalFile())
            paths.append(local_path)
        if paths:
            filter_text = self._current_filter or "All Music"
            is_sfx_view = "SFX" in filter_text or "Review" in filter_text
            import_type = "sfx" if is_sfx_view else "music"
            self.importRequested.emit(paths, import_type)
