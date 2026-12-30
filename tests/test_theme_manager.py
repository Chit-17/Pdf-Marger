"""Tests for the Phase 5 theme manager."""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication

from app.config import DEFAULT_THEME, SETTINGS_THEME_KEY
from app.theme_manager import ThemeError, ThemeManager


@pytest.fixture(scope="session")
def qt_app():
    app = QApplication.instance()

    if app is None:
        app = QApplication([])

    return app


@pytest.fixture
def settings(tmp_path):
    return QSettings(
        str(tmp_path / "settings.ini"),
        QSettings.Format.IniFormat
    )


@pytest.fixture
def theme_manager(qt_app, settings):
    return ThemeManager(qt_app, settings=settings)


def test_stylesheet_paths_exist(theme_manager):

    for theme in theme_manager.available_themes():
        path = theme_manager.stylesheet_path(theme)
        assert path.exists(), f"Missing stylesheet: {path}"
        assert path.read_text(encoding="utf-8").strip()


def test_load_stylesheet_returns_palette_qss(theme_manager):

    light = theme_manager.load_stylesheet("light")
    dark = theme_manager.load_stylesheet("dark")

    assert "#2B2D42" in light
    assert "#EDF2F4" in light
    assert "#2B2D42" in dark
    assert "#EDF2F4" in dark
    assert light != dark


def test_load_stylesheet_rejects_invalid_theme(theme_manager):

    with pytest.raises(ThemeError):
        theme_manager.load_stylesheet("solarized")


def test_validate_theme_normalizes_input(theme_manager):

    assert theme_manager.validate_theme("  LIGHT ") == "light"
    assert theme_manager.validate_theme("Dark") == "dark"


def test_validate_theme_rejects_non_string(theme_manager):

    with pytest.raises(ThemeError):
        theme_manager.validate_theme(None)


def test_apply_theme_updates_application(qt_app, theme_manager):

    applied = theme_manager.apply_theme("dark")

    assert applied == "dark"
    assert theme_manager.current_theme == "dark"
    assert qt_app.styleSheet() == theme_manager.load_stylesheet("dark")


def test_toggle_theme_switches_between_themes(theme_manager, settings):

    theme_manager.apply_theme("light")

    assert theme_manager.toggle_theme() == "dark"
    assert theme_manager.current_theme == "dark"
    assert settings.value(SETTINGS_THEME_KEY) == "dark"

    assert theme_manager.toggle_theme() == "light"
    assert theme_manager.current_theme == "light"
    assert settings.value(SETTINGS_THEME_KEY) == "light"


def test_theme_preference_persists_across_managers(
    qt_app,
    settings
):

    first = ThemeManager(qt_app, settings=settings)
    first.apply_theme("dark")

    second = ThemeManager(qt_app, settings=settings)

    assert second.get_saved_theme() == "dark"
    assert second.load_saved_theme() == "dark"
    assert second.current_theme == "dark"


def test_load_saved_theme_uses_default_when_unset(
    qt_app,
    settings
):

    manager = ThemeManager(qt_app, settings=settings)

    assert manager.get_saved_theme() is None
    assert manager.load_saved_theme() == DEFAULT_THEME


def test_invalid_saved_theme_is_ignored(qt_app, settings):

    settings.setValue(SETTINGS_THEME_KEY, "neon")
    settings.sync()

    manager = ThemeManager(qt_app, settings=settings)

    assert manager.get_saved_theme() is None
    assert manager.load_saved_theme() == DEFAULT_THEME


def test_missing_stylesheet_raises_error(qt_app, settings, tmp_path):

    manager = ThemeManager(
        qt_app,
        styles_dir=tmp_path,
        settings=settings
    )

    with pytest.raises(ThemeError):
        manager.apply_theme("light")


def test_load_saved_theme_falls_back_when_file_missing(
    qt_app,
    settings,
    tmp_path
):

    empty_styles = tmp_path / "no_themes"
    empty_styles.mkdir()

    manager = ThemeManager(
        qt_app,
        styles_dir=empty_styles,
        settings=settings
    )

    # No saved theme -> fallback is also missing, so the error surfaces.
    with pytest.raises(ThemeError):
        manager.load_saved_theme()
