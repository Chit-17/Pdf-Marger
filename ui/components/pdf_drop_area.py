
from PySide6.QtWidgets import QFrame, QVBoxLayout, QLabel, QPushButton
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QDragEnterEvent, QDragMoveEvent, QDropEvent


class PDFDropArea(QFrame):

    files_dropped = Signal(list)

    def __init__(self, parent=None):
        super().__init__(parent)

        self.setObjectName("upload_frame")
        self.setAcceptDrops(True)
        self.setMinimumHeight(90)

        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.setSpacing(10)

        self.title = QLabel("Drag and drop PDF files here")
        self.title.setObjectName("upload_title")
        self.title.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.subtitle = QLabel("Or browse files from your computer")
        self.subtitle.setObjectName("upload_subtitle")
        self.subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.browse_button = QPushButton("Browse PDFs")
        self.browse_button.setObjectName("primary_button")

        layout.addWidget(self.title)
        layout.addWidget(self.subtitle)
        layout.addWidget(self.browse_button)

    def dragEnterEvent(self, event: QDragEnterEvent):

        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event: QDragMoveEvent):

        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event: QDropEvent):

        if not event.mimeData().hasUrls():
            event.ignore()
            return

        file_paths = [
            url.toLocalFile()
            for url in event.mimeData().urls()
            if url.isLocalFile()
        ]

        self.files_dropped.emit(file_paths)

        event.acceptProposedAction()
