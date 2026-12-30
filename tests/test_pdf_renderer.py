
from pathlib import Path

import pytest
from pypdf import PdfWriter

from core.pdf_renderer import (
    DEFAULT_THUMBNAIL_HEIGHT,
    DEFAULT_THUMBNAIL_WIDTH,
    PDFRenderer
)
from utils.exceptions import (
    PDFDocumentError,
    PDFPageError,
    PDFPasswordIncorrectError,
    PDFPasswordRequiredError,
    PDFRenderError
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


@pytest.fixture
def renderer():
    return PDFRenderer()


def test_open_valid_pdf(renderer, create_pdf):

    pdf_path = create_pdf("valid.pdf", pages=3)

    info = renderer.get_document_info(str(pdf_path))

    assert info.page_count == 3
    assert info.is_encrypted is False
    assert Path(info.path) == pdf_path.resolve()


def test_get_page_count(renderer, create_pdf):

    pdf_path = create_pdf("five_pages.pdf", pages=5)

    info = renderer.get_document_info(str(pdf_path))

    assert info.page_count == 5


def test_render_first_page(renderer, create_pdf):

    pdf_path = create_pdf("first.pdf", pages=2)

    image = renderer.render_page(
        str(pdf_path),
        page_index=0,
        zoom=1.0
    )

    assert not image.isNull()
    assert image.width() > 0
    assert image.height() > 0


def test_render_last_page(renderer, create_pdf):

    pdf_path = create_pdf("last.pdf", pages=4)

    image = renderer.render_page(
        str(pdf_path),
        page_index=3,
        zoom=1.0
    )

    assert not image.isNull()
    assert image.width() > 0
    assert image.height() > 0


def test_render_thumbnail(renderer, create_pdf):

    pdf_path = create_pdf("thumbnail.pdf", pages=2)

    image = renderer.render_thumbnail(
        str(pdf_path),
        page_index=0
    )

    assert not image.isNull()
    assert image.width() <= DEFAULT_THUMBNAIL_WIDTH
    assert image.height() <= DEFAULT_THUMBNAIL_HEIGHT
    assert image.width() > 0
    assert image.height() > 0


@pytest.mark.parametrize("page_index", [-1, 1, 99])
def test_invalid_page_indexes(renderer, create_pdf, page_index):

    pdf_path = create_pdf("single.pdf", pages=1)

    with pytest.raises(PDFPageError):
        renderer.render_page(
            str(pdf_path),
            page_index=page_index
        )


def test_missing_pdf_file(renderer, tmp_path):

    missing = tmp_path / "missing.pdf"

    with pytest.raises(PDFDocumentError):
        renderer.get_document_info(str(missing))


def test_corrupted_pdf(renderer, tmp_path):

    corrupted = tmp_path / "corrupted.pdf"
    corrupted.write_bytes(b"This is not a valid PDF file")

    with pytest.raises(PDFDocumentError):
        renderer.get_document_info(str(corrupted))


def test_encrypted_pdf_without_password(renderer, create_pdf):

    pdf_path = create_pdf(
        "protected.pdf",
        pages=2,
        password="secret123"
    )

    with pytest.raises(PDFPasswordRequiredError):
        renderer.get_document_info(str(pdf_path))


def test_encrypted_pdf_with_correct_password(renderer, create_pdf):

    pdf_path = create_pdf(
        "protected.pdf",
        pages=2,
        password="secret123"
    )

    info = renderer.get_document_info(
        str(pdf_path),
        password="secret123"
    )

    assert info.page_count == 2
    assert info.is_encrypted is True

    image = renderer.render_page(
        str(pdf_path),
        page_index=0,
        password="secret123"
    )

    assert not image.isNull()


def test_encrypted_pdf_with_incorrect_password(renderer, create_pdf):

    pdf_path = create_pdf(
        "protected.pdf",
        pages=2,
        password="secret123"
    )

    with pytest.raises(PDFPasswordIncorrectError):
        renderer.get_document_info(
            str(pdf_path),
            password="wrong-password"
        )


def test_rendered_image_survives_document_close(renderer, create_pdf):

    pdf_path = create_pdf("owned_image.pdf", pages=1)

    document = renderer.open_document(str(pdf_path))
    image = document.render_page(0, zoom=1.0)
    document.close()

    assert not image.isNull()
    assert image.pixelColor(0, 0).isValid()
    assert not document.is_open


def test_document_cannot_render_after_close(renderer, create_pdf):

    pdf_path = create_pdf("closed_document.pdf", pages=1)

    document = renderer.open_document(str(pdf_path))
    document.close()

    with pytest.raises(PDFDocumentError):
        document.render_page(0, zoom=1.0)


def test_zoom_limits_are_enforced(renderer, create_pdf):

    pdf_path = create_pdf("zoom_limits.pdf", pages=1)

    with pytest.raises(PDFRenderError):
        renderer.render_page(str(pdf_path), 0, zoom=0)

    with pytest.raises(PDFRenderError):
        renderer.render_page(str(pdf_path), 0, zoom=100)
