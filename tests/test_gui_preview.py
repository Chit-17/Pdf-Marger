"""GUI tests for preview loading, progress and worker cleanup."""

from __future__ import annotations

import pytest

from ui.components.pdf_preview import PDFPreviewWidget

pytestmark = pytest.mark.gui


def test_preview_loads_renders_and_cleans_up(
    qapp,
    create_pdf,
    qtbot,
):
    source = create_pdf("preview_cleanup.pdf", pages=3)

    widget = PDFPreviewWidget()

    with qtbot.waitSignal(
        widget.document_loaded,
        timeout=5000,
    ) as blocker:
        widget.load_document(str(source))

    assert blocker.args[1] == 3
    assert widget.page_count == 3
    assert widget.current_path == str(source.resolve())

    qtbot.waitUntil(
        lambda: widget._thumbnail_completed == 3,
        timeout=5000,
    )

    widget.shutdown()

    assert widget._workers == set()
    assert widget._page_worker is None
    assert widget._thumbnail_worker is None

    widget.clear()

    assert widget._current_pixmap is None
    assert widget.page_count == 0
    assert widget.current_path is None

    widget.deleteLater()
