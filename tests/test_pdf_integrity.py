
from core.pdf_integrity import verify_pdf


def test_valid_pdf(create_pdf):
    path = create_pdf("valid.pdf", pages=3)

    report = verify_pdf(path)

    assert report.valid is True
    assert report.page_count == 3


def test_expected_page_count(create_pdf):
    path = create_pdf("expected.pdf", pages=5)

    report = verify_pdf(
        path,
        expected_pages=5,
    )

    assert report.valid is True


def test_incorrect_expected_page_count(create_pdf):
    path = create_pdf("wrong_count.pdf", pages=5)

    report = verify_pdf(
        path,
        expected_pages=10,
    )

    assert report.valid is False
    assert "Page count mismatch" in report.message


def test_invalid_pdf(invalid_pdf):
    report = verify_pdf(invalid_pdf)

    assert report.valid is False


def test_empty_pdf(empty_pdf):
    report = verify_pdf(empty_pdf)

    assert report.valid is False
    assert report.file_size == 0


def test_missing_pdf(tmp_path):
    path = tmp_path / "missing.pdf"

    report = verify_pdf(path)

    assert report.valid is False


def test_encrypted_pdf_requires_password(create_pdf):
    path = create_pdf(
        "encrypted.pdf",
        pages=3,
        password="secret123",
    )

    report = verify_pdf(path)

    assert report.valid is False
    assert report.encrypted is True


def test_encrypted_pdf_correct_password(create_pdf):
    path = create_pdf(
        "encrypted_correct.pdf",
        pages=3,
        password="secret123",
    )

    report = verify_pdf(
        path,
        password="secret123",
    )

    assert report.valid is True
    assert report.page_count == 3


def test_encrypted_pdf_wrong_password(create_pdf):
    path = create_pdf(
        "encrypted_wrong.pdf",
        pages=3,
        password="secret123",
    )

    report = verify_pdf(
        path,
        password="wrongpassword",
    )

    assert report.valid is False
    assert report.encrypted is True
    assert "secret123" not in report.message


def test_invalid_signature_is_reported(invalid_pdf):
    report = verify_pdf(invalid_pdf)

    assert report.valid is False
    assert "signature" in report.message.lower()


def test_corrupted_structure_is_reported(corrupted_pdf):
    report = verify_pdf(corrupted_pdf)

    assert report.valid is False


def test_malformed_page_tree_is_reported(malformed_page_tree_pdf):
    report = verify_pdf(malformed_page_tree_pdf)

    assert report.valid is False


def test_truncated_pdf_is_reported(truncated_pdf):
    report = verify_pdf(truncated_pdf)

    assert report.valid is False


def test_directory_is_rejected(tmp_path):
    report = verify_pdf(tmp_path)

    assert report.valid is False


def test_encrypted_expected_page_count(create_pdf):
    path = create_pdf(
        "encrypted_expected.pdf",
        pages=4,
        password="secret123",
    )

    report = verify_pdf(
        path,
        expected_pages=4,
        password="secret123",
    )

    assert report.valid is True
    assert report.page_count == 4
    assert report.encrypted is True
