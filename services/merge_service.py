"""Merge service and background worker."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QThread, Signal

from core.pdf_merger import PDFMergerEngine
from utils.exceptions import PDFMergeError, PDFValidationError

logger = logging.getLogger(__name__)


class PDFMergeService:
    """Application service enforcing user-facing merge rules."""

    def __init__(self, engine: Optional[PDFMergerEngine] = None) -> None:
        self.engine = engine or PDFMergerEngine()

    def merge_files(
        self,
        pdf_files: list[str],
        output_path: str,
        passwords: Optional[dict[str, str]] = None,
    ) -> dict:
        """Merge two or more PDFs into a new output file.

        The engine itself supports a single input for testing and reuse; the
        desktop application requires at least two files.
        """

        if len(pdf_files) < 2:
            raise ValueError(
                "Please select at least two PDF files."
            )

        normalized_files = [
            str(Path(path).expanduser().resolve())
            for path in pdf_files
        ]

        if len(set(normalized_files)) != len(normalized_files):
            raise PDFValidationError(
                "The same PDF file cannot be selected more than once."
            )

        return self.engine.merge(
            pdf_files=normalized_files,
            output_path=output_path,
            passwords=passwords,
        )


class PDFMergeWorker(QThread):
    """Run a merge outside the GUI thread and report the outcome."""

    finished_successfully = Signal(dict)
    failed = Signal(str)

    def __init__(
        self,
        pdf_files: list[str],
        output_path: str,
        passwords: Optional[dict[str, str]] = None,
        parent=None,
    ) -> None:
        super().__init__(parent)

        self.pdf_files = pdf_files
        self.output_path = output_path
        self.passwords = passwords or {}

    def run(self) -> None:
        try:
            service = PDFMergeService()

            result = service.merge_files(
                pdf_files=self.pdf_files,
                output_path=self.output_path,
                passwords=self.passwords,
            )

            self.finished_successfully.emit(result)

        except PDFMergeError as error:
            logger.warning("PDF merge failed: %s", error)
            self.failed.emit(str(error))

        except Exception as error:
            logger.exception("Unexpected PDF merge failure.")
            self.failed.emit(str(error))
