"""Worker for scanning directories and discovering audio files."""

import hashlib
from pathlib import Path
from typing import Final

from loguru import logger
from PySide6.QtCore import QObject, Signal

SUPPORTED_FORMATS: Final[set[str]] = {
    ".mp3",
    ".wav",
    ".aif",
    ".aiff",
    ".flac",
    ".aac",
    ".m4a",
    ".mp4",
}


def compute_sha256(file_path: Path) -> str:
    """Compute the SHA-256 checksum of a file chunk-by-chunk.

    Args:
        file_path: Absolute path to the file.

    Returns:
        Hexadecimal SHA-256 checksum string.
    """
    sha256 = hashlib.sha256()
    with open(file_path, "rb") as file:
        while chunk := file.read(65536):
            sha256.update(chunk)
    return sha256.hexdigest()


class ScannerWorker(QObject):
    """Worker object to recursively scan a directory for supported audio files."""

    # Qt signals
    progressUpdated = Signal(int, int)  # current, total
    fileDiscovered = Signal(str, str, int, str)  # file_path_str, sha256_checksum, size_bytes, type
    scanComplete = Signal(list)  # list of tuples (file_path, checksum, size_bytes, type)
    scanFailed = Signal(str)

    def __init__(self, directory_path: Path) -> None:
        """Initialize the scanner worker with the directory path.

        Args:
            directory_path: Directory path to scan recursively.
        """
        super().__init__()
        self.directory_path = directory_path
        self._is_cancelled = False

    def cancel(self) -> None:
        """Flag the scan for cancellation."""
        self._is_cancelled = True

        # Convert type parameter from List to list for PEP 585 compliance in typing signature

    def run(self) -> None:
        """Execute the recursive directory scan."""
        logger.info("Starting scan of directory: {}", self.directory_path)
        if not self.directory_path.exists() or not self.directory_path.is_dir():
            self.scanFailed.emit(
                f"Directory does not exist or is not a directory: {self.directory_path}"
            )
            return

        try:
            # 1. Discover all matching files
            matching_files: list[Path] = []
            for path in self.directory_path.rglob("*"):
                if self._is_cancelled:
                    logger.info("Scan cancelled during discovery phase")
                    return
                if path.is_file() and path.suffix.lower() in SUPPORTED_FORMATS:
                    matching_files.append(path)

            total_files = len(matching_files)
            logger.info("Discovered {} candidate audio files. Computing checksums...", total_files)

            discovered: list[tuple[Path, str, int, str]] = []
            for index, file_path in enumerate(matching_files):
                if self._is_cancelled:
                    logger.info("Scan cancelled during checksum computing phase")
                    return

                try:
                    checksum = compute_sha256(file_path)
                    size = file_path.stat().st_size
                    relative_parts = file_path.relative_to(self.directory_path).parts
                    audio_type = "sfx" if "sfx" in relative_parts else "music"
                    discovered.append((file_path, checksum, size, audio_type))
                    self.fileDiscovered.emit(str(file_path), checksum, size, audio_type)
                except Exception as file_error:
                    logger.warning(
                        "Failed to process file during scan: {}. Error: {}", file_path, file_error
                    )

                self.progressUpdated.emit(index + 1, total_files)

            self.scanComplete.emit(discovered)
            logger.info("Scan completed successfully. Discovered: {} files", len(discovered))

        except Exception as exception:
            logger.error("Scan failed: {}", exception)
            self.scanFailed.emit(str(exception))
