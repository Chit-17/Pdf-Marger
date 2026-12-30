"""Shared pytest fixtures and PDF generators."""

from __future__ import annotations

from pathlib import Path
from typing import Iterable, Optional

import pytest
from pypdf import PdfWriter


@pytest.fixture
def create_pdf(tmp_path):
    """Factory fixture for creating temporary PDF files.

    Usage:
        path = create_pdf("sample.pdf", 5)

        path = create_pdf(
            "mixed.pdf",
            page_sizes=[(595, 842), (842, 595)],
        )
    """

    def _create(
        filename: str = "sample.pdf",
        pages: int = 3,
        password: Optional[str] = None,
        page_sizes: Optional[Iterable[tuple[int, int]]] = None,
    ) -> Path:
        path = tmp_path / filename
        writer = PdfWriter()

        if page_sizes is not None:
            for width, height in page_sizes:
                writer.add_blank_page(width=width, height=height)
        else:
            for _ in range(pages):
                writer.add_blank_page(width=612, height=792)

        if password:
            writer.encrypt(password)

        with path.open("wb") as file:
            writer.write(file)

        writer.close()

        return path

    return _create


@pytest.fixture
def invalid_pdf(tmp_path):
    """Create a text file with a .pdf extension."""

    path = tmp_path / "invalid.pdf"
    path.write_text(
        "This is not a valid PDF document.",
        encoding="utf-8",
    )

    return path


@pytest.fixture
def empty_pdf(tmp_path):
    """Create an empty file."""

    path = tmp_path / "empty.pdf"
    path.write_bytes(b"")

    return path


@pytest.fixture
def corrupted_pdf(tmp_path):
    """Create a file with a PDF signature but unreadable structure."""

    path = tmp_path / "corrupted.pdf"
    path.write_bytes(
        b"%PDF-1.4\n"
        b"1 0 obj\n"
        b"<< /Type /Catalog >>\n"
        b"endobj\n"
        b"trailer\n"
        b"<< /Root 1 0 R >>\n"
        b"%%EOF\n"
    )

    return path


@pytest.fixture
def malformed_page_tree_pdf(create_pdf):
    """Create a PDF whose page tree type marker is corrupted."""

    source = create_pdf("malformed_source.pdf", pages=2)
    data = source.read_bytes()

    # pypdf writes "/Type /Pages" for the page tree root.
    malformed = data.replace(b"/Type /Pages", b"/Type /Xages")

    path = source.with_name("malformed_pages.pdf")
    path.write_bytes(malformed)

    return path


@pytest.fixture
def truncated_pdf(create_pdf):
    """Create a truncated PDF that retains a valid header."""

    source = create_pdf("truncated_source.pdf", pages=3)
    data = source.read_bytes()

    path = source.with_name("truncated.pdf")
    path.write_bytes(data[: max(10, len(data) // 2)])

    return path


@pytest.fixture
def duplicate_content_pdfs(create_pdf, tmp_path):
    """Create two distinct files with identical PDF content."""

    first = create_pdf("first_copy.pdf", pages=2)
    second = tmp_path / "second_copy.pdf"
    second.write_bytes(first.read_bytes())

    return first, second
