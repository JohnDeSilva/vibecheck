"""Logger configuration for Vibecheck using loguru."""

import sys
from pathlib import Path

from loguru import logger

from vibecheck.utils.paths import get_app_data_directory

_library_log_handler_id: int | None = None


def configure_logger() -> None:
    """Configure loguru logging format, levels, and file sink."""
    logger.remove()

    # Console output (stdout) for INFO and above
    logger.add(
        sys.stdout,
        format=(
            "<green>{time:YYYY-MM-DD HH:mm:ss}</green> | "
            "<level>{level: <8}</level> | "
            "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> - "
            "<level>{message}</level>"
        ),
        level="INFO",
    )

    # File output for DEBUG and above inside ~/.vibecheck/logs/
    log_directory = get_app_data_directory() / "logs"
    log_directory.mkdir(parents=True, exist_ok=True)
    log_file = log_directory / "vibecheck.log"

    logger.add(
        log_file,
        format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {name}:{function}:{line} - {message}",
        level="DEBUG",
        rotation="10 MB",
        retention="5 days",
    )


def configure_library_logger(library_root: Path) -> None:
    """Configure loguru to write logs to the active library's .config/logs/ directory."""
    global _library_log_handler_id

    # Remove existing library log handler if any
    if _library_log_handler_id is not None:
        logger.remove(_library_log_handler_id)
        _library_log_handler_id = None

    log_directory = library_root / ".config" / "logs"
    log_directory.mkdir(parents=True, exist_ok=True)
    log_file = log_directory / "vibecheck.log"

    _library_log_handler_id = logger.add(
        log_file,
        format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {name}:{function}:{line} - {message}",
        level="DEBUG",
        rotation="10 MB",
        retention="5 days",
    )
    logger.info("Redirected library logs to {}", log_file)
