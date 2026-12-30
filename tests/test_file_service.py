"""Tests for ordered PDF queue management and duplicate detection."""

from __future__ import annotations

import os

import pytest

from services.file_service import PDFFileService


def test_add_files_preserves_order(create_pdf):
    service = PDFFileService()
    first = create_pdf("queue_first.pdf", pages=2)
    second = create_pdf("queue_second.pdf", pages=3)

    results = service.add_files([str(first), str(second)])

    assert all(result["success"] for result in results)
    assert [item["name"] for item in service.get_files()] == [
        "queue_first.pdf",
        "queue_second.pdf",
    ]
    assert service.get_total_pages() == 5


def test_repeated_addition_is_rejected(create_pdf):
    service = PDFFileService()
    source = create_pdf("repeated.pdf", pages=1)

    first = service.add_files([str(source)])
    second = service.add_files([str(source)])

    assert first[0]["success"] is True
    assert second[0]["success"] is False
    assert "already" in second[0]["message"].lower()
    assert service.get_file_count() == 1


def test_duplicate_in_single_call_is_rejected(create_pdf):
    service = PDFFileService()
    source = create_pdf("single_call_duplicate.pdf", pages=1)

    results = service.add_files([str(source), str(source)])

    assert results[0]["success"] is True
    assert results[1]["success"] is False
    assert service.get_file_count() == 1


def test_different_path_representations_are_duplicates(create_pdf):
    service = PDFFileService()
    source = create_pdf("representations.pdf", pages=1)

    dotted = str(source.parent / "." / source.name)
    forward_slashes = str(source).replace("\\", "/")

    service.add_files([str(source)])

    assert service.contains_file(dotted) is True
    assert service.contains_file(forward_slashes) is True

    results = service.add_files([dotted, forward_slashes])

    assert all(result["success"] is False for result in results)
    assert service.get_file_count() == 1


@pytest.mark.skipif(
    os.name != "nt",
    reason="Case-insensitive path comparison is Windows-specific.",
)
def test_case_differences_are_duplicates(create_pdf):
    service = PDFFileService()
    source = create_pdf("case_test.pdf", pages=1)
    service.add_files([str(source)])

    assert service.contains_file(str(source).upper()) is True


def test_identical_content_different_files_are_allowed(
    duplicate_content_pdfs,
):
    service = PDFFileService()
    first, second = duplicate_content_pdfs

    results = service.add_files([str(first), str(second)])

    assert all(result["success"] for result in results)
    assert service.get_file_count() == 2


def test_invalid_and_empty_files_are_rejected(
    invalid_pdf,
    empty_pdf,
):
    service = PDFFileService()

    results = service.add_files([str(invalid_pdf), str(empty_pdf)])

    assert all(result["success"] is False for result in results)
    assert service.get_file_count() == 0


def test_missing_file_is_rejected(tmp_path):
    service = PDFFileService()
    missing = tmp_path / "not_here.pdf"

    results = service.add_files([str(missing)])

    assert results[0]["success"] is False
    assert service.get_file_count() == 0


def test_encrypted_file_is_accepted(create_pdf):
    service = PDFFileService()
    source = create_pdf(
        "queue_encrypted.pdf",
        pages=2,
        password="secret123",
    )

    results = service.add_files([str(source)])

    assert results[0]["success"] is True

    info = service.get_files()[0]
    assert info["is_encrypted"] is True
    assert info["pages"] == 0


def test_remove_and_clear_files(create_pdf):
    service = PDFFileService()
    first = create_pdf("remove_first.pdf", pages=1)
    second = create_pdf("remove_second.pdf", pages=1)
    third = create_pdf("remove_third.pdf", pages=1)

    service.add_files([str(first), str(second), str(third)])
    service.remove_files([0, 2, 99])

    assert [item["name"] for item in service.get_files()] == [
        "remove_second.pdf"
    ]

    service.clear_files()
    assert service.get_file_count() == 0
