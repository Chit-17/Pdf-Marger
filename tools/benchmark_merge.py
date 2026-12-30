r"""Repeatable Phase 6 merge and preview memory benchmark.

Run from the project root:

    .\.venv\Scripts\python.exe -m tools.benchmark_merge --pages 250

The script creates temporary PDFs, merges them, verifies the output and
prints JSON measurements. It never writes into the source tree unless
``--json`` is supplied.
"""

from __future__ import annotations

import argparse
import gc
import json
import tempfile
from pathlib import Path
from time import perf_counter

from pypdf import PdfWriter

from core.pdf_integrity import verify_pdf
from core.pdf_renderer import PDFRenderer
from services.diagnostics_service import DiagnosticsService
from services.merge_service import PDFMergeService


def create_blank_pdf(path: Path, pages: int) -> None:
    writer = PdfWriter()

    for _ in range(pages):
        writer.add_blank_page(width=612, height=792)

    with path.open("wb") as file:
        writer.write(file)

    writer.close()


def measure_preview(
    pdf_path: Path,
    pages: int,
    renderer: PDFRenderer,
) -> dict:
    started = perf_counter()
    document = renderer.open_document(str(pdf_path))

    try:
        rendered = min(pages, document.page_count)

        for page_index in range(rendered):
            document.render_thumbnail(page_index)
    finally:
        document.close()

    return {
        "pages_rendered": rendered,
        "duration_seconds": round(perf_counter() - started, 3),
    }


def run_benchmark(
    pages: int,
    files: int,
    preview_pages: int,
    repeat: int = 1,
) -> dict:
    diagnostics = DiagnosticsService()

    with tempfile.TemporaryDirectory(
        prefix="pdf_merger_benchmark_"
    ) as directory:
        workdir = Path(directory)
        inputs = []

        for index in range(files):
            path = workdir / f"input_{index + 1}.pdf"
            create_blank_pdf(path, pages)
            inputs.append(path)

        runs = []

        for iteration in range(max(1, repeat)):
            output = workdir / f"merged_{iteration + 1}.pdf"
            gc.collect()
            before = diagnostics.get_memory_usage()
            started = perf_counter()

            result = PDFMergeService().merge_files(
                [str(path) for path in inputs],
                str(output),
            )

            duration = perf_counter() - started
            gc.collect()
            after = diagnostics.get_memory_usage()
            report = verify_pdf(
                output,
                expected_pages=result["total_pages"],
            )

            runs.append(
                {
                    "run": iteration + 1,
                    "merged_pages": result["total_pages"],
                    "output_bytes": output.stat().st_size,
                    "verified": report.valid,
                    "duration_seconds": round(duration, 3),
                    "rss_before_mb": before["rss_mb"],
                    "rss_after_mb": after["rss_mb"],
                    "rss_delta_mb": round(
                        after["rss_mb"] - before["rss_mb"], 2
                    ),
                }
            )

        preview_renderer = PDFRenderer()
        preview_before = diagnostics.get_memory_usage()
        preview = measure_preview(
            inputs[0],
            preview_pages,
            preview_renderer,
        )
        preview_after = diagnostics.get_memory_usage()

        return {
            "inputs": len(inputs),
            "pages_per_input": pages,
            "repeat": len(runs),
            "all_verified": all(run["verified"] for run in runs),
            "runs": runs,
            "preview_pages": preview["pages_rendered"],
            "preview_duration_seconds": preview["duration_seconds"],
            "preview_rss_before_mb": preview_before["rss_mb"],
            "preview_rss_after_mb": preview_after["rss_mb"],
            "preview_rss_delta_mb": round(
                preview_after["rss_mb"] - preview_before["rss_mb"], 2
            ),
        }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Benchmark PDF merge and preview memory usage."
    )
    parser.add_argument(
        "--pages",
        type=int,
        default=250,
        help="Pages per generated input PDF (default: 250).",
    )
    parser.add_argument(
        "--files",
        type=int,
        default=2,
        help="Number of input PDFs (default: 2).",
    )
    parser.add_argument(
        "--preview-pages",
        type=int,
        default=50,
        help="Thumbnails to render during preview measurement.",
    )
    parser.add_argument(
        "--repeat",
        type=int,
        default=1,
        help="Number of repeated merge runs (default: 1).",
    )
    parser.add_argument(
        "--json",
        type=Path,
        default=None,
        help="Optional path to write the JSON result.",
    )

    arguments = parser.parse_args()

    result = run_benchmark(
        pages=max(1, arguments.pages),
        files=max(2, arguments.files),
        preview_pages=max(0, arguments.preview_pages),
        repeat=max(1, arguments.repeat),
    )

    payload = json.dumps(result, indent=2)
    print(payload)

    if arguments.json is not None:
        arguments.json.parent.mkdir(parents=True, exist_ok=True)
        arguments.json.write_text(payload, encoding="utf-8")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
