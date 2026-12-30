"""
Preview service and background workers.

The service connects the rendering engine in ``core.pdf_renderer`` to the
UI. Expensive page and thumbnail rendering runs in QThread workers so the
main event loop stays responsive.
"""

from __future__ import annotations

from typing import Optional, Sequence

from PySide6.QtCore import QThread, Signal
from PySide6.QtGui import QImage

from core.pdf_renderer import (
    DEFAULT_THUMBNAIL_HEIGHT,
    DEFAULT_THUMBNAIL_WIDTH,
    PDFDocument,
    PDFDocumentInfo,
    PDFRenderer
)


class PDFPreviewService:
    """Application service used by the preview UI."""

    def __init__(self, renderer: Optional[PDFRenderer] = None):
        self.renderer = renderer or PDFRenderer()

    def get_document_info(
        self,
        pdf_path: str,
        password: Optional[str] = None
    ) -> PDFDocumentInfo:
        return self.renderer.get_document_info(
            pdf_path,
            password=password
        )

    def open_document(
        self,
        pdf_path: str,
        password: Optional[str] = None
    ) -> PDFDocument:
        """Open a document handle for multi-page rendering."""

        return self.renderer.open_document(
            pdf_path,
            password=password
        )

    def render_page(
        self,
        pdf_path: str,
        page_index: int,
        zoom: float = 1.0,
        password: Optional[str] = None
    ) -> QImage:
        return self.renderer.render_page(
            pdf_path,
            page_index,
            zoom=zoom,
            password=password
        )

    def render_thumbnail(
        self,
        pdf_path: str,
        page_index: int,
        password: Optional[str] = None,
        max_width: int = DEFAULT_THUMBNAIL_WIDTH,
        max_height: int = DEFAULT_THUMBNAIL_HEIGHT
    ) -> QImage:
        return self.renderer.render_thumbnail(
            pdf_path,
            page_index,
            password=password,
            max_width=max_width,
            max_height=max_height
        )


def _error_message(error: Exception) -> str:
    message = str(error).strip()
    return message or error.__class__.__name__


class PageRenderWorker(QThread):
    """Render a single PDF page outside the GUI thread."""

    rendered = Signal(int, QImage)
    failed = Signal(int, str)

    def __init__(
        self,
        service: PDFPreviewService,
        pdf_path: str,
        page_index: int,
        zoom: float,
        password: Optional[str],
        token: int,
        parent=None
    ):
        super().__init__(parent)
        self._service = service
        self._pdf_path = pdf_path
        self._page_index = page_index
        self._zoom = zoom
        self._password = password
        self._token = token

    def run(self) -> None:
        if self.isInterruptionRequested():
            return

        try:
            image = self._service.render_page(
                self._pdf_path,
                self._page_index,
                zoom=self._zoom,
                password=self._password
            )

            if not self.isInterruptionRequested():
                self.rendered.emit(self._token, image)

        except Exception as error:
            if not self.isInterruptionRequested():
                self.failed.emit(self._token, _error_message(error))


class ThumbnailRenderWorker(QThread):
    """Render a batch of thumbnails, emitting each result as it completes."""

    thumbnail_ready = Signal(int, int, QImage)
    failed = Signal(int, int, str)
    batch_finished = Signal(int)

    def __init__(
        self,
        service: PDFPreviewService,
        pdf_path: str,
        page_indexes: Sequence[int],
        password: Optional[str],
        generation: int,
        max_width: int = DEFAULT_THUMBNAIL_WIDTH,
        max_height: int = DEFAULT_THUMBNAIL_HEIGHT,
        parent=None
    ):
        super().__init__(parent)
        self._service = service
        self._pdf_path = pdf_path
        self._page_indexes = list(page_indexes)
        self._password = password
        self._generation = generation
        self._max_width = max_width
        self._max_height = max_height

    def run(self) -> None:
        try:
            document = self._service.open_document(
                self._pdf_path,
                self._password
            )
        except Exception as error:
            if not self.isInterruptionRequested():
                message = _error_message(error)

                for page_index in self._page_indexes:
                    self.failed.emit(
                        self._generation,
                        page_index,
                        message
                    )

                self.batch_finished.emit(self._generation)

            return

        try:
            for page_index in self._page_indexes:
                if self.isInterruptionRequested():
                    return

                try:
                    image = document.render_thumbnail(
                        page_index,
                        max_width=self._max_width,
                        max_height=self._max_height
                    )

                    if not self.isInterruptionRequested():
                        self.thumbnail_ready.emit(
                            self._generation,
                            page_index,
                            image
                        )

                except Exception as error:
                    if not self.isInterruptionRequested():
                        self.failed.emit(
                            self._generation,
                            page_index,
                            _error_message(error)
                        )

        finally:
            document.close()

        if not self.isInterruptionRequested():
            self.batch_finished.emit(self._generation)
