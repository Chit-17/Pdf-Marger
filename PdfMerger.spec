# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller specification for the Windows onedir PDF Merger build."""

from pathlib import Path

from PyInstaller.utils.hooks import collect_all


PROJECT_ROOT = Path(SPECPATH).resolve()

# Collect PyMuPDF data files, native binaries and submodule imports.
pymupdf_datas, pymupdf_binaries, pymupdf_hiddenimports = collect_all(
    "pymupdf"
)


def _is_omitted_pymupdf_data(entry) -> bool:
    """Return True for bundled PyMuPDF data that is never loaded.

    The application only uses core page rendering. Layout/ONNX models add
    roughly 120 MB of runtime dependencies and the ``mupdf-devel`` headers
    are only needed when building PyMuPDF itself.
    """

    source, destination = entry
    source_text = str(source).lower().replace("\\", "/")
    destination_text = str(destination).lower().replace("\\", "/")

    return (
        "pymupdf/layout" in source_text
        or destination_text.startswith("pymupdf/layout")
        or destination_text.startswith("pymupdf/mupdf-devel")
        or "pymupdf/mupdf-devel" in source_text
    )


pymupdf_datas = [
    entry for entry in pymupdf_datas
    if not _is_omitted_pymupdf_data(entry)
]

# Unused PyMuPDF command-line and diagnostic submodules.
_OMITTED_PYMUPDF_MODULES = {
    "pymupdf.__main__",
    "pymupdf._tgif",
    "pymupdf.tgif",
    "pymupdf.show_features",
    "pymupdf.mupdf_info",
}

hiddenimports = [
    name for name in pymupdf_hiddenimports
    if name not in _OMITTED_PYMUPDF_MODULES
    and not name.startswith("pymupdf.layout")
]

# Runtime resources required by the application. Only the two themes that
# the application can actually load are bundled.
datas = [
    (
        str(PROJECT_ROOT / "ui" / "styles" / "light.qss"),
        "ui/styles",
    ),
    (
        str(PROJECT_ROOT / "ui" / "styles" / "dark.qss"),
        "ui/styles",
    ),
    (
        str(PROJECT_ROOT / "assets" / "app.ico"),
        "assets",
    ),
]

datas.extend(pymupdf_datas)

hiddenimports.extend(
    [
        "pymupdf",
        "pypdf",
        "psutil",
    ]
)

a = Analysis(
    [str(PROJECT_ROOT / "main.py")],
    pathex=[str(PROJECT_ROOT)],
    binaries=pymupdf_binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "tkinter",
        "unittest",
        "test",
        "tests",
        "pytest",
        "pytestqt",
        "PIL",
        "IPython",
        "notebook",
        "pymupdf.layout",
        "pymupdf4llm",
        "onnxruntime",
        "numpy",
        "pandas",
        "yaml",
    ],
    noarchive=False,
    optimize=1,
)


def _is_omitted_analysis_entry(entry) -> bool:
    """Filter PyMuPDF data added automatically by the PyInstaller hook."""

    destination = str(entry[0]).lower().replace("\\", "/")
    source = str(entry[1]).lower().replace("\\", "/")

    return (
        destination.startswith("pymupdf/layout")
        or destination.startswith("pymupdf/mupdf-devel")
        or "/pymupdf/layout/" in source
        or "/pymupdf/mupdf-devel/" in source
    )


# The upstream PyMuPDF hook collects every data file, including optional
# layout models and C headers. Remove them from the final archive.
a.datas = [
    entry for entry in a.datas
    if not _is_omitted_analysis_entry(entry)
]
a.binaries = [
    entry for entry in a.binaries
    if not _is_omitted_analysis_entry(entry)
]

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="PDFMerger",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    icon=str(PROJECT_ROOT / "assets" / "app.ico"),
    version=str(PROJECT_ROOT / "assets" / "version_info.txt"),
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="PDFMerger",
    contents_directory="_internal",
)
