"""Tests for resource resolution in development and frozen builds."""

from __future__ import annotations

import sys
from pathlib import Path

from utils.resource_path import resource_path

PROJECT_ROOT = Path(__file__).resolve().parent.parent

RUNTIME_RESOURCES = (
    "ui/styles/light.qss",
    "ui/styles/dark.qss",
    "assets/app.ico",
)


def test_development_resource_paths_exist():
    for relative in RUNTIME_RESOURCES:
        resolved = resource_path(relative)

        assert resolved.is_file()
        assert resolved == PROJECT_ROOT / relative


def test_resource_path_is_independent_of_working_directory(
    monkeypatch,
    tmp_path,
):
    monkeypatch.chdir(tmp_path)

    assert resource_path("assets/app.ico") == (
        PROJECT_ROOT / "assets" / "app.ico"
    )


def test_frozen_resource_path_uses_bundle_directory(
    monkeypatch,
    tmp_path,
):
    bundle = tmp_path / "bundle"
    icon = bundle / "assets" / "app.ico"
    icon.parent.mkdir(parents=True)
    icon.write_bytes(b"icon")

    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(bundle), raising=False)

    assert resource_path("assets/app.ico") == icon
