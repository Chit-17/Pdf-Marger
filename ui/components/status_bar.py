"""Simple status bar wrapper."""

from __future__ import annotations

from PySide6.QtWidgets import QLabel, QStatusBar


class AppStatusBar(QStatusBar):
    """Status bar with a persistent message label."""

    def __init__(self, parent=None):
        super().__init__(parent)

        self._message_label = QLabel("Ready")
        self._message_label.setObjectName("status_label")
        self.addWidget(self._message_label, 1)

    @property
    def message_label(self) -> QLabel:
        return self._message_label

    def set_status(self, message: str) -> None:
        self._message_label.setText(message)
        super().showMessage(message, 0)
