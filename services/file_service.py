"""PDF file queue management.

The service owns the ordered list of PDFs selected for merging. It performs
validation and duplicate detection, but leaves rendering and merging to the
dedicated engines.
"""

from __future__ import annotations

from pathlib import Path
from typing import Iterable

from core.pdf_validator import validate_pdf
from utils.file_identity import normalize_file_path


class PDFFileService:
    """Manage the ordered queue of validated PDF files."""

    def __init__(self) -> None:
        self.files: list[dict] = []

    def add_files(self, file_paths: Iterable[str | Path]) -> list[dict]:
        """Validate and append PDF files, preserving the input order.

        Each result is a dictionary with ``path``, ``success`` and
        ``message`` keys. Duplicate or invalid files are reported instead
        of being appended.
        """

        results: list[dict] = []

        for file_path in file_paths:
            path = Path(file_path)

            try:
                normalized_path = normalize_file_path(path)
            except (OSError, ValueError):
                results.append(
                    self._failure(path, "Invalid file path.")
                )
                continue

            if self.contains_file(path):
                results.append(
                    self._failure(path, "File already added.")
                )
                continue

            valid, message, page_count = validate_pdf(str(path))

            if not valid:
                results.append(self._failure(path, message))
                continue

            try:
                resolved_path = path.resolve()
                size = resolved_path.stat().st_size
            except OSError as error:
                results.append(
                    self._failure(
                        path,
                        f"Cannot access the selected file: {error}"
                    )
                )
                continue

            file_info = {
                "path": str(resolved_path),
                "name": resolved_path.name,
                "size": size,
                "pages": page_count,
                # validate_pdf reports encrypted documents with 0 pages,
                # because their page tree is unavailable until decrypted.
                "is_encrypted": page_count == 0,
                "normalized_path": normalized_path,
            }

            self.files.append(file_info)

            results.append(
                {
                    "path": str(path),
                    "success": True,
                    "message": "PDF added successfully.",
                }
            )

        return results

    def remove_files(self, indexes: Iterable[int]) -> None:
        """Remove files by index, safely handling out-of-range values."""

        for index in sorted(set(indexes), reverse=True):
            if 0 <= index < len(self.files):
                self.files.pop(index)

    def clear_files(self) -> None:
        """Remove every file from the queue."""

        self.files.clear()

    def get_files(self) -> list[dict]:
        """Return the ordered queue."""

        return self.files

    def get_file_count(self) -> int:
        """Return the number of queued PDF files."""

        return len(self.files)

    def get_total_pages(self) -> int:
        """Return the known page total for unencrypted queued files."""

        return sum(file["pages"] for file in self.files)

    def contains_file(self, file_path: str | Path) -> bool:
        """Return whether a PDF is already queued.

        Comparison uses normalized absolute paths so different textual
        representations of the same file are treated as duplicates.
        """

        try:
            target = normalize_file_path(file_path)
        except (OSError, ValueError):
            return False

        return any(
            normalize_file_path(item["path"]) == target
            for item in self.files
        )

    @staticmethod
    def _failure(path: Path, message: str) -> dict:
        return {
            "path": str(path),
            "success": False,
            "message": message,
        }
