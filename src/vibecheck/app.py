"""Main application window container and controller."""

import sys
from pathlib import Path
from typing import Any

from loguru import logger
from PySide6.QtCore import Qt, QThread, Slot
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QSplitter,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

import vibecheck.session as db_session
from vibecheck.database.engine import create_session_factory
from vibecheck.dialogs.review_sfx_dialog import ReviewSfxDialog
from vibecheck.dialogs.settings_dialog import SettingsDialog
from vibecheck.dialogs.welcome_dialog import WelcomeDialog
from vibecheck.models.audio_file import AudioFile
from vibecheck.models.library_metadata import LibraryMetadata
from vibecheck.models.sfx_analysis import SfxAnalysis
from vibecheck.utils.model_downloader import (
    ensure_models_downloaded,
    ensure_models_symlink,
)
from vibecheck.widgets.analysis_panel import AnalysisPanel
from vibecheck.widgets.library_view import LibraryView
from vibecheck.widgets.metadata_panel import MetadataPanel
from vibecheck.widgets.playback_bar import PlaybackBar
from vibecheck.widgets.sfx_analysis_panel import SfxAnalysisPanel
from vibecheck.widgets.sfx_metadata_panel import SfxMetadataPanel
from vibecheck.widgets.usage_panel import UsagePanel
from vibecheck.widgets.waveform_widget import WaveformWidget
from vibecheck.workers.analyzer import MusicAnalyzer
from vibecheck.workers.importer import ImporterWorker
from vibecheck.workers.scanner import ScannerWorker
from vibecheck.workers.sfx_analyzer import SfxAnalyzer


