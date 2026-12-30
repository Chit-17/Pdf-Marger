PDF Merger __VERSION__ - Windows x64
=====================================

PDF Merger is a standalone Windows desktop application for selecting,
previewing and merging PDF documents. Python is not required on the target
computer.

Running the application
-----------------------

1. Extract the complete ZIP archive to a writable folder. Keep PDFMerger.exe
   and the _internal folder together.
2. Double-click PDFMerger.exe.
3. Add PDFs with the Add files button or by dragging them onto the window.
4. Select a file to preview it. Encrypted PDFs prompt for a password.
5. Reorder the queue by dragging rows.
6. Choose Merge PDFs and select an output file. Existing files are never
   overwritten.

Uninstalling
------------

Close the application and delete the extracted folder. Optionally delete the
per-user data folder listed below.

User data
---------

Logs and settings are written outside the installation folder, under:

    %LOCALAPPDATA%\PDFMerger\

Files:
    pdf_merger.log          Rotating application log
    settings.ini            Remembered light/dark theme
    self_test_result.json   Result of the last --self-test run

Passwords and PDF page content are never written to the log.

Built-in diagnostics
--------------------

From a PowerShell window in the extracted folder:

    $env:QT_QPA_PLATFORM = "offscreen"
    $process = Start-Process -FilePath .\PDFMerger.exe `
        -ArgumentList "--self-test" -Wait -PassThru
    $process.ExitCode

Exit code 0 means every check passed. The detailed report is stored in
%LOCALAPPDATA%\PDFMerger\self_test_result.json and covers:

- temporary PDF creation
- merging two PDFs, including one encrypted PDF
- output integrity and page count
- PyMuPDF page rendering and preview/thumbnail rendering
- refusal to overwrite an existing destination
- application icon and both stylesheets
- light/dark theme switching and settings persistence

Troubleshooting
---------------

Windows SmartScreen
    The executable is not code-signed. If SmartScreen appears, choose
    "More info" then "Run anyway", or distribute a signed build.

Antivirus quarantine
    PyInstaller executables are sometimes flagged heuristically. Verify the
    SHA-256 checksum supplied with the release and whitelist the application
    only after confirming the hash.

Application does not start
    Run the --self-test command above. Inspect
    %LOCALAPPDATA%\PDFMerger\pdf_merger.log for the failing module or
    resource path. A console-enabled diagnostic build can be created with
    the instructions in the project README.

Missing styles or icon
    Confirm that the _internal folder was extracted next to PDFMerger.exe.
    Resource loading is independent of the current working directory but
    requires the bundled _internal\ui\styles and _internal\assets folders.

Settings do not persist
    Confirm that %LOCALAPPDATA%\PDFMerger is writable. Settings fall back to
    a dot-directory in the user profile or the system temporary directory
    only when LOCALAPPDATA is unavailable.

Output cannot be saved
    Choose a writable folder that is not protected by Windows. Source PDFs
    and existing destination files are never overwritten.
