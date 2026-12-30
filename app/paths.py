"""Writable per-user application paths.

The packaged application must never depend on writing inside its installation
directory. Logs, settings and test artifacts therefore live under
``%LOCALAPPDATA%\\PDFMerger`` on Windows (or a dot-directory in the user's
home folder when ``LOCALAPPDATA`` is unavailable).
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

from app.config import (
    APP_DATA_DIRECTORY,
    LOG_FILE_NAME,
    SETTINGS_FILE_NAME,
)


def get_user_data_directory() -> Path:
    """Return a writable directory for logs, settings and diagnostics."""

    candidates: list[Path] = []

    local_app_data = os.environ.get("LOCALAPPDATA")

    if local_app_data:
        candidates.append(Path(local_app_data) / APP_DATA_DIRECTORY)

    candidates.append(Path.home() / f".{APP_DATA_DIRECTORY.lower()}")
    candidates.append(Path(tempfile.gettempdir()) / APP_DATA_DIRECTORY)

    for candidate in candidates:
        try:
            candidate.mkdir(parents=True, exist_ok=True)
            return candidate
        except OSError:
            continue

    # This should only happen in severely restricted environments.
    return Path.cwd()


def get_log_file() -> Path:
    """Return the application log file path."""

    return get_user_data_directory() / LOG_FILE_NAME


def get_settings_file() -> Path:
    """Return the per-user INI settings file path."""

    return get_user_data_directory() / SETTINGS_FILE_NAME


def get_self_test_report_file() -> Path:
    """Return the path used by the packaged ``--self-test`` diagnostics."""

    return get_user_data_directory() / "self_test_result.json"
