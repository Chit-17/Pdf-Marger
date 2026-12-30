
from PySide6.QtWidgets import QListWidget
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QDropEvent


class PDFFileList(QListWidget):

    external_files_dropped = Signal(list)
    order_changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)

        self.setSelectionMode(
            QListWidget.SelectionMode.ExtendedSelection
        )

        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDropIndicatorShown(True)

        self.setDragDropMode(
            QListWidget.DragDropMode.DragDrop
        )

        self.setDefaultDropAction(
            Qt.DropAction.MoveAction
        )

        self.setDragDropOverwriteMode(False)

        self.setAlternatingRowColors(True)

    def dragEnterEvent(self, event):

        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dragMoveEvent(self, event):

        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            super().dragMoveEvent(event)

    def dropEvent(self, event: QDropEvent):

        if event.mimeData().hasUrls():

            file_paths = [
                url.toLocalFile()
                for url in event.mimeData().urls()
                if url.isLocalFile()
            ]

            self.external_files_dropped.emit(file_paths)

            event.acceptProposedAction()
            return

        # Internal reordering
        super().dropEvent(event)

        self.order_changed.emit()
