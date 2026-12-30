"""Tests for the Windows packaging assets and configuration."""

from __future__ import annotations

import struct
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent

PACKAGING_FILES = (
    "PdfMerger.spec",
    "requirements-build.txt",
    "assets/app.ico",
    "assets/version_info.txt",
    "packaging/README.txt",
    "packaging/THIRD_PARTY_NOTICES.txt",
    "scripts/build_release.ps1",
    "scripts/clean_build.ps1",
    "scripts/create_icon.py",
)


@pytest.mark.parametrize("relative_path", PACKAGING_FILES)
def test_packaging_file_exists(relative_path):
    path = PROJECT_ROOT / relative_path

    assert path.is_file(), f"Missing packaging file: {relative_path}"
    assert path.stat().st_size > 0


def test_application_icon_contains_windows_sizes():
    data = (PROJECT_ROOT / "assets" / "app.ico").read_bytes()

    reserved, image_type, count = struct.unpack("<HHH", data[:6])

    assert reserved == 0
    assert image_type == 1
    assert count >= 5

    sizes = set()

    for index in range(count):
        offset = 6 + (index * 16)
        width, height = struct.unpack("<BB", data[offset:offset + 2])
        sizes.add(
            (
                256 if width == 0 else width,
                256 if height == 0 else height,
            )
        )

    assert (16, 16) in sizes
    assert (32, 32) in sizes
    assert (256, 256) in sizes


def test_pyinstaller_spec_references_existing_files():
    spec = (PROJECT_ROOT / "PdfMerger.spec").read_text(
        encoding="utf-8"
    )

    assert "assets" in spec
    assert "app.ico" in spec
    assert "version_info.txt" in spec
    assert "light.qss" in spec
    assert "dark.qss" in spec
    assert 'name="PDFMerger"' in spec
    assert "console=False" in spec
    assert "collect_all" in spec


def test_version_metadata_matches_application_version():
    from app.config import APP_VERSION

    metadata = (PROJECT_ROOT / "assets" / "version_info.txt").read_text(
        encoding="utf-8"
    )

    assert f"StringStruct(\"ProductVersion\", \"{APP_VERSION}\")" in metadata
    assert f"StringStruct(\"FileVersion\", \"{APP_VERSION}.0\")" in metadata
