"""Application theme loading and persistence."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication

from app.config import (
    DEFAULT_THEME,
    SETTINGS_THEME_KEY,
    SUPPORTED_THEMES,
)
from app.paths import get_settings_file
from utils.resource_path import resource_path


class ThemeError(Exception):
    """Raised when a theme cannot be validated, loaded or applied."""


class ThemeManager:
    """Load, apply and persist the light/dark application themes."""

    VALID_THEMES = frozenset(SUPPORTED_THEMES)

    def __init__(
        self,
        application: Optional[QApplication] = None,
        styles_dir: Optional[str | Path] = None,
        settings: Optional[QSettings] = None,
    ) -> None:
        self.application = application or QApplication.instance()

        if self.application is None:
            raise RuntimeError(
                "QApplication must exist before ThemeManager."
            )

        self.styles_dir = Path(
            styles_dir
            if styles_dir is not None
            else resource_path("ui/styles")
        )

        self.settings = settings or self._create_default_settings()
        self.current_theme = DEFAULT_THEME

    @staticmethod
    def _create_default_settings() -> QSettings:
        """Use a writable per-user INI file instead of the registry."""

        return QSettings(
            str(get_settings_file()),
            QSettings.Format.IniFormat,
        )

    def available_themes(self) -> tuple[str, ...]:
        """Return the supported theme names in display order."""

        return tuple(SUPPORTED_THEMES)

    def validate_theme(self, theme_name: object) -> str:
        """Normalize a theme name or raise :class:`ThemeError`."""

        if not isinstance(theme_name, str):
            raise ThemeError("Theme name must be a string.")

        normalized = theme_name.strip().lower()

        if normalized not in self.VALID_THEMES:
            raise ThemeError(f"Unsupported theme: {theme_name}")

        return normalized

    def stylesheet_path(self, theme_name: str) -> Path:
        """Return the stylesheet path for a theme."""

        normalized = self.validate_theme(theme_name)
        return self.styles_dir / f"{normalized}.qss"

    def load_stylesheet(self, theme_name: str) -> str:
        """Read and return a theme stylesheet."""

        path = self.stylesheet_path(theme_name)

        if not path.is_file():
            raise ThemeError(
                f"Theme stylesheet not found: {path}"
            )

        try:
            return path.read_text(encoding="utf-8")
        except OSError as error:
            raise ThemeError(
                f"Unable to read theme stylesheet {path}: {error}"
            ) from error

    def apply_theme(self, theme_name: str) -> str:
        """Apply a theme, persist it and return the normalized name."""

        normalized = self.validate_theme(theme_name)
        stylesheet = self.load_stylesheet(normalized)

        try:
            self.application.setStyleSheet(stylesheet)
            self.settings.setValue(
                SETTINGS_THEME_KEY,
                normalized,
            )
            self.settings.sync()
        except Exception as error:
            raise ThemeError(
                f"Unable to apply theme {normalized}: {error}"
            ) from error

        self.current_theme = normalized
        return normalized

    def get_saved_theme(self) -> Optional[str]:
        """Return the saved valid theme, or ``None``."""

        value = self.settings.value(
            SETTINGS_THEME_KEY,
            None,
            type=str,
        )

        if not value:
            return None

        try:
            return self.validate_theme(value)
        except ThemeError:
            return None

    def load_saved_theme(self) -> str:
        """Apply the saved theme, falling back to the default."""

        theme = self.get_saved_theme() or DEFAULT_THEME
        return self.apply_theme(theme)

    def initialize_theme(self) -> str:
        """Apply the persisted theme during application startup."""

        return self.load_saved_theme()

    def toggle_theme(self) -> str:
        """Switch between light and dark and persist the choice."""

        next_theme = (
            "dark"
            if self.current_theme == "light"
            else "light"
        )

        return self.apply_theme(next_theme)
