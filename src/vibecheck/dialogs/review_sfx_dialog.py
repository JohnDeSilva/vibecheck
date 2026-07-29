"""Dialog for reviewing and confirming sound effects category predictions."""

from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
)

from vibecheck.utils.categories import load_sfx_categories


class ReviewSfxDialog(QDialog):
    """Dialog where users confirm or change the predicted SFX category."""

    def __init__(
        self,
        filename: str,
        predicted_category: str,
        confidence: float,
        alt_categories: str,
    ) -> None:
        """Initialize the ReviewSfxDialog UI.

        Args:
            filename: Name of the SFX audio file.
            predicted_category: Category predicted by classifiers.
            confidence: Confidence score of the prediction.
            alt_categories: String describing alternative category matches.
        """
        super().__init__()
        self.setWindowTitle(f"Review SFX Category: {filename}")
        self.setMinimumWidth(400)

        self.selected_category = predicted_category

        self._setup_ui(predicted_category, confidence, alt_categories)

    def _setup_ui(self, pred: str, conf: float, alts: str) -> None:
        """Create description labels and category confirmed drop-down."""
        layout = QVBoxLayout(self)

        form_layout = QFormLayout()

        # Display predictions
        pred_label = QLabel(f"<b>{pred}</b> (confidence: {int(conf * 100)}%)")
        form_layout.addRow("YAMNet Prediction:", pred_label)

        alts_label = QLabel(alts if alts else "None")
        alts_label.setWordWrap(True)
        form_layout.addRow("Alternative Matches:", alts_label)

        # Combo box to choose/confirm category
        self.category_combo = QComboBox()
        categories = sorted(list(load_sfx_categories().keys()))
        self.category_combo.addItems(categories)

        if pred in categories:
            self.category_combo.setCurrentText(pred)
        form_layout.addRow("Confirmed Category:", self.category_combo)

        layout.addLayout(form_layout)

        layout.addSpacing(15)

        # Buttons
        buttons_layout = QHBoxLayout()
        self.confirm_button = QPushButton("Confirm Category")
        self.confirm_button.clicked.connect(self._on_confirm)
        self.confirm_button.setDefault(True)
        buttons_layout.addWidget(self.confirm_button)

        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.clicked.connect(self.reject)
        buttons_layout.addWidget(self.cancel_button)

        layout.addLayout(buttons_layout)

    def _on_confirm(self) -> None:
        """Assign the confirmed category and accept."""
        self.selected_category = self.category_combo.currentText()
        self.accept()
