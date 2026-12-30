# PDF Merger

Built a safe Windows PDF Merger desktop app with PySide6, pypdf, and PyMuPDF, preventing overwrites and verifying page counts and integrity on every merge, by implementing background previews, atomic hard-link publishing, pytest suites, and PyInstaller release builds.

## Features

- Add PDFs with a file picker or drag-and-drop.
- Validate PDFs, remove files and reorder the merge queue.
- Duplicate paths are rejected using normalized absolute paths.
- Preview any selected PDF inside the application:
  - Rendered page viewer with scrolling.
  - Page thumbnails with click-to-navigate.
  - Previous/Next and direct page navigation.
  - Zoom from 50% to 200% in 10% steps.
  - Background page and thumbnail rendering.
  - Password prompt for encrypted PDFs.
- Merge PDFs with pypdf, including password-protected inputs.
- Existing outputs are never overwritten, including under publication races.
- Every merged output is verified before success is reported:
  - File exists and is non-empty.
  - `%PDF-` signature is present.
  - pypdf can open and parse the page tree.
  - Page count matches the sum of the verified inputs.
  - Every page object can be accessed.
- Failed merges remove temporary and partial output files.
- Professional light and dark themes with a runtime toggle.
  The selected theme is remembered between launches.
- Non-blocking success, warning, error and info notifications.
- Responsive layout with a status bar and live progress for preview
  rendering, thumbnails and merging.
- Informational memory/CPU diagnostics for merges are written to the log
  and never used as hard pass/fail thresholds.
- Default window size 1100x700; minimum size 850x550.

## Requirements

- Python 3.12+
- PySide6
- pypdf
- PyMuPDF
- psutil

Development and test tools are listed separately in
`requirements-dev.txt` (pytest, pytest-cov and pytest-qt). Packaging tools
(PyInstaller and Pillow, used only to generate the icon) are listed in
`requirements-build.txt`.

## Installation

Production dependencies:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Development dependencies, including the test suite:

```powershell
python -m pip install -r requirements-dev.txt
```

Packaging dependencies, including PyInstaller:

```powershell
python -m pip install -r requirements-build.txt
```

If PyMuPDF is missing:

```powershell
python -m pip install pymupdf
```

## Run the application

```powershell
.\.venv\Scripts\python.exe main.py
```

Runtime logs and settings are written outside the project and outside any
packaged installation directory, under `%LOCALAPPDATA%\PDFMerger`:

- `pdf_merger.log` - rotating application log.
- `settings.ini` - remembered light/dark theme.
- `self_test_result.json` - result of the last packaged self-test.

Passwords and PDF page content are never logged.

## Windows Installation (Standalone Executable)

To launch the pre-packaged version without installing Python:

1. Navigate to the `Pdf-Marger\release\PDFMerger-1.0.0-win64` directory.
2. Double-click **`PDFMerger.exe`** to start the application.

## Run the tests

Full suite:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Fast suite without large-PDF benchmarks:

```powershell
.\.venv\Scripts\python.exe -m pytest -q -m "not slow"
```

Only reliability and integration coverage:

```powershell
.\.venv\Scripts\python.exe -m pytest -q -m "slow or integration"
```

GUI tests without a visible desktop (useful on CI):

```powershell
$env:QT_QPA_PLATFORM = "offscreen"
.\.venv\Scripts\python.exe -m pytest -q -m gui
```

Or a single module:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_theme_manager.py -q
```

Coverage:

```powershell
.\.venv\Scripts\python.exe -m pytest -q `
    --cov=core --cov=services --cov=utils `
    --cov-report=term-missing
```

Markers are strict and defined in `pytest.ini`:

- `slow`: large-PDF or longer-running tests.
- `integration`: tests spanning multiple application modules.
- `gui`: tests requiring a Qt application.

## Performance and memory benchmark

The benchmark creates temporary PDFs outside the project tree, performs one
or more merges, verifies every output, renders preview thumbnails and prints
JSON measurements. Results vary by machine, so no thresholds are asserted.

```powershell
.\.venv\Scripts\python.exe -m tools.benchmark_merge `
    --pages 250 --files 2 --repeat 3 --preview-pages 50
```

Optional JSON output:

```powershell
.\.venv\Scripts\python.exe -m tools.benchmark_merge `
    --pages 250 --files 2 --repeat 3 --preview-pages 50 `
    --json benchmark-results.json
```

Measurements include merge duration, process RSS before/after each merge,
RSS delta, preview render duration and preview RSS delta.

## Merge safety

1. Output paths must end with `.pdf`, must not overwrite a source PDF and
   must not already exist.
