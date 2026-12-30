
from pathlib import Path

import pytest
from pypdf import PdfReader, PdfWriter

from core.pdf_merger import PDFMergerEngine
from utils.exceptions import (
    PDFOutputError,
    PDFValidationError,
    PDFEncryptionError
)


@pytest.fixture
def create_pdf(tmp_path):

    def _create(name, pages=1, password=None):

        path = tmp_path / name

        writer = PdfWriter()

        for _ in range(pages):
            writer.add_blank_page(
                width=595,
                height=842
            )

        if password:
            writer.encrypt(password)

        with path.open("wb") as file:
            writer.write(file)

        writer.close()

        return path

    return _create


def test_merge_two_pdfs(tmp_path, create_pdf):

    pdf1 = create_pdf("first.pdf", pages=2)
    pdf2 = create_pdf("second.pdf", pages=3)

    output = tmp_path / "merged.pdf"

    engine = PDFMergerEngine()

    result = engine.merge(
        [str(pdf1), str(pdf2)],
        str(output)
    )

    assert result["success"] is True
    assert result["total_files"] == 2
    assert result["total_pages"] == 5
    assert output.exists()

    reader = PdfReader(str(output))

    assert len(reader.pages) == 5


def test_empty_file_list(tmp_path):

    engine = PDFMergerEngine()

    with pytest.raises(Exception):
        engine.merge(
            [],
            str(tmp_path / "merged.pdf")
        )


def test_corrupted_pdf(tmp_path):

    corrupted = tmp_path / "corrupted.pdf"

    corrupted.write_bytes(
        b"This is not a valid PDF"
    )

    engine = PDFMergerEngine()

    with pytest.raises(PDFValidationError):
        engine.merge(
            [str(corrupted)],
            str(tmp_path / "merged.pdf")
        )


def test_password_protected_pdf(
    tmp_path,
    create_pdf
):

    protected = create_pdf(
        "protected.pdf",
        pages=2,
        password="secret123"
    )

    engine = PDFMergerEngine()

    with pytest.raises(PDFEncryptionError):
        engine.merge(
            [str(protected)],
            str(tmp_path / "merged.pdf")
        )


def test_merge_encrypted_pdf(
    tmp_path,
    create_pdf
):

    protected = create_pdf(
        "protected.pdf",
        pages=2,
        password="secret123"
    )

    normal = create_pdf(
        "normal.pdf",
        pages=1
    )

    output = tmp_path / "merged.pdf"

    engine = PDFMergerEngine()

    result = engine.merge(
        [str(protected), str(normal)],
        str(output),
        passwords={
            str(protected.resolve()): "secret123"
        }
    )

    assert result["success"] is True
    assert result["total_pages"] == 3


def test_prevent_source_overwrite(
    tmp_path,
    create_pdf
):

    source = create_pdf("source.pdf")

    original_content = source.read_bytes()

    engine = PDFMergerEngine()

    with pytest.raises(PDFOutputError):
        engine.merge(
            [str(source)],
            str(source)
        )

    assert source.read_bytes() == original_content


def test_prevent_existing_output_overwrite(
    tmp_path,
    create_pdf
):

    source = create_pdf("source.pdf")

    output = tmp_path / "existing.pdf"
    output.write_bytes(b"Existing content")

    engine = PDFMergerEngine()

    with pytest.raises(PDFOutputError):
        engine.merge(
            [str(source)],
            str(output)
        )

    assert output.read_bytes() == b"Existing content"
