"""PDF merging engine.

The engine validates inputs, merges into a temporary file in the destination
directory, verifies the result, and publishes it without ever overwriting an
existing destination.
"""

from __future__ import annotations

import logging
import os
import shutil
from contextlib import ExitStack
from pathlib import Path
from tempfile import NamedTemporaryFile
from time import perf_counter
from typing import Optional

from pypdf import PdfReader, PdfWriter

from core.pdf_integrity import verify_pdf
from utils.exceptions import (
    PDFEncryptionError,
    PDFMergeError,
    PDFOutputError,
    PDFValidationError,
)

logger = logging.getLogger(__name__)

PDF_SIGNATURE = b"%PDF-"
SIGNATURE_SEARCH_LIMIT = 1024


class PDFMergerEngine:
    """Merge PDF documents into a new, verified output file."""

    def merge(
        self,
        pdf_files: list[str],
        output_path: str,
        passwords: Optional[dict[str, str]] = None,
    ) -> dict:
        """Merge ``pdf_files`` into ``output_path``.

        A single input file is allowed at the engine level. The application
        service layer enforces the minimum of two files for user-facing
        merges.
        """

        if not pdf_files:
            raise PDFMergeError("No PDF files selected.")

        passwords = passwords or {}
        started_at = perf_counter()

        output = Path(output_path).expanduser().resolve()

        self._validate_output_path(output, pdf_files)

        temp_path: Optional[Path] = None
        published = False
        success = False
        total_pages = 0

        writer = PdfWriter()

        logger.info(
            "Merge started: files=%d output=%s",
            len(pdf_files),
            output.name,
        )

        try:
            with ExitStack() as stack:
                for file_path in pdf_files:
                    source = Path(file_path).expanduser().resolve()

                    if not source.is_file():
                        raise PDFValidationError(
                            f"File does not exist: {source.name}"
                        )

                    if source.suffix.lower() != ".pdf":
                        raise PDFValidationError(
                            f"Not a PDF file: {source.name}"
                        )

                    if source.stat().st_size == 0:
                        raise PDFValidationError(
                            f"Empty PDF: {source.name}"
                        )

                    self._validate_signature(source)

                    try:
                        stream = stack.enter_context(
                            source.open("rb")
                        )
                        reader = PdfReader(stream, strict=True)

                        if reader.is_encrypted:
                            password = passwords.get(
                                str(source),
                                "",
                            )

                            if not password:
                                raise PDFEncryptionError(
                                    f"Password required: {source.name}"
                                )

                            if not reader.decrypt(password):
                                raise PDFEncryptionError(
                                    f"Incorrect password: {source.name}"
                                )

                        page_count = len(reader.pages)

                        if page_count == 0:
                            raise PDFValidationError(
                                f"No pages found: {source.name}"
                            )

                        writer.append(reader)
                        total_pages += page_count

                    except (
                        PDFValidationError,
                        PDFEncryptionError,
                    ):
                        raise

                    except Exception as error:
                        raise PDFValidationError(
                            f"Cannot process {source.name}: {error}"
                        ) from error

                with NamedTemporaryFile(
                    mode="wb",
                    suffix=".pdf",
                    prefix=".pdf_merger_",
                    dir=output.parent,
                    delete=False,
                ) as temp_file:
                    temp_path = Path(temp_file.name)

                    writer.write(temp_file)
                    temp_file.flush()
                    os.fsync(temp_file.fileno())

            self._verify_temp_output(temp_path, total_pages)

            self._publish(temp_path, output)
            published = True

            self._verify_final_output(
                output,
                total_pages,
                pdf_files,
            )

            temp_path.unlink(missing_ok=True)
            temp_path = None
            success = True

            duration = perf_counter() - started_at

            logger.info(
                "Merge completed: files=%d pages=%d duration=%.3fs",
                len(pdf_files),
                total_pages,
                duration,
            )

            return {
                "success": True,
                "output_path": str(output),
                "total_files": len(pdf_files),
                "total_pages": total_pages,
                "duration_seconds": round(duration, 3),
                "verified": True,
                "message": "PDFs merged successfully.",
            }

        except PDFMergeError:
            raise

        except FileExistsError as error:
            raise PDFOutputError(
                "Output file already exists."
            ) from error

        except Exception as error:
            raise PDFMergeError(
                f"PDF merging failed: {error}"
            ) from error

        finally:
            writer.close()

            if temp_path is not None:
                try:
                    temp_path.unlink(missing_ok=True)
                except OSError:
                    logger.warning(
                        "Unable to remove temporary merge file: %s",
                        temp_path.name,
                    )

            if published and not success:
                try:
                    output.unlink(missing_ok=True)
                except OSError:
                    logger.warning(
                        "Unable to remove unverified output: %s",
                        output.name,
                    )

    # ------------------------------------------------------------------
    # Validation and publication helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _validate_output_path(
        output: Path,
        pdf_files: list[str],
    ) -> None:
        if output.suffix.lower() != ".pdf":
            raise PDFOutputError(
                "Output filename must end with .pdf."
            )

        input_paths = {
            Path(path).expanduser().resolve()
            for path in pdf_files
        }

        if output in input_paths:
            raise PDFOutputError(
                "Output file cannot overwrite a source PDF."
            )

        if not output.parent.is_dir():
            raise PDFOutputError(
                "Output directory does not exist."
            )

        if output.exists():
            raise PDFOutputError("Output file already exists.")

    @staticmethod
    def _validate_signature(source: Path) -> None:
        try:
            with source.open("rb") as file:
                header = file.read(SIGNATURE_SEARCH_LIMIT)
        except OSError as error:
            raise PDFValidationError(
                f"Cannot read {source.name}: {error}"
            ) from error

        if PDF_SIGNATURE not in header:
            raise PDFValidationError(
                f"Invalid PDF signature: {source.name}"
            )

    @staticmethod
    def _verify_temp_output(
        temp_path: Optional[Path],
        total_pages: int,
    ) -> None:
        if temp_path is None or not temp_path.exists():
            raise PDFOutputError(
                "Generated PDF was not written to disk."
            )

        report = verify_pdf(
            temp_path,
            expected_pages=total_pages,
        )

        if not report.valid:
            raise PDFOutputError(
                "Generated PDF failed verification: "
                f"{report.message}"
            )

    @staticmethod
    def _verify_final_output(
        output: Path,
        total_pages: int,
        pdf_files: list[str],
    ) -> None:
        report = verify_pdf(
            output,
            expected_pages=total_pages,
        )

        if not report.valid:
            raise PDFOutputError(
                "Published PDF failed verification: "
                f"{report.message}"
            )

        if report.page_count != total_pages:
            raise PDFOutputError(
                "Published PDF page count does not match."
            )

        logger.info(
            "Output verified: files=%d pages=%d size=%d bytes",
            len(pdf_files),
            report.page_count,
            report.file_size,
        )

    def _publish(self, temp_path: Path, output: Path) -> None:
        """Publish the temporary file without replacing existing output.

        A hard link is used first because it is atomic and cannot replace an
        existing file. Filesystems without hard-link support (for example
        some FAT/exFAT volumes) fall back to an exclusive-create copy.
        """

        try:
            os.link(temp_path, output)
            return

        except FileExistsError as error:
            raise PDFOutputError(
                "Output file already exists."
            ) from error

        except OSError as link_error:
            if output.exists():
                raise PDFOutputError(
                    "Output file already exists."
                ) from link_error

            logger.warning(
                "Hard-link publication unavailable (%s); "
                "falling back to exclusive copy.",
                link_error,
            )

        try:
            self._publish_without_overwrite(temp_path, output)
        except PDFOutputError:
            raise
        except OSError as error:
            raise PDFOutputError(
                f"Unable to publish output file: {error}"
            ) from error

    @staticmethod
    def _publish_without_overwrite(
        temp_path: Path,
        output: Path,
    ) -> None:
        flags = (
            os.O_CREAT
            | os.O_EXCL
            | os.O_WRONLY
            | getattr(os, "O_BINARY", 0)
        )

        try:
            descriptor = os.open(output, flags, 0o666)
        except FileExistsError as error:
            raise PDFOutputError(
                "Output file already exists."
            ) from error
        except OSError as error:
            raise PDFOutputError(
                f"Unable to create output file: {error}"
            ) from error

        try:
            with os.fdopen(descriptor, "wb") as destination:
                with temp_path.open("rb") as source:
                    shutil.copyfileobj(
                        source,
                        destination,
                        length=1024 * 1024,
                    )

                destination.flush()
                os.fsync(destination.fileno())

        except Exception:
            # Never leave a partial destination behind after a failed
            # exclusive-copy publication.
            try:
                output.unlink(missing_ok=True)
            except OSError:
                pass
            raise
