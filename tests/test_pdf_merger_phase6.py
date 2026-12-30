"""Phase 6 merge reliability, integrity and failure-recovery tests."""

from __future__ import annotations

import logging
from pathlib import Path
from time import perf_counter

import pytest
from pypdf import PdfReader

from core.pdf_integrity import verify_pdf
from core.pdf_merger import PDFMergerEngine
from services.diagnostics_service import DiagnosticsService
from services.merge_service import PDFMergeService, PDFMergeWorker
from utils.exceptions import (
    PDFEncryptionError,
    PDFOutputError,
    PDFValidationError,
)


def _passwords(*items: tuple[Path, str]) -> dict[str, str]:
    return {
        str(path.expanduser().resolve()): password
        for path, password in items
    }


def test_engine_merges_single_pdf(create_pdf, tmp_path):
    source = create_pdf("single.pdf", pages=3)
    output = tmp_path / "single_output.pdf"

    result = PDFMergerEngine().merge([str(source)], str(output))

    assert result["success"] is True
    assert result["total_files"] == 1
    assert result["total_pages"] == 3
    assert result["verified"] is True

    report = verify_pdf(output, expected_pages=3)
    assert report.valid is True


def test_service_rejects_single_pdf(create_pdf, tmp_path):
    source = create_pdf("single_service.pdf", pages=2)
    output = tmp_path / "single_service_output.pdf"

    with pytest.raises(ValueError):
        PDFMergeService().merge_files([str(source)], str(output))

    assert not output.exists()


def test_service_merges_multiple_pdfs(create_pdf, tmp_path):
    first = create_pdf("multi_first.pdf", pages=3)
    second = create_pdf("multi_second.pdf", pages=4)
    third = create_pdf("multi_third.pdf", pages=2)
    output = tmp_path / "multi_output.pdf"

    result = PDFMergeService().merge_files(
        [str(first), str(second), str(third)],
        str(output),
    )

    assert result["total_files"] == 3
    assert result["total_pages"] == 9

    report = verify_pdf(output, expected_pages=9)
    assert report.valid is True
    assert report.page_count == 9


def test_merge_preserves_page_order(create_pdf, tmp_path):
    first = create_pdf(
        "order_first.pdf",
        page_sizes=[(200, 300), (210, 310)],
    )
    second = create_pdf(
        "order_second.pdf",
        page_sizes=[(400, 500), (410, 510), (420, 520)],
    )
    output = tmp_path / "ordered.pdf"

    PDFMergerEngine().merge(
        [str(first), str(second)],
        str(output),
    )

    reader = PdfReader(output)
    dimensions = [
        (round(float(page.mediabox.width)), round(float(page.mediabox.height)))
        for page in reader.pages
    ]

    assert dimensions == [
        (200, 300),
        (210, 310),
        (400, 500),
        (410, 510),
        (420, 520),
    ]


@pytest.mark.parametrize(
    "fixture_name",
    [
        "empty_pdf",
        "invalid_pdf",
        "corrupted_pdf",
        "malformed_page_tree_pdf",
        "truncated_pdf",
    ],
)
def test_invalid_pdf_rejected(
    request,
    fixture_name,
    create_pdf,
    tmp_path,
):
    invalid = request.getfixturevalue(fixture_name)
    valid = create_pdf(f"valid_{fixture_name}.pdf", pages=2)
    output = tmp_path / f"invalid_{fixture_name}_output.pdf"

    with pytest.raises((PDFValidationError, PDFOutputError)):
        PDFMergeService().merge_files(
            [str(valid), str(invalid)],
            str(output),
        )

    assert not output.exists()


def test_missing_input_rejected(create_pdf, tmp_path):
    valid = create_pdf("missing_valid.pdf", pages=2)
    missing = tmp_path / "does_not_exist.pdf"
    output = tmp_path / "missing_output.pdf"

    with pytest.raises(PDFValidationError):
        PDFMergeService().merge_files(
            [str(valid), str(missing)],
            str(output),
        )

    assert not output.exists()


