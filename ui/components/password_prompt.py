"""Reusable password prompt shared by preview and merge workflows."""

from __future__ import annotations

from typing import Optional

from PySide6.QtWidgets import QInputDialog, QLineEdit, QWidget


def prompt_pdf_password(
    parent: Optional[QWidget],
    file_name: str,
    error_message: Optional[str] = None
) -> tuple[str, bool]:
    """Prompt the user for a PDF password.

    Returns a ``(password, accepted)`` tuple. Passwords are never stored by
    this helper and are never logged.
    """

    prompt = f"Enter password for {file_name}:"

    if error_message:
        prompt = f"{error_message}\n\n{prompt}"

    return QInputDialog.getText(
        parent,
        "Password Protected PDF",
        prompt,
        QLineEdit.EchoMode.Password
    )
