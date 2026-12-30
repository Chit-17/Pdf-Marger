"""Application bootstrap, logging and packaged-build diagnostics."""

from __future__ import annotations

import ctypes
import json
import logging
import os
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QSettings
from PySide6.QtGui import QFont, QIcon
from PySide6.QtWidgets import QApplication

from app.config import APP_NAME, APP_ORGANIZATION, APP_VERSION
from app.paths import (
    get_log_file,
    get_self_test_report_file,
    get_user_data_directory,
)
from app.theme_manager import ThemeError, ThemeManager
from ui.main_window import MainWindow
from utils.resource_path import resource_path

logger = logging.getLogger(__name__)

WINDOWS_APP_USER_MODEL_ID = "PDFMerger.Desktop.1"
SELF_TEST_ARGUMENT = "--self-test"


def configure_logging(log_path: Optional[str | Path] = None) -> Path:
    """Configure rotating file logging in a per-user writable directory."""

    path = Path(log_path) if log_path is not None else get_log_file()
    path.parent.mkdir(parents=True, exist_ok=True)

    handler = RotatingFileHandler(
        path,
        maxBytes=2 * 1024 * 1024,
        backupCount=3,
        encoding="utf-8",
    )

    logging.basicConfig(
        level=logging.INFO,
        format=(
            "%(asctime)s | "
            "%(levelname)s | "
            "%(name)s | "
            "%(message)s"
        ),
        handlers=[handler],
        force=True,
    )

    return path


def _set_windows_app_user_model_id() -> None:
    """Give the packaged application a stable Windows taskbar identity."""

    if sys.platform != "win32":
        return

    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            WINDOWS_APP_USER_MODEL_ID
        )
    except Exception:
        logger.debug(
            "Unable to set Windows AppUserModelID.",
            exc_info=True,
        )


def configure_application(app: QApplication) -> None:
    """Configure global application properties, identity and icon."""

    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)
    app.setOrganizationName(APP_ORGANIZATION)
    app.setOrganizationDomain("pdfmerger.local")
    app.setFont(QFont("Segoe UI", 10))

    _set_windows_app_user_model_id()

    icon_path = resource_path("assets/app.ico")

    if icon_path.is_file():
        app.setWindowIcon(QIcon(str(icon_path)))
    else:
        logger.warning(
            "Application icon not found: %s",
            icon_path,
        )


def _check(
    checks: list[dict],
    name: str,
    passed: bool,
    detail: str = "",
) -> bool:
    """Record one self-test check."""

    checks.append(
        {
            "name": name,
            "ok": bool(passed),
            "detail": detail,
        }
    )

    if passed:
        logger.info("Self-test check passed: %s (%s)", name, detail)
    else:
        logger.error("Self-test check failed: %s (%s)", name, detail)

    return bool(passed)