def test_encrypted_pdf_with_correct_password(create_pdf, tmp_path):
    protected = create_pdf(
        "correct_password.pdf",
        pages=3,
        password="secret123",
    )
    normal = create_pdf("correct_normal.pdf", pages=2)
    output = tmp_path / "correct_output.pdf"

    result = PDFMergeService().merge_files(
        [str(protected), str(normal)],
        str(output),
        passwords=_passwords((protected, "secret123")),
    )

    assert result["total_pages"] == 5
    assert verify_pdf(output, expected_pages=5).valid is True


def test_encrypted_pdf_with_incorrect_password(create_pdf, tmp_path):
    protected = create_pdf(
        "wrong_password.pdf",
        pages=2,
        password="secret123",
    )
    normal = create_pdf("wrong_normal.pdf", pages=1)
    output = tmp_path / "wrong_output.pdf"

    with pytest.raises(PDFEncryptionError):
        PDFMergeService().merge_files(
            [str(protected), str(normal)],
            str(output),
            passwords=_passwords((protected, "incorrect")),
        )

    assert not output.exists()


def test_encrypted_pdf_with_missing_password(create_pdf, tmp_path):
    protected = create_pdf(
        "missing_password.pdf",
        pages=2,
        password="secret123",
    )
    normal = create_pdf("missing_normal.pdf", pages=1)
    output = tmp_path / "missing_password_output.pdf"

    with pytest.raises(PDFEncryptionError):
        PDFMergeService().merge_files(
            [str(protected), str(normal)],
            str(output),
        )

    assert not output.exists()


def test_multiple_encrypted_pdfs(create_pdf, tmp_path):
    first = create_pdf(
        "encrypted_first.pdf",
        pages=2,
        password="first-pass",
    )
    second = create_pdf(
        "encrypted_second.pdf",
        pages=4,
        password="second-pass",
    )
    output = tmp_path / "multiple_encrypted.pdf"

    result = PDFMergeService().merge_files(
        [str(first), str(second)],
        str(output),
        passwords=_passwords(
            (first, "first-pass"),
            (second, "second-pass"),
        ),
    )

    assert result["total_pages"] == 6
    assert verify_pdf(output, expected_pages=6).valid is True


def test_mixed_encrypted_and_unencrypted(create_pdf, tmp_path):
    protected = create_pdf(
        "mixed_protected.pdf",
        pages=3,
        password="mixed-pass",
    )
    normal = create_pdf("mixed_normal.pdf", pages=2)
    output = tmp_path / "mixed_output.pdf"

    result = PDFMergeService().merge_files(
        [str(normal), str(protected)],
        str(output),
        passwords=_passwords((protected, "mixed-pass")),
    )

    assert result["total_pages"] == 5
    assert verify_pdf(output, expected_pages=5).valid is True


def test_existing_output_is_never_overwritten(create_pdf, tmp_path):
    first = create_pdf("protect_first.pdf", pages=1)
    second = create_pdf("protect_second.pdf", pages=1)
    output = tmp_path / "protected_output.pdf"
    original = b"Existing destination content"
    output.write_bytes(original)

    with pytest.raises(PDFOutputError):
        PDFMergeService().merge_files(
            [str(first), str(second)],
            str(output),
        )

    assert output.read_bytes() == original


def test_source_pdf_is_never_overwritten(create_pdf, tmp_path):
    first = create_pdf("source_first.pdf", pages=1)
    second = create_pdf("source_second.pdf", pages=1)
    original = first.read_bytes()

    with pytest.raises(PDFOutputError):
        PDFMergeService().merge_files(
            [str(first), str(second)],
            str(first),
        )

    assert first.read_bytes() == original


def test_duplicate_service_inputs_rejected(create_pdf, tmp_path):
    source = create_pdf("duplicate_input.pdf", pages=2)
    output = tmp_path / "duplicate_input_output.pdf"

    with pytest.raises(PDFValidationError):
        PDFMergeService().merge_files(
            [str(source), str(source)],
            str(output),
        )

    assert not output.exists()


