"""Application toolbar for global actions."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton


class AppToolbar(QFrame):
    """Top toolbar with app identity and theme toggle."""

    theme_toggle_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)

        self.setObjectName("toolbar")

        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.setSpacing(10)

        self.title_label = QLabel("PDF Merger")
        self.title_label.setObjectName("section_title")

        self.subtitle_label = QLabel("Desktop workspace")
        self.subtitle_label.setObjectName("status_label")

        self.theme_button = QPushButton("Dark mode")
        self.theme_button.setObjectName("ghost_button")
        self.theme_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.theme_button.setToolTip(
            "Switch between light and dark themes."
        )
        self.theme_button.clicked.connect(
            self.theme_toggle_requested.emit
        )

        layout.addWidget(self.title_label)
        layout.addWidget(self.subtitle_label)
        layout.addStretch(1)
        layout.addWidget(self.theme_button)

    def set_theme_name(self, theme_name: str) -> None:
        if theme_name == "dark":
            self.theme_button.setText("Light mode")
        else:
            self.theme_button.setText("Dark mode")