2. Inputs are validated and merged into a temporary file in the destination
   directory.
3. The temporary output is opened with pypdf and checked against the
   expected page count.
4. The validated file is published with a hard link, which fails instead of
   replacing an existing file. On filesystems without hard-link support the
   engine falls back to an exclusive-create copy that also never overwrites.
5. The published file is verified again before success is reported.
6. On any failure the temporary file, and any partial or unverified output
   created by this operation, is removed.

## Project structure

```text
app/                    Bootstrap, paths, configuration and theme manager
assets/                 Application icon and Windows version metadata
core/                   PDF validation, integrity, merging and rendering
packaging/              End-user README copied into release builds
scripts/                Icon generation, clean and release build scripts
services/               File, merge, preview, diagnostics and notifications
ui/                     Main window and reusable components
ui/styles/              light.qss and dark.qss application themes
utils/                  Shared custom exceptions and path helpers
tests/                  pytest suites and shared PDF fixtures
tools/                  Reproducible merge/preview benchmarks
main.py                 Application entry point
PdfMerger.spec          PyInstaller onedir build specification
```

## Windows packaging

The release build is a PyInstaller onedir application. It runs without a
Python installation and keeps the executable next to an `_internal` folder
containing Qt plugins, PyMuPDF binaries, styles and the application icon.

Build and verify a complete release with:

```powershell
.\scripts\build_release.ps1
```

The script:

1. Removes previous `build`, `dist`, `release` and cache output.
2. Runs the full pytest suite.
3. Runs the source `--self-test` diagnostic.
4. Builds `dist\PDFMerger\PDFMerger.exe` from `PdfMerger.spec`.
5. Runs the packaged executable with `--self-test` and validates its JSON
   report.
6. Creates `release\PDFMerger-1.0.0-win64` with the executable, `_internal`
   dependencies, `README.txt` and `THIRD_PARTY_NOTICES.txt`.
7. Creates `release\PDFMerger-1.0.0-win64.zip` and a SHA-256 checksum file.

Useful variations:

```powershell
# Build without re-running tests (self-test still runs)
.\scripts\build_release.ps1 -SkipTests

# Build a specific version label
.\scripts\build_release.ps1 -Version 1.0.1
```

Individual commands used by the script:

```powershell
.\.venv\Scripts\python.exe -m pytest -q

$env:QT_QPA_PLATFORM = "offscreen"
.\.venv\Scripts\python.exe main.py --self-test

.\.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean PdfMerger.spec

$env:QT_QPA_PLATFORM = "offscreen"
$process = Start-Process -FilePath .\dist\PDFMerger\PDFMerger.exe `
    -ArgumentList "--self-test" -Wait -PassThru
$process.ExitCode

# Regenerate the icon after changing scripts/create_icon.py
.\.venv\Scripts\python.exe scripts\create_icon.py

# Clean generated output without deleting sources
.\scripts\clean_build.ps1
```

The packaged `--self-test` confirms PDF creation, encrypted-PDF handling and
merging, output integrity, PyMuPDF page rendering, preview/thumbnail
rendering (including an encrypted input), no-overwrite protection, icon and
stylesheet loading, theme switching and settings persistence. Results are
printed and written to `%LOCALAPPDATA%\PDFMerger\self_test_result.json`.

Test the actual extracted ZIP on a clean Windows machine without Python.
At minimum verify: startup, taskbar/window icon, both themes, file selection,
drag-and-drop, preview, encrypted PDFs, multi-file and large merges, output
integrity, save locations, restart, offline operation, and log/settings
persistence.

Review `THIRD_PARTY_NOTICES.txt` before public distribution. PyMuPDF is
AGPL/commercial and PySide6/Qt is LGPL/GPL/commercial; commercial or
closed-source distribution may require additional licensing or source-code
obligations.

## Themes

The theme toggle lives in the top toolbar. Switching themes applies the
matching QSS stylesheet immediately, preserves the selected preview
document and page, and stores the choice in `QSettings` under
`appearance/theme`. If a stylesheet is missing or the saved value is
invalid, the application falls back to the default light theme.

## Preview workflow

1. Add one or more PDF files.
2. Select a file in the file list.
3. The first page is rendered in the preview panel.
4. Low-resolution thumbnails load in bounded background batches.
5. Use the toolbar to navigate pages and change zoom.
6. If a PDF is encrypted, enter its password when prompted.
7. Cancelling password entry returns the preview to an idle state and
   restores the application controls.

Previewing never modifies source files or changes the merge queue order.
Only the current full-size page pixmap is retained; thumbnail pixmaps are
owned by the list items, and documents are closed when workers finish.