def test_failed_merge_leaves_no_temp_or_partial_output(
    create_pdf,
    corrupted_pdf,
    tmp_path,
):
    valid = create_pdf("cleanup_valid.pdf", pages=2)
    output = tmp_path / "cleanup_output.pdf"

    with pytest.raises((PDFValidationError, PDFOutputError)):
        PDFMergeService().merge_files(
            [str(valid), str(corrupted_pdf)],
            str(output),
        )

    assert not output.exists()
    assert list(tmp_path.glob(".pdf_merger_*")) == []


def test_successful_merge_leaves_no_temp_files(create_pdf, tmp_path):
    first = create_pdf("temp_first.pdf", pages=1)
    second = create_pdf("temp_second.pdf", pages=1)
    output = tmp_path / "temp_output.pdf"

    PDFMergeService().merge_files(
        [str(first), str(second)],
        str(output),
    )

    assert output.exists()
    assert list(tmp_path.glob(".pdf_merger_*")) == []


def test_failure_recovery_allows_later_merge(
    create_pdf,
    corrupted_pdf,
    tmp_path,
):
    first = create_pdf("recovery_first.pdf", pages=2)
    second = create_pdf("recovery_second.pdf", pages=3)
    failed_output = tmp_path / "recovery_failed.pdf"
    recovered_output = tmp_path / "recovery_success.pdf"

    with pytest.raises((PDFValidationError, PDFOutputError)):
        PDFMergeService().merge_files(
            [str(first), str(corrupted_pdf)],
            str(failed_output),
        )

    result = PDFMergeService().merge_files(
        [str(first), str(second)],
        str(recovered_output),
    )

    assert result["total_pages"] == 5
    assert verify_pdf(recovered_output, expected_pages=5).valid is True


@pytest.mark.gui
def test_worker_emits_success_signal(qapp, create_pdf, tmp_path):
    first = create_pdf("worker_first.pdf", pages=2)
    second = create_pdf("worker_second.pdf", pages=3)
    output = tmp_path / "worker_output.pdf"

    worker = PDFMergeWorker([str(first), str(second)], str(output))
    successes: list[dict] = []
    failures: list[str] = []

    worker.finished_successfully.connect(successes.append)
    worker.failed.connect(failures.append)

    worker.run()

    assert not failures
    assert len(successes) == 1
    assert successes[0]["total_pages"] == 5


@pytest.mark.gui
def test_worker_emits_failure_signal(qapp, create_pdf, tmp_path):
    source = create_pdf("worker_single.pdf", pages=2)
    output = tmp_path / "worker_single_output.pdf"

    worker = PDFMergeWorker([str(source)], str(output))
    successes: list[dict] = []
    failures: list[str] = []

    worker.finished_successfully.connect(successes.append)
    worker.failed.connect(failures.append)

    worker.run()

    assert not successes
    assert len(failures) == 1
    assert "two PDF" in failures[0]
    assert not output.exists()


def test_hard_link_fallback_publishes_output(
    create_pdf,
    tmp_path,
    monkeypatch,
):
    first = create_pdf("fallback_first.pdf", pages=2)
    second = create_pdf("fallback_second.pdf", pages=3)
    output = tmp_path / "fallback_output.pdf"

    def unavailable_link(*_args, **_kwargs):
        raise OSError("hard links are not supported")

    monkeypatch.setattr(
        "core.pdf_merger.os.link",
        unavailable_link,
    )

    result = PDFMergerEngine().merge(
        [str(first), str(second)],
        str(output),
    )

    assert result["verified"] is True
    assert verify_pdf(output, expected_pages=5).valid is True
    assert list(tmp_path.glob(".pdf_merger_*")) == []


