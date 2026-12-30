"""PDF structural integrity verification.

The verifier is intentionally independent of the merge implementation so the
same checks can be used for inputs, temporary outputs and final published
files. Structural verification does not guarantee that every PDF feature
(forms, annotations, digital signatures) survives a merge.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from pypdf import PdfReader

PDF_SIGNATURE = b"%PDF-"
SIGNATURE_SEARCH_LIMIT = 1024


@dataclass(frozen=True)
class PDFIntegrityReport:
    """Result of a PDF integrity check."""

    valid: bool
    file_path: str
    file_size: int
    page_count: int
    encrypted: bool
    message: str


def verify_pdf(
    file_path: str | Path,
    expected_pages: Optional[int] = None,
    password: Optional[str] = None,
) -> PDFIntegrityReport:
    """Verify that a PDF file is readable and structurally sound.

    Args:
        file_path: PDF file to verify.
        expected_pages: Optional expected page count.
        password: Password for encrypted PDFs.

    Returns:
        A :class:`PDFIntegrityReport` describing the result.
    """

    path = Path(file_path)
    file_size = 0

    try:
        if not path.exists():
            return _report(
                False, path, 0, 0, False,
                "PDF file does not exist."
            )

        if not path.is_file():
            return _report(
                False, path, 0, 0, False,
                "The supplied path is not a file."
            )

        file_size = path.stat().st_size

        if file_size == 0:
            return _report(
                False, path, 0, 0, False,
                "PDF file is empty."
            )

        with path.open("rb") as file:
            header = file.read(SIGNATURE_SEARCH_LIMIT)

        if PDF_SIGNATURE not in header:
            return _report(
                False, path, file_size, 0, False,
                "Invalid PDF file signature."
            )

        with path.open("rb") as file:
            reader = PdfReader(file, strict=True)

            encrypted = bool(reader.is_encrypted)

            if encrypted:
                if not password:
                    return _report(
                        False, path, file_size, 0, True,
                        "Password required for encrypted PDF."
                    )

                if not reader.decrypt(password):
                    return _report(
                        False, path, file_size, 0, True,
                        "Incorrect PDF password."
                    )

            # Accessing pages forces pypdf to parse the page tree.
            page_count = len(reader.pages)

            if page_count < 1:
                return _report(
                    False, path, file_size, page_count, encrypted,
                    "PDF does not contain any pages."
                )

            if (
                expected_pages is not None
                and page_count != expected_pages
            ):
                return _report(
                    False, path, file_size, page_count, encrypted,
                    (
                        f"Page count mismatch. "
                        f"Expected {expected_pages}, "
                        f"found {page_count}."
                    )
                )

            # Check that every page object can be accessed.
            for page in reader.pages:
                _ = page.mediabox

        return _report(
            True, path, file_size, page_count, encrypted,
            "PDF integrity verification successful."
        )

    except Exception as error:
        return _report(
            False,
            path,
            file_size,
            0,
            False,
            f"PDF verification failed: {error}"
        )


def _report(
    valid: bool,
    path: Path,
    file_size: int,
    page_count: int,
    encrypted: bool,
    message: str,
) -> PDFIntegrityReport:
    return PDFIntegrityReport(
        valid=valid,
        file_path=str(path),
        file_size=file_size,
        page_count=page_count,
        encrypted=encrypted,
        message=message,
    )
