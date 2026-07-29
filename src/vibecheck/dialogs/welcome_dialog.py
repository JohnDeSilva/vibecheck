"""Welcome dialog for creating or opening audio libraries."""

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)


class WelcomeDialog(QDialog):
    """Dialog showing startup options to open or create a library."""

    def __init__(self) -> None:
        """Initialize the WelcomeDialog UI."""
        super().__init__()
        self.setWindowTitle("Welcome to Vibecheck")
        self.setMinimumWidth(450)

        self.library_path: Path | None = None
        self.library_type: str | None = None  # "music" or "sfx"

        self._setup_ui()

    def _setup_ui(self) -> None:
        """Create welcome dialog layout and form elements."""
        layout = QVBoxLayout(self)

        title = QLabel("<h2>Vibecheck Audio Organizer</h2>")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)

        description = QLabel(
            "Manage background music and sound effects libraries for video editors.<br>"
            "Please select a library folder or create a new one."
        )
        description.setAlignment(Qt.AlignmentFlag.AlignCenter)
        description.setWordWrap(True)
        layout.addWidget(description)

        layout.addSpacing(20)

        # Buttons for primary actions
        buttons_layout = QHBoxLayout()
        self.open_button = QPushButton("Open Existing Library")
        self.open_button.clicked.connect(self._on_open_existing)
        buttons_layout.addWidget(self.open_button)

        layout.addLayout(buttons_layout)

        layout.addSpacing(15)
        layout.addWidget(
            QLabel("<b>— OR Create a New Library —</b>"), alignment=Qt.AlignmentFlag.AlignCenter
        )
        layout.addSpacing(10)

        # Form for creating a new library
        form_layout = QVBoxLayout()

        # Folder selection
        folder_layout = QHBoxLayout()
        self.folder_input = QLineEdit()
        self.folder_input.setPlaceholderText("Select empty library folder...")
        self.folder_input.setReadOnly(True)
        folder_layout.addWidget(self.folder_input)

        self.browse_button = QPushButton("Browse...")
        self.browse_button.clicked.connect(self._on_browse_folder)
        folder_layout.addWidget(self.browse_button)
        form_layout.addLayout(folder_layout)

        self.create_button = QPushButton("Create New Library")
        self.create_button.clicked.connect(self._on_create_new)
        form_layout.addWidget(self.create_button)

        layout.addLayout(form_layout)

    def _on_browse_folder(self) -> None:
        """Trigger native dialog to browse for directory."""
        folder = QFileDialog.getExistingDirectory(self, "Select Library Directory")
        if folder:
            self.folder_input.setText(folder)

    def _on_open_existing(self) -> None:
        """Select folder representing an existing library."""
        folder = QFileDialog.getExistingDirectory(self, "Select Existing Library Directory")
        if not folder:
            return

        db_path = Path(folder) / ".config" / "catalog.db"
        if not db_path.exists():
            QMessageBox.critical(
                self,
                "Error",
                "Selected folder does not contain a '.config/catalog.db' file.\n"
                "Please choose a valid library folder or create a new one.",
            )
            return

        self.library_path = Path(folder)
        self.accept()

    def _on_create_new(self) -> None:
        """Select a folder and initialize a brand-new library catalog."""
        folder_str = self.folder_input.text()
        if not folder_str:
            QMessageBox.warning(self, "Warning", "Please select a library folder first.")
            return

        folder = Path(folder_str)
        db_path = folder / ".config" / "catalog.db"
        if db_path.exists():
            QMessageBox.critical(
                self,
                "Error",
                "Selected folder already contains a '.config/catalog.db' file.\n"
                "Use 'Open Existing Library' instead.",
            )
            return

        self.library_path = folder
        self.library_type = "unified"
        self.accept()
