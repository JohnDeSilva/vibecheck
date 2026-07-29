"""Application entry point and bootstrap."""

import sys
from pathlib import Path

from loguru import logger
from PySide6.QtWidgets import QApplication

from vibecheck.app import MainWindow
from vibecheck.utils.logger import configure_logger


def main() -> int:
    """Initialize and run the Vibecheck application.

    Returns:
        Exit status code from the QApplication execution.
    """
    # 1. Configure logging
    configure_logger()
    logger.info("Starting Vibecheck application...")

    # 2. Setup QApplication
    app = QApplication(sys.argv)
    app.setApplicationName("Vibecheck")
    app.setApplicationVersion("0.1.0")

    # 3. Check CLI arguments for library path
    library_path: Path | None = None
    if len(sys.argv) > 1:
        arg_path = Path(sys.argv[1])
        if arg_path.exists() and arg_path.is_dir():
            library_path = arg_path.resolve()
            logger.info("Library path provided via command line: {}", library_path)

    # 4. Instantiate and show main window
    window = MainWindow(library_path)
    window.show()

    # 5. Run Qt event loop
    return int(app.exec())
