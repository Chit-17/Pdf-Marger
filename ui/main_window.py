import logging
from pathlib import Path
from time import perf_counter
from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSplitter,
    QVBoxLayout,
    QWidget
)

from pypdf import PdfReader

from app.config import (
    APP_NAME,
    WINDOW_WIDTH,
    WINDOW_HEIGHT,
    MIN_WINDOW_WIDTH,
    MIN_WINDOW_HEIGHT
)
from app.theme_manager import ThemeManager
from services.file_service import PDFFileService
from services.merge_service import PDFMergeWorker
from services.notification_service import NotificationService
from ui.components.app_toolbar import AppToolbar
from ui.components.notification_widget import NotificationWidget
from ui.components.password_prompt import prompt_pdf_password
from ui.components.pdf_drop_area import PDFDropArea
from ui.components.pdf_file_list import PDFFileList
from ui.components.pdf_preview import PDFPreviewWidget
from ui.components.status_bar import AppStatusBar
from services.diagnostics_service import DiagnosticsService

logger = logging.getLogger(__name__)


class MainWindow(QMainWindow):

    def __init__(
        self,
        theme_manager: Optional[ThemeManager] = None
    ):
        super().__init__()

        self.setWindowTitle(APP_NAME)
        self.resize(WINDOW_WIDTH, WINDOW_HEIGHT)
        self.setMinimumSize(
            MIN_WINDOW_WIDTH,
            MIN_WINDOW_HEIGHT
        )

        self.theme_manager = theme_manager

        if self.theme_manager is None:
            application = QApplication.instance()

            if application is not None:
                try:
                    self.theme_manager = ThemeManager(application)
                    self.theme_manager.load_saved_theme()
                except Exception:
                    self.theme_manager = None

        self.file_service = PDFFileService()

        self.merge_worker = None
        self._updating_file_list = False

        self.diagnostics = DiagnosticsService()
        self._merge_started_at: Optional[float] = None
        self._merge_memory_before: Optional[dict] = None

        self._thumbnail_done = 0
        self._thumbnail_total = 0
        self._preview_name = ""

        self.init_ui()
        self.connect_signals()
        self._sync_theme_button()

    # ------------------------------------------------------------------
    # UI construction
    # ------------------------------------------------------------------

    def init_ui(self):

        central_widget = QWidget()
        central_widget.setObjectName("central_widget")
        self.setCentralWidget(central_widget)

        main_layout = QVBoxLayout(central_widget)
        main_layout.setContentsMargins(20, 16, 20, 12)
        main_layout.setSpacing(10)

        # Application toolbar
        self.app_toolbar = AppToolbar()
        main_layout.addWidget(self.app_toolbar)

        # Notification area
        self.notification_widget = NotificationWidget()
        self.notifications = NotificationService(
            self.notification_widget
        )
        main_layout.addWidget(self.notification_widget)

        # Main content: document management on the left, preview on the right
        self.content_splitter = QSplitter(
            Qt.Orientation.Horizontal
        )
        self.content_splitter.setChildrenCollapsible(False)
        self.content_splitter.setHandleWidth(8)

        left_panel = QWidget()
        left_layout = QVBoxLayout(left_panel)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(10)

        right_panel = QWidget()
        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(8)

        # Upload area
        self.drop_area = PDFDropArea()
        left_layout.addWidget(self.drop_area)

        # Files header
        files_header = QHBoxLayout()

        files_title = QLabel("Selected PDF Files")
        files_title.setObjectName("section_title")

        self.file_count = QLabel("0 files")
        self.file_count.setObjectName("file_count_label")

        files_header.addWidget(files_title)
        files_header.addStretch()
        files_header.addWidget(self.file_count)

        left_layout.addLayout(files_header)

        # File list
        self.file_list = PDFFileList()
        self.file_list.setObjectName("file_list")
        self.file_list.setMinimumHeight(90)
        self.file_list.hide()

        # Empty state
        self.empty_label = QLabel("No PDF files added yet")
        self.empty_label.setAlignment(
            Qt.AlignmentFlag.AlignCenter
        )
        self.empty_label.setMinimumHeight(90)

        left_layout.addWidget(self.empty_label)
        left_layout.addWidget(self.file_list, 1)

        # File management buttons
        management_layout = QHBoxLayout()

        self.remove_button = QPushButton("Remove Selected")
        self.remove_button.setObjectName("danger_button")
        self.clear_button = QPushButton("Clear All")

        management_layout.addWidget(self.remove_button)
        management_layout.addWidget(self.clear_button)
        management_layout.addStretch()

        left_layout.addLayout(management_layout)

        # Preview
        preview_title = QLabel("PDF Preview")
        preview_title.setObjectName("section_title")

        self.pdf_preview = PDFPreviewWidget()

        right_layout.addWidget(preview_title)
        right_layout.addWidget(self.pdf_preview, 1)

        left_panel.setMinimumWidth(300)
        right_panel.setMinimumWidth(360)

        self.content_splitter.addWidget(left_panel)
        self.content_splitter.addWidget(right_panel)
        self.content_splitter.setStretchFactor(0, 0)
        self.content_splitter.setStretchFactor(1, 1)
        self.content_splitter.setSizes([380, 720])

        main_layout.addWidget(self.content_splitter, 1)

        # Bottom action row
        bottom_layout = QHBoxLayout()

        self.merge_button = QPushButton("Merge PDFs")
        self.merge_button.setObjectName("primary_button")
        self.merge_button.setEnabled(False)

        bottom_layout.addStretch()
        bottom_layout.addWidget(self.merge_button)

        main_layout.addLayout(bottom_layout)

        # Status bar with inline progress
        self.status_bar = AppStatusBar(self)
        self.setStatusBar(self.status_bar)
        self.status_label = self.status_bar.message_label

        self.progress_bar = QProgressBar()
        self.progress_bar.setObjectName("operation_progress")
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setFixedWidth(180)
        self.progress_bar.setVisible(False)
        self.status_bar.addPermanentWidget(self.progress_bar)

    def connect_signals(self):

        # Theme switching
        self.app_toolbar.theme_toggle_requested.connect(
            self.toggle_theme
        )

        # Browse PDF files
        self.drop_area.browse_button.clicked.connect(
            self.browse_files
        )

        # Drag and drop
        self.drop_area.files_dropped.connect(
            self.add_pdf_files
        )

        self.file_list.external_files_dropped.connect(
            self.add_pdf_files
        )

        # File ordering
        self.file_list.order_changed.connect(
            self.sync_file_order
        )

        # File selection -> preview
        self.file_list.itemSelectionChanged.connect(
            self.on_file_selection_changed
        )

        self.file_list.itemClicked.connect(
            self.on_file_clicked
        )

        # File management
        self.remove_button.clicked.connect(
            self.remove_selected_files
        )

        self.clear_button.clicked.connect(
            self.clear_all_files
        )

        # Phase 3: PDF merging
        self.merge_button.clicked.connect(
            self.start_merge
        )

        # Preview loading and rendering progress
        self.pdf_preview.document_loading.connect(
            self.on_preview_loading
        )
        self.pdf_preview.document_loaded.connect(
            self.on_preview_loaded
        )
        self.pdf_preview.document_load_failed.connect(
            self.on_preview_load_failed
        )
        self.pdf_preview.document_load_cancelled.connect(
            self.on_preview_load_cancelled
        )
        self.pdf_preview.page_render_started.connect(
            self.on_page_render_started
        )
        self.pdf_preview.page_render_finished.connect(
            self.on_page_render_finished
        )
        self.pdf_preview.page_render_failed.connect(
            self.on_page_render_failed
        )
        self.pdf_preview.thumbnail_progress.connect(
            self.on_thumbnail_progress
        )

    # ------------------------------------------------------------------
    # Theme handling
    # ------------------------------------------------------------------

    def _sync_theme_button(self) -> None:
        if self.theme_manager is not None:
            self.app_toolbar.set_theme_name(
                self.theme_manager.current_theme
            )
        else:
            self.app_toolbar.theme_button.setEnabled(False)

    def toggle_theme(self) -> None:
        if self.theme_manager is None:
            self.notifications.warning(
                "Theme switching is not available.",
                "Theme"
            )
            return

        try:
            theme = self.theme_manager.toggle_theme()
        except Exception as error:
            self.notifications.error(
                f"Unable to switch theme: {error}",
                "Theme error"
            )
            return

        self.app_toolbar.set_theme_name(theme)
        self.notifications.info(
            f"Switched to the {theme} theme.",
            "Theme"
        )

    # ------------------------------------------------------------------
    # Progress and notifications
    # ------------------------------------------------------------------

    def _show_progress(
        self,
        message: str,
        value: Optional[int] = None,
        maximum: int = 0
    ) -> None:
        self.status_label.setText(message)
        self.progress_bar.setVisible(True)

        if value is None:
            self.progress_bar.setRange(0, 0)
            return

        maximum = max(1, maximum)
        self.progress_bar.setRange(0, maximum)
        self.progress_bar.setValue(
            max(0, min(value, maximum))
        )

    def _hide_progress(self, message: Optional[str] = None) -> None:
        self.progress_bar.setVisible(False)

        if message is not None:
            self.status_label.setText(message)

    def on_preview_loading(self, path: str) -> None:
        self._show_progress(
            f"Loading {Path(path).name}..."
        )

    def on_preview_loaded(self, path: str, page_count: int) -> None:
        self._thumbnail_done = 0
        self._thumbnail_total = page_count
        self._preview_name = Path(path).name

        self.status_label.setText(
            f"Preview ready: {self._preview_name} "
            f"({page_count} pages)"
        )
        self.notifications.info(
            f"Preview ready: {Path(path).name}",
            "Preview"
        )

        if page_count <= 0:
            self._hide_progress()

    def on_preview_load_failed(
        self,
        path: str,
        message: str
    ) -> None:
        self._hide_progress()
        self.notifications.error(
            f"Unable to open {Path(path).name}: {message}",
            "Preview error"
        )

    def on_preview_load_cancelled(self, path: str) -> None:
        self._hide_progress("Preview cancelled.")

    def on_page_render_started(self, page_index: int) -> None:
        self._show_progress(
            f"Rendering page {page_index + 1}..."
        )

    def on_page_render_finished(self, page_index: int) -> None:
        if (
            self._thumbnail_total
            and self._thumbnail_done < self._thumbnail_total
        ):
            self._show_progress(
                "Preparing thumbnails "
                f"({self._thumbnail_done}/"
                f"{self._thumbnail_total})...",
                self._thumbnail_done,
                self._thumbnail_total
            )
        else:
            self._hide_progress()

    def on_page_render_failed(
        self,
        page_index: int,
        message: str
    ) -> None:
        self._hide_progress()
        self.notifications.error(
            f"Unable to render page {page_index + 1}: {message}",
            "Rendering error"
        )

    def on_thumbnail_progress(
        self,
        done: int,
        total: int
    ) -> None:
        self._thumbnail_done = done
        self._thumbnail_total = total

        if total <= 0:
            self._hide_progress()
            return

        if done < total:
            self._show_progress(
                f"Preparing thumbnails ({done}/{total})...",
                done,
                total
            )
        else:
            if self._preview_name:
                self._hide_progress(
                    f"Preview ready: {self._preview_name} "
                    f"({total} pages)"
                )
            else:
                self._hide_progress()

    # ------------------------------------------------------------------
    # File management
    # ------------------------------------------------------------------

    def browse_files(self):

        file_paths, _ = QFileDialog.getOpenFileNames(
            self,
            "Select PDF Files",
            str(Path.home()),
            "PDF Files (*.pdf)"
        )

        if file_paths:
            self.add_pdf_files(file_paths)

    def add_pdf_files(self, file_paths):

        results = self.file_service.add_files(file_paths)

        added_count = sum(
            1 for result in results
            if result["success"]
        )

        failed_results = [
            result for result in results
            if not result["success"]
        ]

        self.refresh_file_list()

        if (
            added_count
            and self.file_list.count() > 0
            and not self.file_list.selectedItems()
        ):
            self.file_list.setCurrentRow(0)

        if failed_results:
            messages = "\n".join(
                f"{Path(item['path']).name}: {item['message']}"
                for item in failed_results
            )

            self.notifications.warning(
                messages,
                "Some files could not be added"
            )

        if added_count:
            self.notifications.success(
                f"{added_count} PDF file(s) added successfully.",
                "Files added"
            )
            self.status_label.setText(
                f"{added_count} PDF file(s) added successfully."
            )
        elif not failed_results:
            self.notifications.info("No files selected.", "Files")
            self.status_label.setText("No files selected.")

    def refresh_file_list(self):

        selected_paths = {
            item.data(Qt.ItemDataRole.UserRole)
            for item in self.file_list.selectedItems()
        }

        if not selected_paths and self.pdf_preview.current_path:
            selected_paths.add(self.pdf_preview.current_path)

        current_path = self.pdf_preview.current_path

        self._updating_file_list = True

        self.file_list.clear()

        files = self.file_service.get_files()

        for file_info in files:

            size_mb = file_info["size"] / (1024 * 1024)

            if file_info.get("is_encrypted"):
                pages_text = "Encrypted"
            else:
                pages_text = f"{file_info['pages']} pages"

            display_text = (
                f"{file_info['name']}    |    "
                f"{size_mb:.2f} MB    |    "
                f"{pages_text}"
            )

            item = QListWidgetItem(display_text)

            item.setData(
                Qt.ItemDataRole.UserRole,
                file_info["path"]
            )

            self.file_list.addItem(item)

        restore_item = None

        for index in range(self.file_list.count()):

            item = self.file_list.item(index)
            item_path = item.data(Qt.ItemDataRole.UserRole)

            if item_path in selected_paths:
                item.setSelected(True)

                if restore_item is None or item_path == current_path:
                    restore_item = item

        if restore_item is not None:
            self.file_list.setCurrentItem(restore_item)

            for index in range(self.file_list.count()):

                item = self.file_list.item(index)

                if item.data(Qt.ItemDataRole.UserRole) in selected_paths:
                    item.setSelected(True)

        count = len(files)

        self.file_count.setText(f"{count} file(s)")

        self.empty_label.setVisible(count == 0)
        self.file_list.setVisible(count > 0)

        # Enable merging only when at least two PDFs are selected.
        self.merge_button.setEnabled(count >= 2)

        self.merge_button.setToolTip(
            "Select at least two PDF files to merge."
            if count < 2
            else "Merge the selected PDF files."
        )

        self.remove_button.setEnabled(count > 0)
        self.clear_button.setEnabled(count > 0)

        self._updating_file_list = False

        self.preview_selected_file()

    def on_file_selection_changed(self):

        if self._updating_file_list:
            return

        self.preview_selected_file()

    def on_file_clicked(self, item):

        if self._updating_file_list:
            return

        self.preview_selected_file()

    def preview_selected_file(self):

        item = self.file_list.currentItem()

        if item is None or not item.isSelected():

            selected_items = self.file_list.selectedItems()

            item = selected_items[0] if selected_items else None

        if item is None:
            self.pdf_preview.clear()
            return

        file_path = item.data(Qt.ItemDataRole.UserRole)

        if file_path:
            self.pdf_preview.load_document(file_path)

    def remove_selected_files(self):

        selected_rows = [
            self.file_list.row(item)
            for item in self.file_list.selectedItems()
        ]

        if not selected_rows:
            self.notifications.info(
                "Please select files to remove.",
                "No selection"
            )
            return

        self.file_service.remove_files(selected_rows)

        self.refresh_file_list()

        self.notifications.info(
            f"{len(selected_rows)} file(s) removed.",
            "Files removed"
        )
        self.status_label.setText(
            f"{len(selected_rows)} file(s) removed."
        )

    def clear_all_files(self):

        if not self.file_service.get_files():
            return

        answer = QMessageBox.question(
            self,
            "Clear All Files",
            "Are you sure you want to remove all PDF files?",
            QMessageBox.StandardButton.Yes
            | QMessageBox.StandardButton.No
        )

        if answer == QMessageBox.StandardButton.Yes:

            self.file_service.clear_files()

            self.refresh_file_list()

            self.notifications.info(
                "All files cleared.",
                "Files cleared"
            )
            self.status_label.setText("All files cleared.")

    def sync_file_order(self):

        updated_files = []

        for index in range(self.file_list.count()):

            item = self.file_list.item(index)

            file_path = item.data(Qt.ItemDataRole.UserRole)

            file_info = next(
                (
                    file for file in self.file_service.files
                    if file["path"] == file_path
                ),
                None
            )

            if file_info:
                updated_files.append(file_info)

        self.file_service.files = updated_files

        self.status_label.setText(
            "PDF file order updated."
        )

    # ------------------------------------------------------------------
    # Merging
    # ------------------------------------------------------------------

    def collect_pdf_passwords(self, pdf_files):

        passwords = {}

        for file_path in pdf_files:

            source = Path(file_path).resolve()

            try:
                with source.open("rb") as file:
                    reader = PdfReader(file, strict=True)

                    if not reader.is_encrypted:
                        continue

                    while True:

                        password, accepted = prompt_pdf_password(
                            self,
                            source.name
                        )

                        if not accepted:
                            return None

                        if reader.decrypt(password):
                            passwords[str(source)] = password
                            break

                        QMessageBox.warning(
                            self,
                            "Incorrect Password",
                            f"The password for {source.name} is incorrect."
                        )

            except Exception as error:

                QMessageBox.critical(
                    self,
                    "PDF Error",
                    f"Cannot read {source.name}:\n{error}"
                )

                return None

        return passwords

    def start_merge(self):

        if (
            self.merge_worker is not None
            and self.merge_worker.isRunning()
        ):
            self.notifications.info(
                "A merge operation is already in progress.",
                "Please wait"
            )
            return

        pdf_files = [
            item["path"]
            for item in self.file_service.get_files()
        ]

        if len(pdf_files) < 2:

            self.notifications.warning(
                "Please select at least two PDF files.",
                "Insufficient files"
            )

            return

        # Select output destination
        output_path, _ = QFileDialog.getSaveFileName(
            self,
            "Save Merged PDF",
            str(Path.home() / "Merged_Document.pdf"),
            "PDF Files (*.pdf)"
        )

        if not output_path:
            return

        output = Path(output_path).expanduser().resolve()

        if output.suffix.lower() != ".pdf":
            output = output.with_suffix(".pdf")

        # Prevent overwriting source documents
        source_paths = {
            Path(path).resolve()
            for path in pdf_files
        }

        if output in source_paths:

            self.notifications.warning(
                "The output file cannot overwrite an input PDF.",
                "Invalid output location"
            )

            return

        if output.exists():

            self.notifications.warning(
                "Choose a different output filename. "
                "Existing files will not be overwritten.",
                "File already exists"
            )

            return

        # Collect encryption passwords
        passwords = self.collect_pdf_passwords(pdf_files)

        if passwords is None:
            self.notifications.info(
                "Merge cancelled.",
                "PDF merge"
            )
            return

        self.merge_button.setEnabled(False)
        self._show_progress("Merging PDF documents...")
        self.status_label.setText("Merging PDF documents...")

        self._begin_merge_diagnostics(pdf_files, output)

        worker = PDFMergeWorker(
            pdf_files,
            str(output),
            passwords,
            self
        )

        self.merge_worker = worker

        worker.finished_successfully.connect(
            self.merge_completed
        )
        worker.failed.connect(
            self.merge_failed
        )
        worker.finished.connect(
            self._on_merge_worker_finished
        )
        worker.finished.connect(
            worker.deleteLater
        )

        worker.start()

    def _on_merge_worker_finished(self) -> None:
        self.merge_worker = None
        self._restore_merge_controls()

    def _restore_merge_controls(self) -> None:
        self.merge_button.setEnabled(
            self.file_service.get_file_count() >= 2
        )
        self._hide_progress()

    def _begin_merge_diagnostics(
        self,
        pdf_files: list[str],
        output: Path
    ) -> None:
        self._merge_started_at = perf_counter()
        self._merge_memory_before = None

        logger.info(
            "Merge requested: files=%d known_pages=%d output=%s",
            len(pdf_files),
            self.file_service.get_total_pages(),
            output.name
        )

        try:
            self._merge_memory_before = self.diagnostics.log_snapshot(
                logger,
                "merge_start"
            )
        except Exception:
            logger.debug(
                "Unable to collect pre-merge diagnostics.",
                exc_info=True
            )

    def _finish_merge_diagnostics(
        self,
        outcome: str,
        result: Optional[dict] = None
    ) -> None:
        elapsed = None

        if self._merge_started_at is not None:
            elapsed = perf_counter() - self._merge_started_at

        if result and result.get("duration_seconds") is not None:
            elapsed = result["duration_seconds"]

        logger.info(
            "Merge %s: files=%s pages=%s duration=%s",
            outcome,
            result.get("total_files") if result else "unknown",
            result.get("total_pages") if result else "unknown",
            f"{elapsed:.3f}s" if elapsed is not None else "unknown"
        )

        try:
            memory_after = self.diagnostics.log_snapshot(
                logger,
                f"merge_{outcome}"
            )

            if self._merge_memory_before is not None:
                delta = self.diagnostics.memory_delta(
                    self._merge_memory_before,
                    memory_after
                )
                logger.info(
                    "Merge memory delta: RSS=%+.2f MB VMS=%+.2f MB",
                    delta["rss_mb"],
                    delta["vms_mb"]
                )
        except Exception:
            logger.debug(
                "Unable to collect post-merge diagnostics.",
                exc_info=True
            )
        finally:
            self._merge_started_at = None
            self._merge_memory_before = None

    def merge_completed(self, result):

        self._finish_merge_diagnostics("completed", result)
        self._restore_merge_controls()

        duration = result.get("duration_seconds")

        duration_text = (
            f" | Time: {duration:.2f}s"
            if isinstance(duration, (int, float))
            else ""
        )

        self.notifications.success(
            (
                f"Files merged: {result['total_files']} | "
                f"Pages: {result['total_pages']}"
                f"{duration_text} | "
                f"Saved: {result['output_path']}"
            ),
            "Merge successful"
        )
        self.status_label.setText(
            "PDF merging completed successfully."
        )

    def merge_failed(self, error_message):

        self._finish_merge_diagnostics("failed")
        self._restore_merge_controls()

        logger.warning("PDF merge reported failure to the UI.")

        self.notifications.error(
            error_message,
            "PDF merge failed"
        )
        self.status_label.setText("PDF merging failed.")

    def closeEvent(self, event):

        try:
            self.pdf_preview.shutdown()
        except Exception:
            pass

        if (
            self.merge_worker is not None
            and self.merge_worker.isRunning()
        ):
            self.merge_worker.wait()

        super().closeEvent(event)