class MainWindow(QMainWindow):
    """Main application window for Vibecheck."""

    def __init__(self, library_path: Path | None = None) -> None:
        """Initialize the main window."""
        super().__init__()
        self.setWindowTitle("Vibecheck Audio Organizer")
        self.resize(1050, 700)

        self.library_root: Path | None = None
        self._current_import_type = "music"
        self._pending_analysis_runs = 0

        # Thread references to protect workers from early garbage collection
        self._scanner_thread: QThread | None = None
        self._importer_thread: QThread | None = None
        self._active_scanner: ScannerWorker | None = None
        self._active_importer: ImporterWorker | None = None
        self._import_scan_remaining: list[Path] = []
        self._discovered_import_files: list[tuple[Path, str, int, str]] = []

        self._setup_menu()
        self._setup_status_bar()

        if library_path:
            self._load_library(library_path)

    def closeEvent(self, event: Any) -> None:  # noqa: N802
        """Clean up background threads when the window is closed."""
        logger.info("Shutting down background threads...")
        if hasattr(self, "music_analyzer"):
            self.music_analyzer.cancel()
        if hasattr(self, "sfx_analyzer"):
            self.sfx_analyzer.cancel()
        if self._scanner_thread is not None:
            self._scanner_thread.quit()
            self._scanner_thread.wait(3000)
        if self._importer_thread is not None:
            self._importer_thread.quit()
            self._importer_thread.wait(3000)
        super().closeEvent(event)

    def showEvent(self, event: Any) -> None:  # noqa: N802
        """Handle welcome dialog display when window is first shown."""
        super().showEvent(event)
        if self.library_root is None:
            self._prompt_welcome()

    def _prompt_welcome(self) -> None:
        """Render the welcome dialog to force opening/creating a library on boot."""
        dialog = WelcomeDialog()
        if dialog.exec() == WelcomeDialog.DialogCode.Accepted:
            path = dialog.library_path
            if path:
                if dialog.library_type:
                    self._create_new_library(path, dialog.library_type)
                else:
                    self._load_library(path)
        else:
            sys.exit(0)

    def _setup_menu(self) -> None:
        """Construct File and Help options in window top menu bar."""
        menu_bar = self.menuBar()

        # File menu
        file_menu = menu_bar.addMenu("File")

        open_action = file_menu.addAction("Open Library...")
        open_action.triggered.connect(self._on_open_library_triggered)

        settings_action = file_menu.addAction("Settings...")
        settings_action.triggered.connect(self._on_settings_triggered)

        file_menu.addSeparator()

        exit_action = file_menu.addAction("Exit")
        exit_action.triggered.connect(self.close)

        # Help menu
        help_menu = menu_bar.addMenu("Help")
        about_action = help_menu.addAction("About Vibecheck")
        about_action.triggered.connect(self._on_about_triggered)

    def _setup_status_bar(self) -> None:
        """Configure standard text status label and analysis progress bar in status bar."""
        status_bar = self.statusBar()
        self.status_label = QLabel("No library loaded.")
        status_bar.addWidget(self.status_label)

        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        self.progress_bar.setMaximumWidth(200)
        status_bar.addPermanentWidget(self.progress_bar)

    def _create_new_library(self, path: Path, library_type: str) -> None:
        """Initialize database tables and library schema metadata on disk."""
        logger.info("Creating new library at {}", path)
        try:
            session_factory = create_session_factory(path)
            db_session.set_session_factory(session_factory)
            db_session.set_library_root(path)

            with session_factory() as session:
                session.merge(LibraryMetadata(key="library_type", value="unified"))
                session.merge(LibraryMetadata(key="schema_version", value="0001"))
                session.commit()

            self.library_root = path
            self.status_label.setText(f"Created Unified Library: {path}")

            ensure_models_downloaded()
            ensure_models_symlink(path)

            self._setup_central_layout()
            self._run_initial_setup_scan(path)
        except Exception as exception:
            logger.error("Failed to create new library: {}", exception)
            QMessageBox.critical(self, "Error", f"Failed to create new library:\n{exception}")
            self._prompt_welcome()

    def _load_library(self, path: Path) -> None:
        """Open existing database, run Alembic head migrations, and update UI widgets."""
        logger.info("Loading library from {}", path)
        try:
            session_factory = create_session_factory(path)
            db_session.set_session_factory(session_factory)
            db_session.set_library_root(path)
            from vibecheck.utils.logger import configure_library_logger

            configure_library_logger(path)

            self.library_root = path
            self.status_label.setText(f"Loaded Unified Library: {path}")

            ensure_models_downloaded()
            ensure_models_symlink(path)

            self._setup_central_layout()
            self._run_initial_setup_scan(path)
        except Exception as exception:
            logger.error("Failed to load library: {}", exception)
            QMessageBox.critical(self, "Error", f"Failed to load library:\n{exception}")
            self._prompt_welcome()

    def _setup_central_layout(self) -> None:
        """Construct the split layout panels and initialize player/waveform components."""
        if self.centralWidget():
            self.centralWidget().deleteLater()

        central_widget = QWidget()
        self.setCentralWidget(central_widget)

        main_layout = QHBoxLayout(central_widget)
        main_layout.setContentsMargins(5, 5, 5, 5)

        self.main_splitter = QSplitter(Qt.Orientation.Horizontal)
        main_layout.addWidget(self.main_splitter)

        left_widget = QWidget()
        left_layout = QVBoxLayout(left_widget)
        left_layout.setContentsMargins(0, 0, 0, 0)

        assert self.library_root is not None
        self.library_view = LibraryView(self.library_root)
        left_layout.addWidget(self.library_view, stretch=1)

        # Playback control bar
        self.playback_bar = PlaybackBar()
        left_layout.addWidget(self.playback_bar)

        # Interactive Waveform
        self.waveform_widget = WaveformWidget()
        left_layout.addWidget(self.waveform_widget)

        self.main_splitter.addWidget(left_widget)

        self.sidebar_tabs = QTabWidget()
        self.sidebar_tabs.setFixedWidth(300)

        # Instantiate all potential panels
        self.metadata_panel = MetadataPanel()
        self.analysis_panel = AnalysisPanel()
        self.sfx_metadata_panel = SfxMetadataPanel()
        self.sfx_analysis_panel = SfxAnalysisPanel()
        self.usage_panel = UsagePanel()

        # Default tabs configuration
        self._update_sidebar_tabs("music")

        self.main_splitter.addWidget(self.sidebar_tabs)
        self.main_splitter.setSizes([750, 300])

        self._connect_ui_signals()
        self.library_view.refresh()

    def _update_sidebar_tabs(self, file_type: str) -> None:
        """Dynamically add/remove tabs to display either music or SFX details."""
        self.sidebar_tabs.clear()
        if file_type == "music":
            self.sidebar_tabs.addTab(self.metadata_panel, "Metadata")
            self.sidebar_tabs.addTab(self.analysis_panel, "AI Analysis")
        else:
            self.sidebar_tabs.addTab(self.sfx_metadata_panel, "SFX Metadata")
            self.sidebar_tabs.addTab(self.sfx_analysis_panel, "AI Analysis")
        self.sidebar_tabs.addTab(self.usage_panel, "Usage")

    def _connect_ui_signals(self) -> None:
        """Map double clicks, selections, review requests, and saves to corresponding slots."""
        self.library_view.fileSelected.connect(self._on_file_selected)
        self.library_view.playRequested.connect(self._on_play_requested)
        self.library_view.importRequested.connect(self._on_import_requested)

        self.playback_bar.positionChanged.connect(self.waveform_widget.set_playhead_position)
        self.waveform_widget.seekRequested.connect(self.playback_bar.set_position)

        self.metadata_panel.metadataSaved.connect(lambda file_id: self.library_view.refresh())
        self.sfx_metadata_panel.metadataSaved.connect(lambda file_id: self.library_view.refresh())
        self.library_view.reviewRequested.connect(self._on_review_requested)
        self.usage_panel.usageLogged.connect(lambda file_id: self.library_view.refresh())

    @Slot(int, str)
    def _on_file_selected(self, file_id: int, filename: str) -> None:
        """Trigger sidebar tabs data reloads when a new table row is clicked."""
        file_type = "music"
        try:
            with db_session.get_session() as session:
                f = session.get(AudioFile, file_id)
                if f:
                    file_type = f.type
        except Exception as exception:
            logger.error("Failed to read file type for selection layout: {}", exception)

        # Update active tab set
        self._update_sidebar_tabs(file_type)

        if file_type == "music":
            self.metadata_panel.load_file(file_id)
            self.analysis_panel.load_file(file_id)
        else:
            self.sfx_metadata_panel.load_file(file_id)
            self.sfx_analysis_panel.load_file(file_id)

        self.usage_panel.load_file(file_id, filename)

    @Slot(Path)
    def _on_play_requested(self, absolute_path: Path) -> None:
        """Load audio into player and waveform and toggle playhead playback."""
        if absolute_path.exists():
            self.playback_bar.load_audio(absolute_path)
            self.waveform_widget.load_audio(absolute_path)
            self.playback_bar.toggle_play()

    @Slot(list, str)
    def _on_import_requested(self, paths: list[Path], import_type: str) -> None:
        """Scan incoming paths inside a Scanner thread first."""
        self._current_import_type = import_type
        self.status_label.setText("Scanning imported files...")
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(0)

        self._scanner_thread = QThread()
        self._import_scan_remaining = list(paths)
        self._discovered_import_files = []
        self._scan_next_import_path()

    def _scan_next_import_path(self) -> None:
        """Scan files in the remaining paths loop or transition to importer."""
        if not self._import_scan_remaining:
            self._start_importer_worker()
            return

        next_path = self._import_scan_remaining.pop(0)

        if next_path.is_file():
            try:
                from vibecheck.workers.scanner import SUPPORTED_FORMATS, compute_sha256

                if next_path.suffix.lower() in SUPPORTED_FORMATS:
                    checksum = compute_sha256(next_path)
                    size = next_path.stat().st_size
                    self._discovered_import_files.append(
                        (next_path, checksum, size, self._current_import_type)
                    )
            except Exception as exception:
                logger.error("Scan file failed: {}", exception)
            self._scan_next_import_path()
        elif next_path.is_dir():
            worker = ScannerWorker(next_path)
            thread = self._scanner_thread
            if thread is not None:
                worker.moveToThread(thread)
                thread.started.connect(worker.run)
                worker.scanComplete.connect(self._on_scan_import_complete)
                worker.scanFailed.connect(self._on_scan_import_failed)
                thread.start()
                self._active_scanner = worker

    def _on_scan_import_complete(self, discovered_list: list[Any]) -> None:
        """Gather scan results, terminate scan thread, and check remaining paths."""
        self._discovered_import_files.extend(discovered_list)
        thread = self._scanner_thread
        if thread is not None:
            thread.quit()
            thread.wait()
        self._scan_next_import_path()

    def _on_scan_import_failed(self, error_msg: str) -> None:
        """Log scan failure, terminate scan thread, and check remaining paths."""
        logger.error("Scan import folder failed: {}", error_msg)
        thread = self._scanner_thread
        if thread is not None:
            thread.quit()
            thread.wait()
        self._scan_next_import_path()

    def _start_importer_worker(self) -> None:
        """Instantiate and execute ImporterWorker thread to copy files into library."""
        if not self._discovered_import_files:
            self.status_label.setText("No new audio files discovered for import.")
            self.progress_bar.setVisible(False)
            return

        self.status_label.setText("Copying files into library...")
        files_to_copy = [item[0] for item in self._discovered_import_files]

        assert self.library_root is not None
        self._importer_thread = QThread()
        worker = ImporterWorker(files_to_copy, self.library_root, self._current_import_type)
        thread = self._importer_thread
        if thread is not None:
            worker.moveToThread(thread)
            thread.started.connect(worker.run)
            worker.progressUpdated.connect(self._on_import_progress)
            worker.importComplete.connect(self._on_import_complete)
            worker.importFailed.connect(self._on_import_failed)
            thread.start()
            self._active_importer = worker

    def _on_import_progress(self, current: int, total: int) -> None:
        """Update progress bar values."""
        self.progress_bar.setValue(int((current / total) * 100))

    def _on_import_complete(self, imported_ids: list[Any]) -> None:
        """Cleanup importer thread, refresh table, and run AI analysis on new file IDs."""
        thread = self._importer_thread
        if thread is not None:
            thread.quit()
            thread.wait()
        self.library_view.refresh()

        if not imported_ids:
            self.status_label.setText("Import done (no new files copied).")
            self.progress_bar.setVisible(False)
            return

        self._trigger_analysis_on_ids(imported_ids)

    def _run_initial_setup_scan(self, path: Path) -> None:
        """Scan existing files in-place and catalog them in the database."""
        self.status_label.setText("Scanning library folder in-place...")
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(0)

        self._scanner_thread = QThread()
        self._active_scanner = ScannerWorker(path)
        self._active_scanner.moveToThread(self._scanner_thread)

        self._scanner_thread.started.connect(self._active_scanner.run)
        self._active_scanner.progressUpdated.connect(self._on_scan_progress)
        self._active_scanner.scanComplete.connect(self._on_initial_setup_scan_complete)
        self._active_scanner.scanFailed.connect(self._on_initial_setup_scan_failed)

        self._scanner_thread.start()

    def _on_scan_progress(self, current: int, total: int) -> None:
        """Update progress bar during scanning phase."""
        self.progress_bar.setValue(int((current / total) * 100))

    def _on_initial_setup_scan_complete(self, discovered_list: list[Any]) -> None:
        """Insert scanned files into DB in-place, refresh, and trigger analysis."""
        thread = self._scanner_thread
        if thread is not None:
            thread.quit()
            thread.wait()

        if not discovered_list:
            self.status_label.setText("Library setup complete (no audio files found).")
            self.progress_bar.setVisible(False)
            return

        imported_ids = []
        try:
            with db_session.get_session() as session:
                for file_path, checksum, size_bytes, audio_type in discovered_list:
                    assert self.library_root is not None
                    if ".config" in file_path.parts:
                        continue
                    relative_path = file_path.relative_to(self.library_root)

                    # Deduplication check
                    from vibecheck.models.repositories import AudioFileRepository

                    repository = AudioFileRepository(session)
                    existing = repository.get_by_checksum(checksum)
                    if existing is not None:
                        continue

                    audio_file = AudioFile(
                        path=relative_path.as_posix(),
                        original_name=file_path.name,
                        format=file_path.suffix.lower().lstrip("."),
                        checksum=checksum,
                        size_bytes=size_bytes,
                        duration_seconds=0.0,
                        type=audio_type,
                    )
                    session.add(audio_file)
                    session.commit()
                    imported_ids.append(audio_file.id)
        except Exception as exception:
            logger.error("Initial setup DB insertion failed: {}", exception)

        self.library_view.refresh()

        if not imported_ids:
            self.status_label.setText("Library setup complete (no new files added).")
            self.progress_bar.setVisible(False)
            return

        self._trigger_analysis_on_ids(imported_ids)

    def _on_initial_setup_scan_failed(self, error_msg: str) -> None:
        """Handle initial scan failure."""
        thread = self._scanner_thread
        if thread is not None:
            thread.quit()
            thread.wait()
        logger.error("Initial setup scan failed: {}", error_msg)
        self.status_label.setText("Initial setup scan failed.")
        self.progress_bar.setVisible(False)
        QMessageBox.critical(self, "Error", f"Failed to scan library directory:\n{error_msg}")

    def _trigger_analysis_on_ids(self, imported_ids: list[int]) -> None:
        """Trigger AI analysis for the list of AudioFile IDs."""
        music_ids = []
        sfx_ids = []
        try:
            with db_session.get_session() as session:
                for fid in imported_ids:
                    f = session.get(AudioFile, fid)
                    if f:
                        if f.type == "music":
                            music_ids.append(fid)
                        else:
                            sfx_ids.append(fid)
        except Exception as exception:
            logger.error("Failed to partition IDs: {}", exception)

        self.status_label.setText("Extracting AI features & classifying...")
        self.progress_bar.setValue(0)

        assert self.library_root is not None
        models_dir = self.library_root / ".config" / "models"

        self._pending_analysis_runs = 0

        if music_ids:
            self._pending_analysis_runs += 1
            self.music_analyzer = MusicAnalyzer(self.library_root, models_dir)
            self.music_analyzer.progressUpdated.connect(self._on_analysis_progress)
            self.music_analyzer.batchFinished.connect(self._on_analysis_one_finished)
            self.music_analyzer.analyze_files(music_ids)

        if sfx_ids:
            self._pending_analysis_runs += 1
            yamnet_path = models_dir / "yamnet.onnx"
            self.sfx_analyzer = SfxAnalyzer(self.library_root, yamnet_path)
            self.sfx_analyzer.progressUpdated.connect(self._on_analysis_progress)
            self.sfx_analyzer.batchFinished.connect(self._on_analysis_one_finished)
            self.sfx_analyzer.analyze_files(sfx_ids)

        if self._pending_analysis_runs == 0:
            self.status_label.setText("Import done (no new files copied).")
            self.progress_bar.setVisible(False)

    def _on_analysis_one_finished(self) -> None:
        """Decrement pending analysis counters and finalize batch."""
        self._pending_analysis_runs -= 1
        if self._pending_analysis_runs <= 0:
            self._on_analysis_batch_finished()

    def _on_import_failed(self, error_msg: str) -> None:
        """Display error box and cleanup importer thread resources on failure."""
        thread = self._importer_thread
        if thread is not None:
            thread.quit()
            thread.wait()
        logger.error("Import worker failed: {}", error_msg)
        self.status_label.setText("Import failed.")
        self.progress_bar.setVisible(False)
        QMessageBox.critical(self, "Error", f"Failed to import files:\n{error_msg}")

    def _on_analysis_progress(self, current: int, total: int) -> None:
        """Update status bar progress during feature analysis."""
        self.progress_bar.setValue(int((current / total) * 100))

    def _on_analysis_batch_finished(self) -> None:
        """Refresh library table items and update label on complete feature extraction."""
        self.status_label.setText("Library imported and analyzed successfully.")
        self.progress_bar.setVisible(False)
        self.library_view.refresh()

    @Slot(int)
    def _on_review_requested(self, file_id: int) -> None:
        """Open the sound effect predictions review dialog for category confirmations."""
        try:
            with db_session.get_session() as session:
                file_record = session.get(AudioFile, file_id)
                sfx = session.get(SfxAnalysis, file_id)
                if not file_record or not sfx:
                    return

                dialog = ReviewSfxDialog(
                    file_record.original_name,
                    sfx.predicted_category or "",
                    sfx.category_confidence or 0.0,
                    sfx.alt_categories or "",
                )
                if dialog.exec() == ReviewSfxDialog.DialogCode.Accepted:
                    sfx.predicted_category = dialog.selected_category
                    sfx.category_confidence = 1.0
                    file_record.status = "analysis_done"
                    session.commit()

                    logger.info(
                        "Confirmed SFX category '{}' for file ID {}",
                        dialog.selected_category,
                        file_id,
                    )
                    self.library_view.refresh()
                    self._on_file_selected(file_id, file_record.original_name)
        except Exception as exception:
            logger.error("Failed to run category review for file ID {}: {}", file_id, exception)

    def _on_open_library_triggered(self) -> None:
        """Trigger directory browse dialog to open existing database catalog."""
        folder = QFileDialog.getExistingDirectory(self, "Open Existing Library Folder")
        if folder:
            self._load_library(Path(folder))

    def _on_settings_triggered(self) -> None:
        """Open Settings dialog block."""
        dialog = SettingsDialog()
        if dialog.exec() == SettingsDialog.DialogCode.Accepted:
            if self.library_view:
                self.library_view.refresh()

    def _on_about_triggered(self) -> None:
        """Render standard about description dialog."""
        QMessageBox.about(
            self,
            "About Vibecheck",
            "<h3>Vibecheck Audio Organizer v0.1.0</h3>"
            "<p>A Python + PySide6 video editor audio management tool.</p>"
            "<p>Offline local metadata reading, feature extraction and mood/genre prediction.</p>",
        )
