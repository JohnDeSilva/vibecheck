"""Worker for copying files to the library and inserting database records."""

import shutil
from pathlib import Path

from loguru import logger
from PySide6.QtCore import QObject, Signal

import vibecheck.session as db_session
from vibecheck.models.audio_file import AudioFile
from vibecheck.models.repositories import AudioFileRepository


class ImporterWorker(QObject):
    """Worker object to copy new audio files into library and insert database records."""

    # Qt signals
    progressUpdated = Signal(int, int)  # current, total
    fileImported = Signal(int)  # audio_file_id
    fileSkipped = Signal(str, str)  # file_path_str, reason
    importComplete = Signal(list)  # list of imported AudioFile IDs
    importFailed = Signal(str)

    def __init__(
        self, files_to_import: list[Path], library_root: Path, import_type: str = "music"
    ) -> None:
        """Initialize the importer worker.

        Args:
            files_to_import: List of absolute source file paths.
            library_root: Absolute path to the library root folder.
            import_type: Type of the imported files ("music" or "sfx").
        """
        super().__init__()
        self.files_to_import = files_to_import
        self.library_root = library_root
        self.import_type = import_type
        self._is_cancelled = False

    def cancel(self) -> None:
        """Flag the import for cancellation."""
        self._is_cancelled = True

    def run(self) -> None:
        """Execute the file copying and database insertion."""
        logger.info(
            "Starting import of {} files of type '{}' into {}",
            len(self.files_to_import),
            self.import_type,
            self.library_root,
        )
        dest_dir = self.library_root
        if self.import_type == "sfx":
            dest_dir = self.library_root / "sfx"
        dest_dir.mkdir(parents=True, exist_ok=True)

        imported_ids: list[int] = []
        total_files = len(self.files_to_import)

        try:
            from vibecheck.workers.scanner import compute_sha256

            with db_session.get_session() as session:
                repository = AudioFileRepository(session)

                for index, src_path in enumerate(self.files_to_import):
                    if self._is_cancelled:
                        logger.info("Import cancelled by user")
                        return

                    if not src_path.exists():
                        self.fileSkipped.emit(str(src_path), "File does not exist")
                        self.progressUpdated.emit(index + 1, total_files)
                        continue

                    try:
                        checksum = compute_sha256(src_path)
                        size_bytes = src_path.stat().st_size
                        suffix = src_path.suffix.lower()

                        # 1. Deduplication by SHA-256
                        existing = repository.get_by_checksum(checksum)
                        if existing is not None:
                            logger.info("Skipping duplicate checksum file: {}", src_path)
                            self.fileSkipped.emit(
                                str(src_path), "Duplicate file (checksum already exists)"
                            )
                            self.progressUpdated.emit(index + 1, total_files)
                            continue

                        # 2. Determine target filename (preserve name, resolve conflicts)
                        filename = src_path.name
                        dest_path = dest_dir / filename

                        # Resolve name conflict by appending suffix if file exists
                        counter = 1
                        while dest_path.exists():
                            stem = src_path.stem
                            dest_path = dest_dir / f"{stem}_{counter}{suffix}"
                            counter += 1

                        # 3. Copy file to destination
                        logger.debug("Copying {} to {}", src_path, dest_path)
                        shutil.copy2(src_path, dest_path)

                        # 4. Insert database record (path is relative to library root)
                        relative_path = dest_path.relative_to(self.library_root)
                        audio_file = AudioFile(
                            path=relative_path.as_posix(),
                            original_name=src_path.name,
                            format=suffix.lstrip("."),
                            checksum=checksum,
                            size_bytes=size_bytes,
                            duration_seconds=0.0,  # Updated during analysis phase
                            type=self.import_type,
                        )
                        repository.add(audio_file)
                        session.commit()

                        imported_ids.append(audio_file.id)
                        self.fileImported.emit(audio_file.id)

                    except Exception as file_error:
                        logger.error("Failed to import file: {}. Error: {}", src_path, file_error)
                        self.fileSkipped.emit(str(src_path), f"Error: {file_error}")
                        session.rollback()

                    self.progressUpdated.emit(index + 1, total_files)

            self.importComplete.emit(imported_ids)
            logger.info("Import completed. Successfully imported {} files.", len(imported_ids))

        except Exception as exception:
            logger.error("Import process failed: {}", exception)
            self.importFailed.emit(str(exception))