def test_fallback_failure_removes_partial_output(
    create_pdf,
    tmp_path,
    monkeypatch,
):
    first = create_pdf("fallback_fail_first.pdf", pages=1)
    second = create_pdf("fallback_fail_second.pdf", pages=1)
    output = tmp_path / "fallback_failed_output.pdf"

    def unavailable_link(*_args, **_kwargs):
        raise OSError("hard links are not supported")

    def failing_copy(source, destination, length=0):
        destination.write(b"partial")
        raise OSError("simulated copy failure")

    monkeypatch.setattr(
        "core.pdf_merger.os.link",
        unavailable_link,
    )
    monkeypatch.setattr(
        "core.pdf_merger.shutil.copyfileobj",
        failing_copy,
    )

    with pytest.raises(PDFOutputError):
        PDFMergerEngine().merge(
            [str(first), str(second)],
            str(output),
        )

    assert not output.exists()
    assert list(tmp_path.glob(".pdf_merger_*")) == []


def test_non_pdf_input_is_rejected(create_pdf, tmp_path):
    valid = create_pdf("non_pdf_valid.pdf", pages=1)
    text_file = tmp_path / "not_a_pdf.pdf"
    text_file.write_text("not a pdf", encoding="utf-8")

    with pytest.raises(PDFValidationError):
        PDFMergerEngine().merge(
            [str(valid), str(text_file)],
            str(tmp_path / "non_pdf_output.pdf"),
        )


def test_non_pdf_extension_is_rejected(create_pdf, tmp_path):
    valid = create_pdf("extension_valid.pdf", pages=1)
    text_file = tmp_path / "not_a_pdf.txt"
    text_file.write_text("plain text", encoding="utf-8")

    with pytest.raises(PDFValidationError):
        PDFMergerEngine().merge(
            [str(valid), str(text_file)],
            str(tmp_path / "extension_output.pdf"),
        )


def test_fallback_race_does_not_overwrite(
    create_pdf,
    tmp_path,
    monkeypatch,
):
    first = create_pdf("fallback_race_first.pdf", pages=1)
    second = create_pdf("fallback_race_second.pdf", pages=1)
    output = tmp_path / "fallback_race_output.pdf"
    existing = b"destination created during publication"

    def link_unavailable_then_destination_appears(source, destination):
        Path(destination).write_bytes(existing)
        raise OSError("hard links are not supported")

    monkeypatch.setattr(
        "core.pdf_merger.os.link",
        link_unavailable_then_destination_appears,
    )

    with pytest.raises(PDFOutputError):
        PDFMergerEngine().merge(
            [str(first), str(second)],
            str(output),
        )

    assert output.read_bytes() == existing
    assert list(tmp_path.glob(".pdf_merger_*")) == []


def test_zero_byte_input_is_rejected(create_pdf, tmp_path):
    valid = create_pdf("zero_valid.pdf", pages=1)
    empty = tmp_path / "zero_byte.pdf"
    empty.write_bytes(b"")

    with pytest.raises(PDFValidationError):
        PDFMergerEngine().merge(
            [str(valid), str(empty)],
            str(tmp_path / "zero_output.pdf"),
        )


def test_publication_race_does_not_overwrite(
    create_pdf,
    tmp_path,
    monkeypatch,
):
    first = create_pdf("race_first.pdf", pages=1)
    second = create_pdf("race_second.pdf", pages=1)
    output = tmp_path / "race_output.pdf"

    def existing_link(*_args, **_kwargs):
        raise FileExistsError("destination appeared")

    monkeypatch.setattr("core.pdf_merger.os.link", existing_link)

    with pytest.raises(PDFOutputError):
        PDFMergerEngine().merge(
            [str(first), str(second)],
            str(output),
        )

    assert not output.exists()
    assert list(tmp_path.glob(".pdf_merger_*")) == []


