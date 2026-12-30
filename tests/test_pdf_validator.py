
from pypdf import PdfWriter

from core.pdf_validator import validate_pdf


def test_valid_pdf(tmp_path):

    pdf_path = tmp_path / "valid.pdf"

    writer = PdfWriter()
    writer.add_blank_page(width=595, height=842)

    with pdf_path.open("wb") as file:
        writer.write(file)

    writer.close()

    valid, message, pages = validate_pdf(str(pdf_path))

    assert valid is True
    assert pages == 1


def test_invalid_extension(tmp_path):

    file_path = tmp_path / "document.txt"
    file_path.write_text("Hello")

    valid, message, pages = validate_pdf(str(file_path))

    assert valid is False
    assert "Only PDF" in message


def test_empty_file(tmp_path):

    file_path = tmp_path / "empty.pdf"
    file_path.write_bytes(b"")

    valid, message, pages = validate_pdf(str(file_path))

    assert valid is False
    assert "empty" in message.lower()


def test_encrypted_pdf_is_accepted(tmp_path):

    pdf_path = tmp_path / "protected.pdf"

    writer = PdfWriter()
    writer.add_blank_page(width=595, height=842)
    writer.encrypt("secret123")

    with pdf_path.open("wb") as file:
        writer.write(file)

    writer.close()

    valid, message, pages = validate_pdf(str(pdf_path))

    assert valid is True
    assert pages == 0


def test_missing_file_is_rejected(tmp_path):

    valid, message, pages = validate_pdf(
        str(tmp_path / "missing.pdf")
    )

    assert valid is False
    assert pages == 0
    assert "exist" in message.lower()


def test_invalid_signature_is_rejected(invalid_pdf):

    valid, message, pages = validate_pdf(str(invalid_pdf))

    assert valid is False
    assert "signature" in message.lower()


def test_corrupted_structure_is_rejected(corrupted_pdf):

    valid, _message, _pages = validate_pdf(str(corrupted_pdf))

    assert valid is False


def test_malformed_page_tree_is_rejected(malformed_page_tree_pdf):

    valid, _message, _pages = validate_pdf(
        str(malformed_page_tree_pdf)
    )

    assert valid is False


def test_truncated_pdf_is_rejected(truncated_pdf):

    valid, _message, _pages = validate_pdf(str(truncated_pdf))

    assert valid is False
