"""Notification helper service.

Keeps notification display logic out of MainWindow and prevents duplicate
messages for the same event.
"""

from __future__ import annotations

from typing import Optional

from ui.components.notification_widget import NotificationWidget


class NotificationService:
    """Display typed notifications through a NotificationWidget."""

    def __init__(self, widget: NotificationWidget):
        self._widget = widget
        self._last_key: tuple[str, str] | None = None

    def _show(
        self,
        kind: str,
        title: str,
        message: str,
        timeout_ms: Optional[int]
    ) -> None:
        key = (kind, message)
        if key == self._last_key and self._widget.isVisible():
            return

        self._last_key = key
        self._widget.show_message(
            kind=kind,
            title=title,
            message=message,
            timeout_ms=timeout_ms
        )

    def success(self, message: str, title: str = "Success") -> None:
        self._show("success", title, message, 4000)

    def error(self, message: str, title: str = "Error") -> None:
        self._show("error", title, message, 7000)

    def warning(self, message: str, title: str = "Warning") -> None:
        self._show("warning", title, message, 5000)

    def info(self, message: str, title: str = "Info") -> None:
        self._show("info", title, message, 3500)

    def clear(self) -> None:
        self._last_key = None
        self._widget.hide_notification()
