
import sys
from pathlib import Path


def resource_path(relative_path: str) -> Path:
    """
    Resolve a bundled resource path.

    Development:
        Uses the project root.

    PyInstaller:
        Uses the bundled application resource directory.
    """

    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        base_path = Path(sys._MEIPASS)
    else:
        # utils/resource_path.py -> project root
        base_path = Path(__file__).resolve().parent.parent

    return base_path / relative_path