def test_failed_final_verification_removes_published_output(
    create_pdf,
    tmp_path,
    monkeypatch,
):
    first = create_pdf("final_verify_first.pdf", pages=1)
    second = create_pdf("final_verify_second.pdf", pages=1)
    output = tmp_path / "final_verify_output.pdf"

    real_verify = __import__(
        "core.pdf_merger",
        fromlist=["verify_pdf"],
    ).verify_pdf

    def fail_final(path, expected_pages=None, password=None):
        report = real_verify(
            path,
            expected_pages=expected_pages,
            password=password,
        )

        if Path(path).resolve() == output.resolve():
            return type(report)(
                valid=False,
                file_path=report.file_path,
                file_size=report.file_size,
                page_count=report.page_count,
                encrypted=report.encrypted,
                message="simulated final verification failure",
            )

        return report

    monkeypatch.setattr("core.pdf_merger.verify_pdf", fail_final)

    with pytest.raises(PDFOutputError):
        PDFMergerEngine().merge(
            [str(first), str(second)],
            str(output),
        )

    assert not output.exists()


def test_output_requires_pdf_extension(create_pdf, tmp_path):
    first = create_pdf("extension_first.pdf", pages=1)
    second = create_pdf("extension_second.pdf", pages=1)

    with pytest.raises(PDFOutputError):
        PDFMergerEngine().merge(
            [str(first), str(second)],
            str(tmp_path / "output.txt"),
        )


def test_missing_output_directory_is_rejected(create_pdf, tmp_path):
    first = create_pdf("directory_first.pdf", pages=1)
    second = create_pdf("directory_second.pdf", pages=1)
    output = tmp_path / "missing_directory" / "output.pdf"

    with pytest.raises(PDFOutputError):
        PDFMergerEngine().merge(
            [str(first), str(second)],
            str(output),
        )


def test_passwords_are_never_logged(
    caplog,
    create_pdf,
    tmp_path,
):
    password = "top-secret-password-value"
    protected = create_pdf(
        "log_protected.pdf",
        pages=2,
        password=password,
    )
    normal = create_pdf("log_normal.pdf", pages=1)
    output = tmp_path / "log_output.pdf"

    with caplog.at_level(logging.DEBUG):
        result = PDFMergeService().merge_files(
            [str(protected), str(normal)],
            str(output),
            passwords=_passwords((protected, password)),
        )

    assert result["total_pages"] == 3
    assert password not in caplog.text


@pytest.mark.slow
@pytest.mark.integration
def test_repeated_merges_stay_verified(create_pdf, tmp_path):
    sources = [
        create_pdf("repeat_first.pdf", pages=40),
        create_pdf("repeat_second.pdf", pages=60),
    ]
    diagnostics = DiagnosticsService()

    for iteration in range(3):
        output = tmp_path / f"repeat_output_{iteration + 1}.pdf"
        before = diagnostics.take_snapshot("repeat_before")
        result = PDFMergeService().merge_files(
            [str(path) for path in sources],
            str(output),
        )
        after = diagnostics.take_snapshot("repeat_after")

        report = verify_pdf(
            output,
            expected_pages=100,
        )

        assert result["total_pages"] == 100
        assert report.valid is True
        assert report.page_count == 100
        assert after["memory"]["rss_mb"] > 0
        assert before["memory"]["rss_mb"] > 0


@pytest.mark.slow
@pytest.mark.integration
def test_large_pdf_merge(create_pdf, tmp_path):
    first = create_pdf("large_first.pdf", pages=250)
    second = create_pdf("large_second.pdf", pages=250)
    output = tmp_path / "large_merged.pdf"

    diagnostics = DiagnosticsService()
    before = diagnostics.get_memory_usage()
    started = perf_counter()

    result = PDFMergeService().merge_files(
        [str(first), str(second)],
        str(output),
    )

    duration = perf_counter() - started
    after = diagnostics.get_memory_usage()

    report = verify_pdf(output, expected_pages=500)

    assert result["total_pages"] == 500
    assert report.valid is True
    assert report.page_count == 500

    print(
        "Large merge benchmark: "
        f"duration={duration:.3f}s "
        f"rss_before={before['rss_mb']:.2f}MB "
        f"rss_after={after['rss_mb']:.2f}MB "
        f"rss_delta={after['rss_mb'] - before['rss_mb']:+.2f}MB"
    )
