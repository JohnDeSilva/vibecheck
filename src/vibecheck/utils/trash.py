"""Send2Trash wrapper for Vibecheck."""

from pathlib import Path

from loguru import logger
from send2trash import send2trash


def move_to_trash(file_path: Path) -> bool:
    """Move a file or directory to the system trash.

    Args:
        file_path: Absolute path to the file/directory.

    Returns:
        True if successful, False otherwise.
    """
    try:
        logger.info("Moving file to system trash: {}", file_path)
        if not file_path.exists():
            logger.warning("File does not exist, skipping trash: {}", file_path)
            return False

        send2trash(str(file_path.resolve()))
        return True
    except Exception as exception:
        logger.error("Failed to move file to trash: {}. Error: {}", file_path, exception)
        return False
