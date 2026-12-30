"""Non-blocking in-app notification widget."""

from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget
)


class NotificationWidget(QFrame):
    """A compact, dismissible notification banner."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)

        self.setObjectName("notification_frame")
        self.setProperty("kind", "info")
        self.setVisible(False)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 10, 10, 10)
        layout.setSpacing(10)

        text_layout = QVBoxLayout()
        text_layout.setContentsMargins(0, 0, 0, 0)
        text_layout.setSpacing(2)

        self._title = QLabel("Info")
        self._title.setObjectName("notification_title")

        self._message = QLabel("")
        self._message.setObjectName("notification_message")
        self._message.setWordWrap(True)
        self._message.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )

        text_layout.addWidget(self._title)
        text_layout.addWidget(self._message)

        self._close_button = QPushButton("Dismiss")
        self._close_button.setObjectName("ghost_button")
        self._close_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self._close_button.clicked.connect(self.hide_notification)

        layout.addLayout(text_layout, 1)
        layout.addWidget(
            self._close_button,
            0,
            Qt.AlignmentFlag.AlignTop
        )

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide_notification)

        self._last_key: tuple[str, str] | None = None

    def show_message(
        self,
        kind: str,
        title: str,
        message: str,
        timeout_ms: int | None = 4000
    ) -> None:
        key = (kind, message)
        self._last_key = key

        self.setProperty("kind", kind)
        self._title.setText(title)
        self._message.setText(message)

        # Refresh style for dynamic property changes.
        self.style().unpolish(self)
        self.style().polish(self)
        self._title.style().unpolish(self._title)
        self._title.style().polish(self._title)
        self._message.style().unpolish(self._message)
        self._message.style().polish(self._message)

        self.setVisible(True)

        self._timer.stop()
        if timeout_ms is not None and timeout_ms > 0:
            self._timer.start(timeout_ms)

    def hide_notification(self) -> None:
        self._timer.stop()
        self.setVisible(False)

    @property
    def last_key(self) -> tuple[str, str] | None:
        return self._last_key
