"""
Reusable PDF preview widget.

The widget owns only presentation and coordination logic. Document loading
and rendering are delegated to PDFPreviewService and executed in background
QThread workers.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from PySide6.QtCore import QSize, Qt, QThread, Signal
from PySide6.QtGui import QColor, QIcon, QImage, QPainter, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QListView,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QSplitter,
    QStackedWidget,
    QVBoxLayout,
    QWidget
)

from app.config import PALETTE_GREY, PALETTE_LIGHT
from core.pdf_renderer import (
    DEFAULT_THUMBNAIL_HEIGHT,
    DEFAULT_THUMBNAIL_WIDTH
)
from services.preview_service import (
    PageRenderWorker,
    PDFPreviewService,
    ThumbnailRenderWorker
)
from ui.components.password_prompt import prompt_pdf_password
from utils.exceptions import (
    PDFDocumentError,
    PDFPasswordIncorrectError,
    PDFPasswordRequiredError,
    PDFPreviewError
)

DEFAULT_ZOOM = 1.0
MIN_ZOOM = 0.5
MAX_ZOOM = 2.0
ZOOM_STEP = 0.1

THUMBNAIL_ICON_SIZE = QSize(
    DEFAULT_THUMBNAIL_WIDTH,
    DEFAULT_THUMBNAIL_HEIGHT
)
THUMBNAIL_BATCH_SIZE = 24


class PDFPreviewWidget(QWidget):
    """PDF viewer with a thumbnail sidebar, navigation and zoom."""

    document_loading = Signal(str)
    document_loaded = Signal(str, int)
    document_load_failed = Signal(str, str)
    document_load_cancelled = Signal(str)
    page_render_started = Signal(int)
    page_render_finished = Signal(int)
    page_render_failed = Signal(int, str)
    thumbnail_progress = Signal(int, int)

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        service: Optional[PDFPreviewService] = None
    ):
        super().__init__(parent)

        self._service = service or PDFPreviewService()

        self._current_path: Optional[str] = None
        self._password: Optional[str] = None

        self._page_count = 0
        self._current_page = 0
        self._zoom = DEFAULT_ZOOM

        self._generation = 0
        self._render_token = 0

        self._page_worker: Optional[PageRenderWorker] = None
        self._thumbnail_worker: Optional[ThumbnailRenderWorker] = None
        self._workers: set[QThread] = set()

        self._thumbnail_pending: list[int] = []
        self._thumbnail_completed = 0

        self._current_pixmap: Optional[QPixmap] = None
        self._updating_controls = False

        self._build_ui()
        self._reset_document_state()
        self._show_message("Select a PDF file to preview.")

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    @property
    def current_path(self) -> Optional[str]:
        return self._current_path

    @property
    def page_count(self) -> int:
        return self._page_count

    @property
    def current_page(self) -> int:
        return self._current_page

    @property
    def zoom(self) -> float:
        return self._zoom

    def load_document(self, file_path: str) -> None:
        """Load and display a PDF document."""

        path = str(file_path) if file_path else ""

        if (
            path
            and self._current_path == path
            and self._page_count > 0
        ):
            return

        self.clear()

        if not path:
            return

        self.document_loading.emit(path)

        try:
            info, password = self._resolve_document_info(path)
        except PDFPreviewError as error:
            self._show_error(str(error))
            self.document_load_failed.emit(path, str(error))
            return

        if info is None:
            self._show_message(
                "Password entry cancelled. Select a PDF file to preview."
            )
            self.document_load_cancelled.emit(path)
            return

        if info.page_count <= 0:
            message = "This PDF contains no pages."
            self._show_error(message)
            self.document_load_failed.emit(path, message)
            return

        self._current_path = info.path
        self._password = password
        self._page_count = info.page_count
        self._current_page = 0
        self._zoom = DEFAULT_ZOOM

        self._populate_thumbnails(info.page_count)

        self._updating_controls = True
        self._page_spin.setRange(1, info.page_count)
        self._page_spin.setValue(1)
        self._updating_controls = False

        self._page_total_label.setText(f"of {info.page_count}")
        self._update_zoom_label()
        self._update_controls()

        self._clear_page_display()
        self._show_message("Rendering page...")
        self._render_current_page()
        self._start_next_thumbnail_batch()
        self.document_loaded.emit(self._current_path or path, info.page_count)

    def clear(self) -> None:
        """Clear the viewer and release background work."""

        self._cancel_page_worker()
        self._cancel_thumbnail_worker()

        self._generation += 1
        self._render_token += 1

        self._reset_document_state()
        self._clear_page_display()
        self._show_message("Select a PDF file to preview.")

    def go_to_page(self, page_index: int) -> None:
        """Display a page using a zero-based index."""

        if self._page_count <= 0:
            return

        page_index = max(
            0,
            min(page_index, self._page_count - 1)
        )

        if (
            page_index == self._current_page
            and self._current_pixmap is not None
        ):
            self._sync_page_controls()
            return

        self._current_page = page_index
        self._sync_page_controls()

        self._clear_page_display()
        self._show_message("Rendering page...")
        self._render_current_page()

    def previous_page(self) -> None:
        self.go_to_page(self._current_page - 1)

    def next_page(self) -> None:
        self.go_to_page(self._current_page + 1)

    def zoom_in(self) -> None:
        self.set_zoom(self._zoom + ZOOM_STEP)

    def zoom_out(self) -> None:
        self.set_zoom(self._zoom - ZOOM_STEP)

    def set_zoom(self, zoom: float) -> None:
        zoom = round(
            max(MIN_ZOOM, min(MAX_ZOOM, float(zoom))),
            2
        )

        if abs(zoom - self._zoom) < 1e-9:
            return

        self._zoom = zoom
        self._update_zoom_label()
        self._update_controls()

        if self._current_path and self._page_count > 0:
            self._render_current_page()

    def shutdown(self) -> None:
        """Stop all background workers before the widget is destroyed."""

        self._generation += 1
        self._render_token += 1

        workers = list(self._workers)

        for worker in workers:
            worker.requestInterruption()

        for worker in workers:
            worker.wait()

        self._workers.clear()
        self._page_worker = None
        self._thumbnail_worker = None

    # ------------------------------------------------------------------
    # UI construction
    # ------------------------------------------------------------------

    def _build_ui(self) -> None:
        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(8)

        root_layout.addWidget(self._build_toolbar())

        self._preview_splitter = QSplitter(
            Qt.Orientation.Horizontal
        )
        self._preview_splitter.setChildrenCollapsible(False)
        self._preview_splitter.setHandleWidth(8)

        self._thumbnail_list = QListWidget()
        self._thumbnail_list.setObjectName("thumbnail_list")
        self._thumbnail_list.setViewMode(QListView.ViewMode.IconMode)
        self._thumbnail_list.setResizeMode(QListView.ResizeMode.Adjust)
        self._thumbnail_list.setMovement(QListView.Movement.Static)
        self._thumbnail_list.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection
        )
        self._thumbnail_list.setIconSize(THUMBNAIL_ICON_SIZE)
        self._thumbnail_list.setUniformItemSizes(True)
        self._thumbnail_list.setSpacing(4)
        self._thumbnail_list.setMinimumWidth(170)
        self._thumbnail_list.setMaximumWidth(240)
        self._thumbnail_list.setSizePolicy(
            QSizePolicy.Policy.Preferred,
            QSizePolicy.Policy.Expanding
        )
        self._thumbnail_list.itemClicked.connect(
            self._on_thumbnail_clicked
        )

        self._preview_stack = QStackedWidget()

        self._scroll_area = QScrollArea()
        self._scroll_area.setObjectName("preview_scroll")
        self._scroll_area.setWidgetResizable(True)
        self._scroll_area.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self._page_label = QLabel()
        self._page_label.setObjectName("preview_page")
        self._page_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._page_label.setSizePolicy(
            QSizePolicy.Policy.Ignored,
            QSizePolicy.Policy.Ignored
        )

        self._scroll_area.setWidget(self._page_label)

        self._message_label = QLabel()
        self._message_label.setObjectName("preview_message")
        self._message_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._message_label.setWordWrap(True)
        self._message_label.setMargin(24)

        self._preview_stack.addWidget(self._scroll_area)
        self._preview_stack.addWidget(self._message_label)

        self._preview_splitter.addWidget(self._thumbnail_list)
        self._preview_splitter.addWidget(self._preview_stack)
        self._preview_splitter.setStretchFactor(0, 0)
        self._preview_splitter.setStretchFactor(1, 1)
        self._preview_splitter.setSizes([190, 820])

        root_layout.addWidget(self._preview_splitter, 1)

    def _build_toolbar(self) -> QFrame:
        toolbar = QFrame()
        toolbar.setObjectName("preview_toolbar")

        layout = QHBoxLayout(toolbar)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(8)

        self._previous_button = QPushButton("Previous")
        self._previous_button.setObjectName("nav_button")
        self._previous_button.clicked.connect(self.previous_page)

        self._page_spin = QSpinBox()
        self._page_spin.setObjectName("page_spin")
        self._page_spin.setRange(0, 0)
        self._page_spin.setKeyboardTracking(False)
        self._page_spin.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._page_spin.setFixedWidth(72)
        self._page_spin.valueChanged.connect(
            self._on_page_spin_changed
        )

        self._page_total_label = QLabel("of 0")
        self._page_total_label.setObjectName("page_indicator")

        self._next_button = QPushButton("Next")
        self._next_button.setObjectName("nav_button")
        self._next_button.clicked.connect(self.next_page)

        self._zoom_out_button = QPushButton("-")
        self._zoom_out_button.setObjectName("zoom_button")
        self._zoom_out_button.setFixedWidth(34)
        self._zoom_out_button.clicked.connect(self.zoom_out)

        self._zoom_label = QLabel("100%")
        self._zoom_label.setObjectName("zoom_label")
        self._zoom_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._zoom_label.setFixedWidth(56)

        self._zoom_in_button = QPushButton("+")
        self._zoom_in_button.setObjectName("zoom_button")
        self._zoom_in_button.setFixedWidth(34)
        self._zoom_in_button.clicked.connect(self.zoom_in)

        layout.addWidget(self._previous_button)
        layout.addWidget(self._page_spin)
        layout.addWidget(self._page_total_label)
        layout.addWidget(self._next_button)
        layout.addStretch(1)
        layout.addWidget(self._zoom_out_button)
        layout.addWidget(self._zoom_label)
        layout.addWidget(self._zoom_in_button)

        return toolbar

    # ------------------------------------------------------------------
    # Document loading and password handling
    # ------------------------------------------------------------------

    def _resolve_document_info(self, path: str):
        password: Optional[str] = None

        try:
            info = self._service.get_document_info(path)
            return info, password
        except PDFPasswordRequiredError:
            pass

        file_name = Path(path).name

        while True:
            password, accepted = prompt_pdf_password(
                self,
                file_name
            )

            if not accepted:
                return None, None

            if not password:
                QMessageBox.warning(
                    self,
                    "Password Required",
                    "Please enter a password to preview this PDF."
                )
                continue

            try:
                info = self._service.get_document_info(
                    path,
                    password
                )
                return info, password

            except PDFPasswordIncorrectError:
                QMessageBox.warning(
                    self,
                    "Incorrect Password",
                    f"The password for {file_name} is incorrect. "
                    "Please try again."
                )

            except PDFPasswordRequiredError:
                continue

    def _reset_document_state(self) -> None:
        self._current_path = None
        self._password = None
        self._page_count = 0
        self._current_page = 0
        self._zoom = DEFAULT_ZOOM

        self._thumbnail_pending.clear()
        self._thumbnail_completed = 0
        self._thumbnail_list.clear()

        self._updating_controls = True
        self._page_spin.setRange(0, 0)
        self._page_spin.setValue(0)
        self._updating_controls = False

        self._page_total_label.setText("of 0")
        self._update_zoom_label()
        self._update_controls()

    # ------------------------------------------------------------------
    # Page rendering
    # ------------------------------------------------------------------

    def _render_current_page(self) -> None:
        if not self._current_path or self._page_count <= 0:
            return

        self._render_token += 1
        token = self._render_token

        if (
            self._page_worker is not None
            and self._page_worker.isRunning()
        ):
            self._page_worker.requestInterruption()

        worker = PageRenderWorker(
            service=self._service,
            pdf_path=self._current_path,
            page_index=self._current_page,
            zoom=self._zoom,
            password=self._password,
            token=token
        )

        self._page_worker = worker
        self._track_worker(worker)

        worker.rendered.connect(self._on_page_rendered)
        worker.failed.connect(self._on_page_failed)
        worker.start()
        self.page_render_started.emit(self._current_page)

    def _on_page_rendered(self, token: int, image: QImage) -> None:
        if token != self._render_token:
            return

        if image.isNull():
            self._show_error("The rendered page is empty.")
            return

        pixmap = QPixmap.fromImage(image)

        if pixmap.isNull():
            self._show_error("Failed to display the rendered page.")
            return

        self._current_pixmap = pixmap
        self._page_label.setPixmap(pixmap)
        self._page_label.setMinimumSize(pixmap.size())
        self._page_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._preview_stack.setCurrentWidget(self._scroll_area)
        self.page_render_finished.emit(self._current_page)

    def _on_page_failed(self, token: int, message: str) -> None:
        if token != self._render_token:
            return

        self._show_error(f"Unable to render this page.\n\n{message}")
        self.page_render_failed.emit(self._current_page, message)

    # ------------------------------------------------------------------
    # Thumbnails
    # ------------------------------------------------------------------

    def _populate_thumbnails(self, page_count: int) -> None:
        self._thumbnail_list.clear()
        self._thumbnail_pending = list(range(page_count))
        self._thumbnail_completed = 0
        self.thumbnail_progress.emit(0, page_count)

        placeholder = self._make_placeholder()

        for index in range(page_count):
            item = QListWidgetItem(f"Page {index + 1}")
            item.setIcon(QIcon(placeholder))
            item.setTextAlignment(Qt.AlignmentFlag.AlignHCenter)
            item.setToolTip(f"Page {index + 1}")
            item.setSizeHint(
                QSize(
                    THUMBNAIL_ICON_SIZE.width() + 20,
                    THUMBNAIL_ICON_SIZE.height() + 34
                )
            )
            self._thumbnail_list.addItem(item)

        if page_count:
            self._thumbnail_list.setCurrentRow(0)

    def _start_next_thumbnail_batch(self) -> None:
        if not self._current_path or not self._thumbnail_pending:
            return

        if (
            self._thumbnail_worker is not None
            and self._thumbnail_worker.isRunning()
        ):
            return

        batch_size = min(
            THUMBNAIL_BATCH_SIZE,
            len(self._thumbnail_pending)
        )

        batch = [
            self._thumbnail_pending.pop(0)
            for _ in range(batch_size)
        ]

        worker = ThumbnailRenderWorker(
            service=self._service,
            pdf_path=self._current_path,
            page_indexes=batch,
            password=self._password,
            generation=self._generation,
            max_width=THUMBNAIL_ICON_SIZE.width(),
            max_height=THUMBNAIL_ICON_SIZE.height()
        )

        self._thumbnail_worker = worker
        self._track_worker(worker)

        worker.thumbnail_ready.connect(self._on_thumbnail_ready)
        worker.failed.connect(self._on_thumbnail_failed)
        worker.batch_finished.connect(
            self._on_thumbnail_batch_finished
        )
        worker.start()

    def _on_thumbnail_ready(
        self,
        generation: int,
        page_index: int,
        image: QImage
    ) -> None:
        if generation != self._generation:
            return

        if image.isNull():
            self._advance_thumbnail_progress()
            return

        item = self._thumbnail_list.item(page_index)

        if item is None:
            self._advance_thumbnail_progress()
            return

        pixmap = QPixmap.fromImage(image)

        if pixmap.isNull():
            self._advance_thumbnail_progress()
            return

        item.setIcon(QIcon(pixmap))
        self._advance_thumbnail_progress()

    def _on_thumbnail_failed(
        self,
        generation: int,
        page_index: int,
        message: str
    ) -> None:
        if generation != self._generation:
            return

        item = self._thumbnail_list.item(page_index)

        if item is not None:
            item.setToolTip(
                f"Page {page_index + 1}\nThumbnail unavailable: {message}"
            )

        self._advance_thumbnail_progress()

    def _advance_thumbnail_progress(self) -> None:
        self._thumbnail_completed += 1
        self.thumbnail_progress.emit(
            self._thumbnail_completed,
            self._page_count
        )

    def _on_thumbnail_batch_finished(self, generation: int) -> None:
        if generation != self._generation:
            return

        self._thumbnail_worker = None
        self._start_next_thumbnail_batch()

    def _on_thumbnail_clicked(self, item: QListWidgetItem) -> None:
        self.go_to_page(self._thumbnail_list.row(item))

    def _make_placeholder(self) -> QPixmap:
        pixmap = QPixmap(THUMBNAIL_ICON_SIZE)
        pixmap.fill(QColor(PALETTE_LIGHT))

        painter = QPainter(pixmap)
        painter.setPen(QColor(PALETTE_GREY))
        painter.drawRect(
            0,
            0,
            pixmap.width() - 1,
            pixmap.height() - 1
        )
        painter.end()

        return pixmap

    # ------------------------------------------------------------------
    # Navigation / zoom state
    # ------------------------------------------------------------------

    def _on_page_spin_changed(self, value: int) -> None:
        if self._updating_controls:
            return

        if self._page_count <= 0:
            return

        self.go_to_page(value - 1)

    def _sync_page_controls(self) -> None:
        self._updating_controls = True
        self._page_spin.setValue(self._current_page + 1)
        self._updating_controls = False

        if 0 <= self._current_page < self._thumbnail_list.count():
            self._thumbnail_list.setCurrentRow(self._current_page)
            item = self._thumbnail_list.item(self._current_page)

            if item is not None:
                self._thumbnail_list.scrollToItem(
                    item,
                    QAbstractItemView.ScrollHint.PositionAtCenter
                )

        self._update_controls()

    def _update_controls(self) -> None:
        has_document = self._page_count > 0

        self._previous_button.setEnabled(
            has_document and self._current_page > 0
        )
        self._next_button.setEnabled(
            has_document
            and self._current_page < self._page_count - 1
        )
        self._page_spin.setEnabled(has_document)

        can_zoom_out = has_document and self._zoom > MIN_ZOOM + 1e-9
        can_zoom_in = has_document and self._zoom < MAX_ZOOM - 1e-9

        self._zoom_out_button.setEnabled(can_zoom_out)
        self._zoom_in_button.setEnabled(can_zoom_in)

    def _update_zoom_label(self) -> None:
        self._zoom_label.setText(
            f"{int(round(self._zoom * 100))}%"
        )

    # ------------------------------------------------------------------
    # Display helpers / worker management
    # ------------------------------------------------------------------

    def _clear_page_display(self) -> None:
        self._current_pixmap = None
        self._page_label.clear()
        self._page_label.setMinimumSize(0, 0)

    def _show_message(self, text: str) -> None:
        self._message_label.setText(text)
        self._preview_stack.setCurrentWidget(self._message_label)

    def _show_error(self, text: str) -> None:
        self._clear_page_display()
        self._show_message(text)

    def _track_worker(self, worker: QThread) -> None:
        self._workers.add(worker)
        worker.finished.connect(
            lambda current=worker: self._release_worker(current)
        )

    def _release_worker(self, worker: QThread) -> None:
        self._workers.discard(worker)

        if self._page_worker is worker:
            self._page_worker = None

        if self._thumbnail_worker is worker:
            self._thumbnail_worker = None

        worker.deleteLater()

    def _cancel_page_worker(self) -> None:
        if self._page_worker is not None:
            self._page_worker.requestInterruption()
            self._page_worker = None

    def _cancel_thumbnail_worker(self) -> None:
        if self._thumbnail_worker is not None:
            self._thumbnail_worker.requestInterruption()
            self._thumbnail_worker = None

