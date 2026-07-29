"""Worker to manage sound effects audio analysis using QThreadPool and QRunnable."""

import multiprocessing
import threading
from datetime import datetime
from pathlib import Path

from loguru import logger
from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal

import vibecheck.session as db_session
from vibecheck.analyzers.metadata import read_metadata
from vibecheck.analyzers.sfx_classifier import SfxClassifier
from vibecheck.models.audio_file import AudioFile
from vibecheck.models.sfx_analysis import SfxAnalysis
from vibecheck.models.sfx_metadata import SfxMetadata


class SfxAnalysisSignals(QObject):
    """Signals for reporting progress of asynchronous SFX runnable tasks."""

    finished = Signal(int)  # file_id
    failed = Signal(int, str)  # file_id, error_msg


class SfxAnalysisRunnable(QRunnable):
    """Runnable task to analyze a single SFX file in a thread pool."""

    def __init__(
        self, file_id: int, library_root: Path, model_path: Path, stop_event: threading.Event
    ) -> None:
        """Initialize the runnable task.

        Args:
            file_id: The primary key ID of the AudioFile.
            library_root: Path to the library folder.
            model_path: Path to the YAMNet ONNX model file.
            stop_event: Event that signals when the app is shutting down.
        """
        super().__init__()
        self.file_id = file_id
        self.library_root = library_root
        self.model_path = model_path
        self._stop_event = stop_event
        self.signals = SfxAnalysisSignals()

    def run(self) -> None:
        """Perform sound effect analysis steps."""
        if self._stop_event.is_set():
            return
        logger.info("Analyzing SFX file ID: {}", self.file_id)
        try:
            with db_session.get_session() as session:
                audio_file = session.get(AudioFile, self.file_id)
                if audio_file is None:
                    self.signals.failed.emit(self.file_id, "File record not found in database")
                    return

                # Get absolute path of the file
                abs_path = self.library_root / audio_file.path

                # 1. Read metadata tags
                meta = read_metadata(abs_path)

                # Update audio file basic features
                if meta.duration_seconds is not None:
                    audio_file.duration_seconds = meta.duration_seconds

                # Create or update SfxMetadata record
                metadata_record = session.get(SfxMetadata, self.file_id)
                if metadata_record is None:
                    metadata_record = SfxMetadata(file_id=self.file_id)
                    session.add(metadata_record)

                metadata_record.description = meta.title or audio_file.original_name
                metadata_record.source_library = meta.artist or audio_file.source_library
                metadata_record.original_tags = meta.genre  # Use genre as tags fallback

                # Update status to metadata_done
                audio_file.status = "metadata_done"
                session.commit()

                # 2. Extract SFX classification features and YAMNet predictions
                classifier = SfxClassifier(self.model_path)
                category, confidence, alt_cats, duration_cat, peak, loudness = (
                    classifier.classify_sfx(abs_path)
                )

                # Create or update SfxAnalysis record
                analysis_record = session.get(SfxAnalysis, self.file_id)
                if analysis_record is None:
                    analysis_record = SfxAnalysis(file_id=self.file_id)
                    session.add(analysis_record)

                analysis_record.predicted_category = category
                analysis_record.category_confidence = confidence
                analysis_record.alt_categories = alt_cats
                analysis_record.peak_level = peak
                analysis_record.loudness = loudness
                analysis_record.duration_category = duration_cat
                analysis_record.analyzed_at = datetime.utcnow()

                # SFX files require user review, so set status = 'needs_review'
                audio_file.status = "needs_review"
                session.commit()

            self.signals.finished.emit(self.file_id)
            logger.info("Successfully analyzed SFX file ID: {}", self.file_id)

        except Exception as exception:
            logger.error("Failed to analyze SFX file ID: {}. Error: {}", self.file_id, exception)
            try:
                with db_session.get_session() as session:
                    audio_file = session.get(AudioFile, self.file_id)
                    if audio_file:
                        audio_file.status = "error"
                        audio_file.error_message = str(exception)
                        session.commit()
            except Exception as rollback_err:
                logger.error(
                    "Failed to write error status for SFX ID: {}. Error: {}",
                    self.file_id,
                    rollback_err,
                )

            self.signals.failed.emit(self.file_id, str(exception))


class SfxAnalyzer(QObject):
    """Manager to schedule SFX analysis tasks using QThreadPool."""

    progressUpdated = Signal(int, int)  # current, total
    analysisComplete = Signal(int)  # file_id
    analysisError = Signal(int, str)  # file_id, error_msg
    batchFinished = Signal()

    def __init__(self, library_root: Path, model_path: Path) -> None:
        """Initialize the SFX analyzer manager.

        Args:
            library_root: Absolute path to the library root folder.
            model_path: Path to the YAMNet ONNX model file.
        """
        super().__init__()
        self.library_root = library_root
        self.model_path = model_path
        self._stop_event = threading.Event()
        self._thread_pool = QThreadPool()
        cores = max(1, multiprocessing.cpu_count() - 1)
        self._thread_pool.setMaxThreadCount(cores)

        self._total_tasks = 0
        self._completed_tasks = 0

    def cancel(self) -> None:
        """Cancel all pending and running SFX analysis tasks."""
        logger.info("Cancelling SFX analyzer...")
        self._stop_event.set()
        self._thread_pool.clear()
        self._thread_pool.waitForDone()

    def analyze_files(self, file_ids: list[int]) -> None:
        """Schedule SFX analysis for the given list of AudioFile IDs.

        Args:
            file_ids: List of database AudioFile IDs.
        """
        self._total_tasks = len(file_ids)
        self._completed_tasks = 0

        if self._total_tasks == 0:
            self.batchFinished.emit()
            return

        for file_id in file_ids:
            runnable = SfxAnalysisRunnable(
                file_id, self.library_root, self.model_path, self._stop_event
            )
            runnable.signals.finished.connect(self._on_task_finished)
            runnable.signals.failed.connect(self._on_task_failed)
            self._thread_pool.start(runnable)

    def _on_task_finished(self, file_id: int) -> None:
        self._completed_tasks += 1
        self.analysisComplete.emit(file_id)
        self.progressUpdated.emit(self._completed_tasks, self._total_tasks)
        if self._completed_tasks == self._total_tasks:
            self.batchFinished.emit()

    def _on_task_failed(self, file_id: int, error_msg: str) -> None:
        self._completed_tasks += 1
        self.analysisError.emit(file_id, error_msg)
        self.progressUpdated.emit(self._completed_tasks, self._total_tasks)
        if self._completed_tasks == self._total_tasks:
            self.batchFinished.emit()
