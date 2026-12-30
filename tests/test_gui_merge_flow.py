"""GUI integration tests for queueing and merge control state."""

from __future__ import annotations

import pytest
from PySide6.QtCore import QSettings

from app.theme_manager import ThemeManager
from ui.main_window import MainWindow

pytestmark = pytest.mark.gui


@pytest.fixture
def main_window(qapp, tmp_path):
    settings = QSettings(
        str(tmp_path / "test_settings.ini"),
        QSettings.Format.IniFormat,
    )
    theme_manager = ThemeManager(qapp, settings=settings)
    theme_manager.load_saved_theme()

    window = MainWindow(theme_manager=theme_manager)
    yield window

    window.close()
    window.deleteLater()


def test_duplicate_files_do_not_change_queue(
    main_window,
    create_pdf,
    qtbot,
):
    first = create_pdf("gui_first.pdf", pages=1)
    second = create_pdf("gui_second.pdf", pages=2)

    main_window.add_pdf_files([str(first), str(second)])
    qtbot.waitUntil(
        lambda: main_window.file_list.count() == 2,
        timeout=2000,
    )

    dotted = str(first.parent / "." / first.name)

    main_window.add_pdf_files([dotted, str(first)])
    qtbot.wait(50)

    assert main_window.file_list.count() == 2
    assert main_window.notification_widget.isVisibleTo(main_window)


def test_merge_controls_restored_after_success_and_failure(
    main_window,
    create_pdf,
    tmp_path,
    qtbot,
):
    first = create_pdf("gui_merge_first.pdf", pages=2)
    second = create_pdf("gui_merge_second.pdf", pages=3)

    main_window.add_pdf_files([str(first), str(second)])
    qtbot.waitUntil(
        lambda: main_window.file_list.count() == 2,
        timeout=2000,
    )

    assert main_window.merge_button.isEnabled() is True

    main_window.merge_button.setEnabled(False)
    main_window.progress_bar.setVisible(True)

    main_window.merge_completed(
        {
            "success": True,
            "output_path": str(tmp_path / "gui_output.pdf"),
            "total_files": 2,
            "total_pages": 5,
            "duration_seconds": 0.1,
            "verified": True,
        }
    )
    qtbot.wait(20)

    assert main_window.merge_button.isEnabled() is True
    assert main_window.progress_bar.isVisible() is False
    assert main_window.notification_widget.isVisibleTo(main_window)

    main_window.merge_button.setEnabled(False)
    main_window.progress_bar.setVisible(True)

    main_window.merge_failed("Simulated failure")
    qtbot.wait(20)

    assert main_window.merge_button.isEnabled() is True
    assert main_window.progress_bar.isVisible() is False

    main_window.file_service.clear_files()
    main_window.refresh_file_list()

    assert main_window.merge_button.isEnabled() is False
