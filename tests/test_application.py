"""Tests for bootstrap paths, logging and the packaged self-test."""

from __future__ import annotations

import json
import logging
from pathlib import Path

import pytest

from app import application
from app.paths import (
    get_log_file,
    get_self_test_report_file,
    get_settings_file,
    get_user_data_directory,
)


def test_user_data_directory_honors_local_app_data(
    monkeypatch,
    tmp_path,
):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))

    directory = get_user_data_directory()

    assert directory == tmp_path / "PDFMerger"
    assert directory.is_dir()
    assert get_log_file() == directory / "pdf_merger.log"
    assert get_settings_file() == directory / "settings.ini"
    assert get_self_test_report_file() == (
        directory / "self_test_result.json"
    )


def test_configure_logging_writes_to_user_directory(
    monkeypatch,
    tmp_path,
):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))

    root = logging.getLogger()
    previous_handlers = list(root.handlers)
    previous_level = root.level

    try:
        log_path = application.configure_logging()

        logging.getLogger("test_bootstrap").info(
            "packaged logging check"
        )

        assert log_path == tmp_path / "PDFMerger" / "pdf_merger.log"
        assert log_path.is_file()
        assert "packaged logging check" in log_path.read_text(
            encoding="utf-8"
        )
    finally:
        for handler in list(root.handlers):
            if handler not in previous_handlers:
                handler.close()
                root.removeHandler(handler)

        root.handlers[:] = previous_handlers
        root.setLevel(previous_level)


@pytest.mark.gui
def test_self_test_passes_with_bundled_dependencies(qapp, tmp_path):
    report_file = tmp_path / "report.json"
    work_directory = tmp_path / "work"

    exit_code = application.run_self_test(
        qapp,
        report_file=report_file,
        work_directory=work_directory,
    )

    assert exit_code == 0

    report = json.loads(report_file.read_text(encoding="utf-8"))

    assert report["ok"] is True
    assert report["checks"]
    assert all(check["ok"] for check in report["checks"])

    names = {check["name"] for check in report["checks"]}

    assert "merge_completed" in names
    assert "encrypted_pdf_handling" in names
    assert "output_integrity" in names
    assert "pymupdf_rendering" in names
    assert "preview_rendering" in names
    assert "no_overwrite" in names
    assert "theme_dark" in names
    assert "settings_persistence" in names


def test_self_test_report_path_is_writable(monkeypatch, tmp_path):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))

    report_path = get_self_test_report_file()

    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text('{"ok": true}\n', encoding="utf-8")

    assert report_path.is_file()
    assert Path(report_path).read_text(encoding="utf-8").startswith(
        '{"ok"'
    )
