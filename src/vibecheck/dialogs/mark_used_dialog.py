"""Dialog for marking an audio file as used in a project."""

from PySide6.QtWidgets import (
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
)


class MarkUsedDialog(QDialog):
    """Dialog requesting details when marking a file as used in a project."""

    def __init__(self, original_filename: str) -> None:
        """Initialize the MarkUsedDialog UI with original filename.

        Args:
            original_filename: The filename displayed in the dialog title.
        """
        super().__init__()
        self.setWindowTitle(f"Mark as Used: {original_filename}")
        self.setMinimumWidth(400)

        self._setup_ui()

    def _setup_ui(self) -> None:
        """Construct the dialog layout and inputs."""
        layout = QVBoxLayout(self)

        form_layout = QFormLayout()

        self.project_input = QLineEdit()
        self.project_input.setPlaceholderText("e.g. Promo Video 2026")
        form_layout.addRow("Project Name *:", self.project_input)

        self.role_input = QLineEdit()
        self.role_input.setPlaceholderText("e.g. background music, sting, transition")
        form_layout.addRow("Usage Role:", self.role_input)

        self.notes_input = QTextEdit()
        self.notes_input.setPlaceholderText("Optional notes...")
        self.notes_input.setMaximumHeight(100)
        form_layout.addRow("Notes:", self.notes_input)

        layout.addLayout(form_layout)

        # OK / Cancel buttons
        buttons_layout = QHBoxLayout()
        self.ok_button = QPushButton("Mark as Used")
        self.ok_button.clicked.connect(self._on_ok)
        self.ok_button.setDefault(True)
        buttons_layout.addWidget(self.ok_button)

        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.clicked.connect(self.reject)
        buttons_layout.addWidget(self.cancel_button)

        layout.addLayout(buttons_layout)

    def _on_ok(self) -> None:
        """Verify project input is not empty before accepting."""
        if not self.project_input.text().strip():
            self.project_input.setStyleSheet("border: 1px solid red;")
            return
        self.accept()

    def get_data(self) -> tuple[str, str, str]:
        """Return the collected project, role, and notes.

        Returns:
            Tuple of (project, role, notes).
        """
        return (
            self.project_input.text().strip(),
            self.role_input.text().strip(),
            self.notes_input.toPlainText().strip(),
        )
