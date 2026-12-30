"""
PDF rendering engine built on PyMuPDF.

This module contains no widget logic. It opens PDF documents, validates
page indexes, renders pages/thumbnails and converts PyMuPDF pixel data into
QImage instances that own their own memory.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import pymupdf
from PySide6.QtGui import QImage

from utils.exceptions import (
    PDFDocumentError,
    PDFPageError,
    PDFPasswordIncorrectError,
    PDFPasswordRequiredError,
    PDFRenderError
)

DEFAULT_THUMBNAIL_WIDTH = 120
DEFAULT_THUMBNAIL_HEIGHT = 160

MIN_RENDER_ZOOM = 0.05
MAX_RENDER_ZOOM = 10.0


@dataclass(frozen=True)
class PDFDocumentInfo:
    """Immutable metadata describing an opened PDF document."""

    path: str
    page_count: int
    is_encrypted: bool
    title: Optional[str] = None


def _pixmap_to_qimage(pixmap: "pymupdf.Pixmap") -> QImage:
    """Convert a PyMuPDF pixmap into a QImage that owns its pixel data."""

    if pixmap.width <= 0 or pixmap.height <= 0:
        raise PDFRenderError("Rendered page has no pixel data.")

    if pixmap.n == 4:
        image_format = QImage.Format.Format_RGBA8888
    elif pixmap.n == 3:
        image_format = QImage.Format.Format_RGB888
    elif pixmap.n == 1:
        image_format = QImage.Format.Format_Grayscale8
    else:
        raise PDFRenderError(
            f"Unsupported pixel format ({pixmap.n} channels)."
        )

    image = QImage(
        pixmap.samples,
        pixmap.width,
        pixmap.height,
        pixmap.stride,
        image_format
    )

    if image.isNull():
        raise PDFRenderError("Failed to convert rendered page to an image.")

    # QImage does not take ownership of the buffer passed to its
    # constructor. Copying guarantees the image remains valid after the
    # PyMuPDF pixmap is garbage collected.
    return image.copy()


class PDFDocument:
    """A safely managed PyMuPDF document handle."""

    def __init__(
        self,
        document: "pymupdf.Document",
        path: str,
        is_encrypted: bool
    ):
        self._document: Optional["pymupdf.Document"] = document
        self._path = path
        self._is_encrypted = is_encrypted

    @property
    def path(self) -> str:
        return self._path

    @property
    def page_count(self) -> int:
        document = self._require_document()
        return document.page_count

    @property
    def is_encrypted(self) -> bool:
        return self._is_encrypted

    @property
    def title(self) -> Optional[str]:
        document = self._require_document()
        metadata = document.metadata or {}
        title = metadata.get("title")
        return title or None

    @property
    def is_open(self) -> bool:
        return self._document is not None

    def get_info(self) -> PDFDocumentInfo:
        return PDFDocumentInfo(
            path=self.path,
            page_count=self.page_count,
            is_encrypted=self.is_encrypted,
            title=self.title
        )

    def validate_page_index(self, page_index: int) -> None:
        if isinstance(page_index, bool) or not isinstance(page_index, int):
            raise PDFPageError("Page index must be an integer.")

        page_count = self.page_count

        if page_index < 0 or page_index >= page_count:
            raise PDFPageError(
                f"Page index {page_index} is out of range. "
                f"Valid range is 0-{page_count - 1}."
            )

    def render_page(self, page_index: int, zoom: float = 1.0) -> QImage:
        """Render a single page at the requested zoom level."""

        self.validate_page_index(page_index)

        if (
            isinstance(zoom, bool)
            or not isinstance(zoom, (int, float))
            or not math.isfinite(zoom)
            or zoom <= 0
        ):
            raise PDFRenderError("Zoom level must be a positive number.")

        zoom = float(zoom)

        if not (MIN_RENDER_ZOOM <= zoom <= MAX_RENDER_ZOOM):
            raise PDFRenderError(
                f"Zoom level must be between {MIN_RENDER_ZOOM} "
                f"and {MAX_RENDER_ZOOM}."
            )

        try:
            document = self._require_document()
            page = document.load_page(page_index)

            pixmap = page.get_pixmap(
                matrix=pymupdf.Matrix(zoom, zoom),
                alpha=False,
                colorspace=pymupdf.csRGB
            )

            return _pixmap_to_qimage(pixmap)

        except PDFRenderError:
            raise

        except Exception as error:
            raise PDFRenderError(
                f"Failed to render page {page_index + 1}: {error}"
            ) from error

    def render_thumbnail(
        self,
        page_index: int,
        max_width: int = DEFAULT_THUMBNAIL_WIDTH,
        max_height: int = DEFAULT_THUMBNAIL_HEIGHT
    ) -> QImage:
        """Render a page scaled to fit within the thumbnail bounds."""

        self.validate_page_index(page_index)

        if max_width <= 0 or max_height <= 0:
            raise PDFRenderError(
                "Thumbnail dimensions must be positive."
            )

        try:
            document = self._require_document()
            page = document.load_page(page_index)
            rect = page.rect

            if rect.width <= 0 or rect.height <= 0:
                raise PDFRenderError(
                    f"Page {page_index + 1} has an invalid size."
                )

            zoom = min(
                max_width / rect.width,
                max_height / rect.height
            )

            zoom = max(zoom, MIN_RENDER_ZOOM)

            pixmap = page.get_pixmap(
                matrix=pymupdf.Matrix(zoom, zoom),
                alpha=False,
                colorspace=pymupdf.csRGB
            )

            return _pixmap_to_qimage(pixmap)

        except PDFRenderError:
            raise

        except Exception as error:
            raise PDFRenderError(
                f"Failed to render thumbnail for page "
                f"{page_index + 1}: {error}"
            ) from error

    def close(self) -> None:
        document = self._document
        self._document = None

        if document is not None:
            try:
                document.close()
            except Exception:
                # Closing a document must never mask the original error.
                pass

    def _require_document(self) -> "pymupdf.Document":
        if self._document is None:
            raise PDFDocumentError("PDF document is already closed.")
        return self._document

    def __enter__(self) -> "PDFDocument":
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        self.close()


class PDFRenderer:
    """Stateless facade for opening and rendering PDF documents.

    Each public method opens and closes its own document, which makes the
    renderer safe to use from multiple background threads. Callers that need
    to render several pages may use :meth:`open_document` directly.
    """

    def open_document(
        self,
        file_path: str,
        password: Optional[str] = None
    ) -> PDFDocument:
        path = self._validate_path(file_path)

        try:
            document = pymupdf.open(str(path))
        except Exception as error:
            raise PDFDocumentError(
                f"Unable to open PDF: {error}"
            ) from error

        try:
            is_encrypted = bool(document.is_encrypted)

            if document.needs_pass:
                if not password:
                    raise PDFPasswordRequiredError(
                        f"A password is required for {path.name}."
                    )

                if not document.authenticate(password):
                    raise PDFPasswordIncorrectError(
                        f"Incorrect password for {path.name}."
                    )

            if document.page_count <= 0:
                raise PDFDocumentError("PDF contains no pages.")

            return PDFDocument(
                document=document,
                path=str(path),
                is_encrypted=is_encrypted
            )

        except Exception:
            try:
                document.close()
            except Exception:
                pass
            raise

    def get_document_info(
        self,
        file_path: str,
        password: Optional[str] = None
    ) -> PDFDocumentInfo:
        with self.open_document(file_path, password) as document:
            return document.get_info()

    def render_page(
        self,
        file_path: str,
        page_index: int,
        zoom: float = 1.0,
        password: Optional[str] = None
    ) -> QImage:
        with self.open_document(file_path, password) as document:
            return document.render_page(page_index, zoom)

    def render_thumbnail(
        self,
        file_path: str,
        page_index: int,
        password: Optional[str] = None,
        max_width: int = DEFAULT_THUMBNAIL_WIDTH,
        max_height: int = DEFAULT_THUMBNAIL_HEIGHT
    ) -> QImage:
        with self.open_document(file_path, password) as document:
            return document.render_thumbnail(
                page_index,
                max_width=max_width,
                max_height=max_height
            )

    @staticmethod
    def _validate_path(file_path: str) -> Path:
        if not file_path:
            raise PDFDocumentError("No PDF file was provided.")

        path = Path(file_path).expanduser()

        try:
            if not path.exists():
                raise PDFDocumentError(
                    f"File does not exist: {path.name}"
                )

            if not path.is_file():
                raise PDFDocumentError(
                    f"Selected path is not a file: {path.name}"
                )

            if path.suffix.lower() != ".pdf":
                raise PDFDocumentError("Only PDF files are supported.")

            if path.stat().st_size == 0:
                raise PDFDocumentError("PDF file is empty.")

        except PDFDocumentError:
            raise

        except OSError as error:
            raise PDFDocumentError(
                f"Cannot access {path.name}: {error}"
            ) from error

        return path.resolve()