def run_self_test(
    app: QApplication,
    report_file: Optional[str | Path] = None,
    work_directory: Optional[str | Path] = None,
) -> int:
    """Exercise bundled dependencies without showing a window.

    The checks confirm that the frozen application can create and merge
    PDFs, verify output integrity, render pages with PyMuPDF, load both
    stylesheets and persist settings. A JSON report is written for
    clean-machine verification.

    Returns ``0`` when every check passes and ``1`` otherwise.
    """

    import tempfile

    from pypdf import PdfReader, PdfWriter

    from core.pdf_integrity import verify_pdf
    from core.pdf_merger import PDFMergerEngine
    from utils.exceptions import PDFOutputError

    checks: list[dict] = []
    previous_stylesheet = app.styleSheet()

    if work_directory is not None:
        workspace = Path(work_directory)
        workspace.mkdir(parents=True, exist_ok=True)
        temporary = None
    else:
        temporary = tempfile.TemporaryDirectory(
            prefix="pdfmerger_selftest_"
        )
        workspace = Path(temporary.name)

    try:
        input_a = workspace / "self_test_a.pdf"
        input_b = workspace / "self_test_b.pdf"
        output = workspace / "self_test_merged.pdf"
        self_test_password = "self-test-password"

        writer_a = PdfWriter()

        for _ in range(2):
            writer_a.add_blank_page(width=612, height=792)

        with input_a.open("wb") as file:
            writer_a.write(file)

        writer_a.close()

        writer_b = PdfWriter()

        for _ in range(3):
            writer_b.add_blank_page(width=612, height=792)

        writer_b.encrypt(self_test_password)

        with input_b.open("wb") as file:
            writer_b.write(file)

        writer_b.close()

        _check(
            checks,
            "pdf_fixtures_created",
            input_a.is_file() and input_b.is_file(),
            "two temporary PDFs",
        )

        encrypted_reader = PdfReader(str(input_b))
        encrypted_ok = encrypted_reader.is_encrypted
        decrypted_ok = False

        if encrypted_ok:
            decrypted_ok = bool(
                encrypted_reader.decrypt(self_test_password)
            )

        _check(
            checks,
            "encrypted_pdf_handling",
            encrypted_ok and decrypted_ok,
            "encrypted source opened with its password",
        )

        passwords = {
            str(input_b.resolve()): self_test_password,
        }

        engine = PDFMergerEngine()
        result = engine.merge(
            [str(input_a), str(input_b)],
            str(output),
            passwords,
        )

        _check(
            checks,
            "merge_completed",
            output.is_file(),
            f"{result.get('total_pages', 0)} pages",
        )

        integrity = verify_pdf(output, expected_pages=5)

        _check(
            checks,
            "output_integrity",
            integrity.valid,
            integrity.message,
        )

        reference = PdfReader(str(output), strict=True)

        _check(
            checks,
            "page_count",
            len(reference.pages) == 5,
            f"{len(reference.pages)} pages",
        )

        # Rendering validates the bundled PyMuPDF native library.
        import pymupdf

        document = pymupdf.open(str(output))

        try:
            pixmap = document.load_page(0).get_pixmap(dpi=36)
            rendered = pixmap.width > 0 and pixmap.height > 0
            pixmap = None
        finally:
            document.close()

        _check(
            checks,
            "pymupdf_rendering",
            rendered,
            f"PyMuPDF {getattr(pymupdf, '__version__', 'unknown')}",
        )

        # Exercise the same rendering service used by the preview panel,
        # including an encrypted input that requires a password.
        from services.preview_service import PDFPreviewService

        preview = PDFPreviewService()
        preview_info = preview.get_document_info(str(output))
        preview_page = preview.render_page(str(output), 0, zoom=0.5)
        preview_thumbnail = preview.render_thumbnail(
            str(input_b),
            0,
            password=self_test_password,
        )

        preview_ok = (
            preview_info.page_count == 5
            and not preview_page.isNull()
            and preview_page.width() > 0
            and preview_page.height() > 0
            and not preview_thumbnail.isNull()
            and 0 < preview_thumbnail.width() <= 120
            and 0 < preview_thumbnail.height() <= 160
        )

        _check(
            checks,
            "preview_rendering",
            preview_ok,
            (
                f"page {preview_page.width()}x{preview_page.height()}, "
                f"encrypted thumbnail "
                f"{preview_thumbnail.width()}x{preview_thumbnail.height()}"
            ),
        )

        # Confirm that an existing destination is never overwritten.
        existing = workspace / "self_test_existing.pdf"
        original_bytes = b"existing destination must not change"
        existing.write_bytes(original_bytes)

        overwrite_blocked = False

        try:
            engine.merge(
                [str(input_a)],
                str(existing),
                {},
            )
        except PDFOutputError:
            overwrite_blocked = True

        _check(
            checks,
            "no_overwrite",
            overwrite_blocked
            and existing.read_bytes() == original_bytes,
            "existing output preserved",
        )

        icon_path = resource_path("assets/app.ico")

        _check(
            checks,
            "application_icon",
            icon_path.is_file() and not QIcon(str(icon_path)).isNull(),
            str(icon_path),
        )

        for theme in ("light", "dark"):
            stylesheet = resource_path(
                f"ui/styles/{theme}.qss"
            )

            _check(
                checks,
                f"stylesheet_{theme}",
                stylesheet.is_file()
                and stylesheet.stat().st_size > 0,
                str(stylesheet),
            )

        settings_file = workspace / "self_test_settings.ini"
        theme_settings = QSettings(
            str(settings_file),
            QSettings.Format.IniFormat,
        )
        manager = ThemeManager(app, settings=theme_settings)

        for theme in ("light", "dark"):
            applied = manager.apply_theme(theme)
            _check(
                checks,
                f"theme_{theme}",
                applied == theme
                and bool(app.styleSheet()),
                f"{len(app.styleSheet())} characters",
            )

        reloaded = QSettings(
            str(settings_file),
            QSettings.Format.IniFormat,
        )

        saved_theme = reloaded.value(
            "appearance/theme",
            None,
            type=str,
        )

        _check(
            checks,
            "settings_persistence",
            saved_theme == "dark",
            f"saved theme={saved_theme}",
        )

        manager.apply_theme("light")

    except Exception as error:
        logger.exception("Self-test raised an unexpected exception.")
        _check(checks, "unexpected_exception", False, str(error))

    finally:
        app.setStyleSheet(previous_stylesheet)

        if temporary is not None:
            temporary.cleanup()

    passed = all(check["ok"] for check in checks) and bool(checks)

    report = {
        "ok": passed,
        "app_version": APP_VERSION,
        "frozen": bool(getattr(sys, "frozen", False)),
        "python": sys.version.split()[0],
        "executable": sys.executable,
        "data_directory": str(get_user_data_directory()),
        "checks": checks,
    }

    payload = json.dumps(report, indent=2)

    if report_file is not None:
        path = Path(report_file)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(payload + "\n", encoding="utf-8")
        logger.info("Self-test report written to %s", path)

    if sys.stdout is not None:
        print(payload)

    if passed:
        logger.info("Self-test completed successfully.")
    else:
        logger.error("Self-test failed.")

    return 0 if passed else 1


def main(argv: list[str] | None = None) -> int:
    """Application entry point."""

    arguments = list(argv if argv is not None else sys.argv)
    self_test = SELF_TEST_ARGUMENT in arguments

    if self_test and not os.environ.get("QT_QPA_PLATFORM"):
        # The diagnostic run must work without an interactive desktop.
        os.environ["QT_QPA_PLATFORM"] = "offscreen"

    log_path = configure_logging()

    try:
        qt_argv = [arguments[0]] if arguments else [APP_NAME]
        app = QApplication(qt_argv)

        configure_application(app)

        if self_test:
            return run_self_test(
                app,
                report_file=get_self_test_report_file(),
            )

        theme_manager = ThemeManager(app)

        try:
            theme_manager.initialize_theme()
        except ThemeError:
            logger.exception(
                "Could not apply the saved theme. "
                "Continuing without a stylesheet."
            )

        window = MainWindow(theme_manager=theme_manager)
        window.show()

        logger.info(
            "PDF Merger started: version=%s frozen=%s theme=%s log=%s",
            APP_VERSION,
            bool(getattr(sys, "frozen", False)),
            theme_manager.current_theme,
            log_path,
        )

        return app.exec()

    except Exception:
        logger.exception("Unexpected application startup failure.")
        return 1
