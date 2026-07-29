"""Worker to manage music audio analysis using QThreadPool and QRunnable."""

import multiprocessing
import threading
from datetime import datetime
from pathlib import Path

from loguru import logger
from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal

import vibecheck.session as db_session
from vibecheck.analyzers.features import (
    compute_danceability,
    compute_energy,
    estimate_key,
    extract_tempo_and_beat,
    load_audio_safely,
)
from vibecheck.analyzers.metadata import read_metadata
from vibecheck.analyzers.music_classifier import MusicClassifier
from vibecheck.models.analysis_result import AnalysisResult
from vibecheck.models.audio_file import AudioFile
from vibecheck.models.metadata_tag import MetadataTag


class AnalysisSignals(QObject):
    """Signals for reporting progress of asynchronous runnable tasks."""

    finished = Signal(int)  # file_id
    failed = Signal(int, str)  # file_id, error_msg


class MusicAnalysisRunnable(QRunnable):
    """Runnable task to analyze a single music file in a thread pool."""

    def __init__(
        self,
        file_id: int,
        library_root: Path,
        model_dir: Path | None,
        stop_event: threading.Event,
    ) -> None:
        """Initialize the runnable task.

        Args:
            file_id: The primary key ID of the AudioFile.
            library_root: Path to the library folder.
            model_dir: Path to the Essentia pre-trained models, or None to use default.
            stop_event: Event that signals when the app is shutting down.
        """
        super().__init__()
        self.file_id = file_id
        self.library_root = library_root
        self.model_dir = model_dir
        self._stop_event = stop_event
        self.signals = AnalysisSignals()

    def run(self) -> None:
        """Perform music analysis steps."""
        if self._stop_event.is_set():
            return
        logger.info("Analyzing music file ID: {}", self.file_id)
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

                # Create or update MetadataTag record
                tag_record = session.get(MetadataTag, self.file_id)
                if tag_record is None:
                    tag_record = MetadataTag(file_id=self.file_id)
                    session.add(tag_record)

                tag_record.title = meta.title or audio_file.original_name
                tag_record.artist = meta.artist
                tag_record.album = meta.album
                tag_record.genre = meta.genre
                tag_record.mood = meta.mood
                tag_record.year = meta.year
                tag_record.track_number = meta.track_number
                tag_record.bitrate = meta.bitrate
                tag_record.sample_rate = meta.sample_rate
                tag_record.channels = meta.channels

                # Update status to metadata_done
                audio_file.status = "metadata_done"
                session.commit()

                # 2. Extract audio features and classify
                y, sr = load_audio_safely(abs_path)
                tempo = extract_tempo_and_beat(y, sr)
                key = estimate_key(y, sr)
                energy = compute_energy(y)
                dance = compute_danceability(y, sr)

                classifier = MusicClassifier(self.model_dir)
                predicted_genre, genre_conf, predicted_mood, mood_conf = (
                    classifier.predict_genre_and_mood(abs_path)
                )

                # Create or update AnalysisResult record
                analysis_record = session.get(AnalysisResult, self.file_id)
                if analysis_record is None:
                    analysis_record = AnalysisResult(file_id=self.file_id)
                    session.add(analysis_record)

                analysis_record.tempo = tempo
                analysis_record.key = key
                analysis_record.energy = energy
                analysis_record.danceability = dance
                analysis_record.predicted_genre = predicted_genre
                analysis_record.genre_confidence = genre_conf
                analysis_record.predicted_mood = predicted_mood
                analysis_record.mood_confidence = mood_conf
                analysis_record.analyzed_at = datetime.utcnow()

                # Complete status
                audio_file.status = "analysis_done"
                session.commit()

            self.signals.finished.emit(self.file_id)
            logger.info("Successfully analyzed music file ID: {}", self.file_id)

        except Exception as exception:
            logger.error("Failed to analyze music file ID: {}. Error: {}", self.file_id, exception)
            try:
                with db_session.get_session() as session:
                    audio_file = session.get(AudioFile, self.file_id)
                    if audio_file:
                        audio_file.status = "error"
                        audio_file.error_message = str(exception)
                        session.commit()
            except Exception as rollback_err:
                logger.error(
                    "Failed to write error status for ID: {}. Error: {}",
                    self.file_id,
                    rollback_err,
                )

            self.signals.failed.emit(self.file_id, str(exception))


class MusicAnalyzer(QObject):
    """Manager to schedule music analysis tasks using QThreadPool."""

    progressUpdated = Signal(int, int)  # current, total
    analysisComplete = Signal(int)  # file_id
    analysisError = Signal(int, str)  # file_id, error_msg
    batchFinished = Signal()

    def __init__(self, library_root: Path, model_dir: Path | None) -> None:
        """Initialize the analyzer manager.

        Args:
            library_root: Absolute path to the library root folder.
            model_dir: Path to the essentia models folder, or None to use default.
        """
        super().__init__()
        self.library_root = library_root
        self.model_dir = model_dir
        self._stop_event = threading.Event()
        self._thread_pool = QThreadPool()
        cores = max(1, multiprocessing.cpu_count() - 1)
        self._thread_pool.setMaxThreadCount(cores)

        self._total_tasks = 0
        self._completed_tasks = 0

    def cancel(self) -> None:
        """Cancel all pending and running analysis tasks."""
        logger.info("Cancelling music analyzer...")
        self._stop_event.set()
        self._thread_pool.clear()
        self._thread_pool.waitForDone()

    def analyze_files(self, file_ids: list[int]) -> None:
        """Schedule music analysis for the given list of AudioFile IDs.

        Args:
            file_ids: List of database AudioFile IDs.
        """
        self._total_tasks = len(file_ids)
        self._completed_tasks = 0

        if self._total_tasks == 0:
            self.batchFinished.emit()
            return

        for file_id in file_ids:
            runnable = MusicAnalysisRunnable(
                file_id, self.library_root, self.model_dir, self._stop_event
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
