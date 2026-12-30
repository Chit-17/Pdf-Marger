"""PDF validation used when files are added to the merge queue."""

from __future__ import annotations

from pathlib import Path

from pypdf import PdfReader

PDF_SIGNATURE = b"%PDF-"
SIGNATURE_SEARCH_LIMIT = 1024


def validate_pdf(file_path: str | Path) -> tuple[bool, str, int]:
    """Validate a PDF without requiring a password.

    Returns:
        ``(is_valid, message, page_count)``. Encrypted PDFs are considered
        queueable and return ``page_count == 0`` because their page tree is
        unavailable until decrypted.
    """

    path = Path(file_path)

    try:
        if not path.exists():
            return False, "File does not exist.", 0

        if path.suffix.lower() != ".pdf":
            return False, "Only PDF files are supported.", 0

        if not path.is_file():
            return False, "Selected path is not a file.", 0

        if path.stat().st_size == 0:
            return False, "PDF file is empty.", 0

    except OSError as error:
        return False, f"Cannot access the selected file: {error}", 0

    try:
        with path.open("rb") as file:
            header = file.read(SIGNATURE_SEARCH_LIMIT)

        if PDF_SIGNATURE not in header:
            return (
                False,
                "Invalid PDF signature. The file is not a PDF document.",
                0,
            )

        with path.open("rb") as file:
            reader = PdfReader(file, strict=False)

            if reader.is_encrypted:
                return True, "Password-protected PDF.", 0

            page_count = len(reader.pages)

            if page_count == 0:
                return False, "PDF contains no pages.", 0

            return True, "Valid PDF file.", page_count

    except Exception as error:
        return False, f"Invalid or corrupted PDF: {error}", 0
