"""Settings dialog for configuring paths and categories."""

import tomllib

from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
)

from vibecheck.utils.paths import get_app_data_directory


class SettingsDialog(QDialog):
    """Dialog allowing users to customize app settings and categories."""

    def __init__(self) -> None:
        """Initialize the SettingsDialog UI."""
        super().__init__()
        self.setWindowTitle("Settings")
        self.setMinimumWidth(500)

        self._setup_ui()

    def _setup_ui(self) -> None:
        """Construct the settings form layout."""
        layout = QVBoxLayout(self)

        form_layout = QFormLayout()

        # Data directory path
        self.path_input = QLineEdit()
        import vibecheck.session as db_session

        lib_root = db_session.get_library_root()
        if lib_root is not None:
            self.path_input.setText(str(lib_root / ".config"))
        else:
            self.path_input.setText(str(get_app_data_directory()))
        self.path_input.setReadOnly(True)
        form_layout.addRow("App Data Directory:", self.path_input)

        # Release channel for updates
        self.channel_combo = QComboBox()
        self.channel_combo.addItems(["Stable", "Beta", "Release Candidate (RC)"])
        form_layout.addRow("Update Channel:", self.channel_combo)

        layout.addLayout(form_layout)

        layout.addSpacing(10)
        layout.addWidget(QLabel("<b>SFX Category Taxonomy (TOML format):</b>"))

        # Category list edit
        self.categories_text = QTextEdit()
        self._load_categories_text()
        layout.addWidget(self.categories_text)

        # Buttons
        buttons_layout = QHBoxLayout()
        self.save_button = QPushButton("Save Settings")
        self.save_button.clicked.connect(self._on_save)
        buttons_layout.addWidget(self.save_button)

        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.clicked.connect(self.reject)
        buttons_layout.addWidget(self.cancel_button)

        layout.addLayout(buttons_layout)

    def _load_categories_text(self) -> None:
        """Load categories config from TOML file or fallback to default list representation."""
        from vibecheck.utils.categories import get_categories_filepath

        path = get_categories_filepath()
        if path.exists():
            self.categories_text.setText(path.read_text(encoding="utf-8"))
        else:
            lines = []
            from vibecheck.utils.categories import DEFAULT_CATEGORIES

            for category, subcategories in DEFAULT_CATEGORIES.items():
                lines.append(f"[{category}]")
                subcategories_string = ", ".join(f'"{sub}"' for sub in subcategories)
                lines.append(f"subcategories = [{subcategories_string}]")
                lines.append("")
            self.categories_text.setText("\n".join(lines))

    def _on_save(self) -> None:
        """Parse categories TOML to ensure validity before saving changes."""
        from vibecheck.utils.categories import get_categories_filepath

        path = get_categories_filepath()
        text = self.categories_text.toPlainText().strip()

        try:
            tomllib.loads(text)
        except Exception as exception:
            QMessageBox.critical(
                self,
                "TOML Parse Error",
                f"The categories list is not valid TOML:\n{exception}",
            )
            return

        try:
            path.write_text(text, encoding="utf-8")
            self.accept()
        except Exception as exception:
            QMessageBox.critical(self, "Error", f"Failed to save settings: {exception}")
