# Build a verified Windows release of PDF Merger.
#
# Usage:
#   .\scripts\build_release.ps1
#   .\scripts\build_release.ps1 -Version 1.0.0
#   .\scripts\build_release.ps1 -SkipTests
#
# Produces:
#   dist\PDFMerger\PDFMerger.exe
#   release\PDFMerger-<version>-win64\...
#   release\PDFMerger-<version>-win64.zip
#   release\PDFMerger-<version>-win64.zip.sha256

[CmdletBinding()]
param(
    [string]$Version = "1.0.0",
    [switch]$SkipTests
)

$ErrorActionPreference = "Stop"

$ProjectRoot = Split-Path -Parent $PSScriptRoot
$Python = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
$Spec = Join-Path $ProjectRoot "PdfMerger.spec"
$DistDir = Join-Path $ProjectRoot "dist\PDFMerger"
$Exe = Join-Path $DistDir "PDFMerger.exe"
$ReleaseRoot = Join-Path $ProjectRoot "release"
$ReleaseName = "PDFMerger-$Version-win64"
$ReleaseDir = Join-Path $ReleaseRoot $ReleaseName
$ZipPath = Join-Path $ReleaseRoot "$ReleaseName.zip"
$HashPath = "$ZipPath.sha256"

function Assert-LastExitCode {
    param([string]$Step)

    if ($LASTEXITCODE -ne 0) {
        throw "$Step failed with exit code $LASTEXITCODE."
    }
}

if (-not (Test-Path $Python)) {
    throw "Virtual environment not found: $Python"
}

if (-not (Test-Path $Spec)) {
    throw "PyInstaller specification not found: $Spec"
}

Push-Location $ProjectRoot

try {
    Write-Host ""
    Write-Host "==> Cleaning previous build output"
    & (Join-Path $ProjectRoot "scripts\clean_build.ps1")

    if (-not $SkipTests) {
        Write-Host ""
        Write-Host "==> Running the test suite"

        & $Python -m pytest -q
        Assert-LastExitCode "pytest"

        Write-Host ""
        Write-Host "==> Running the source self-test"

        $env:QT_QPA_PLATFORM = "offscreen"
        & $Python main.py --self-test | Out-Null
        Assert-LastExitCode "source self-test"
    }

    Write-Host ""
    Write-Host "==> Building the onedir application"

    & $Python -m PyInstaller --noconfirm --clean $Spec
    Assert-LastExitCode "PyInstaller"

    if (-not (Test-Path $Exe)) {
        throw "Build did not produce $Exe"
    }

    Write-Host ""
    Write-Host "==> Running the packaged self-test"

    $DataDirectory = Join-Path $env:LOCALAPPDATA "PDFMerger"
    $ReportPath = Join-Path $DataDirectory "self_test_result.json"

    if (Test-Path $ReportPath) {
        Remove-Item $ReportPath -Force
    }

    $env:QT_QPA_PLATFORM = "offscreen"
    $Process = Start-Process `
        -FilePath $Exe `
        -ArgumentList "--self-test" `
        -Wait `
        -PassThru

    if ($Process.ExitCode -ne 0) {
        throw "Packaged self-test failed with exit code $($Process.ExitCode)."
    }

    if (-not (Test-Path $ReportPath)) {
        throw "Packaged self-test did not write $ReportPath"
    }

    $Report = Get-Content $ReportPath -Raw | ConvertFrom-Json

    if (-not $Report.ok) {
        throw "Packaged self-test report indicates a failure: $ReportPath"
    }

    Write-Host "Packaged self-test passed: $($Report.checks.Count) checks."

    Write-Host ""
    Write-Host "==> Assembling the release folder"

    if (Test-Path $ReleaseDir) {
        Remove-Item $ReleaseDir -Recurse -Force
    }

    New-Item -ItemType Directory -Path $ReleaseDir -Force | Out-Null
    Copy-Item -Path (Join-Path $DistDir "*") `
        -Destination $ReleaseDir `
        -Recurse `
        -Force

    $ReadmeTemplate = Join-Path $ProjectRoot "packaging\README.txt"
    $ReadmeText = Get-Content $ReadmeTemplate -Raw
    $ReadmeText = $ReadmeText.Replace("__VERSION__", $Version)
    $ReadmePath = Join-Path $ReleaseDir "README.txt"

    [System.IO.File]::WriteAllText(
        $ReadmePath,
        $ReadmeText,
        (New-Object System.Text.UTF8Encoding($false))
    )

    Copy-Item `
        -Path (Join-Path $ProjectRoot "packaging\THIRD_PARTY_NOTICES.txt") `
        -Destination (Join-Path $ReleaseDir "THIRD_PARTY_NOTICES.txt") `
        -Force

    Write-Host ""
    Write-Host "==> Creating the distribution ZIP"

    if (Test-Path $ZipPath) {
        Remove-Item $ZipPath -Force
    }

    Compress-Archive `
        -Path (Join-Path $ReleaseDir "*") `
        -DestinationPath $ZipPath `
        -CompressionLevel Optimal

    $Hash = (Get-FileHash -Path $ZipPath -Algorithm SHA256).Hash
    "$Hash  $([System.IO.Path]::GetFileName($ZipPath))" |
        Set-Content -Path $HashPath -Encoding ASCII

    Write-Host ""
    Write-Host "Release complete."
    Write-Host "  Executable : $Exe"
    Write-Host "  Folder     : $ReleaseDir"
    Write-Host "  ZIP        : $ZipPath"
    Write-Host "  SHA-256    : $Hash"
}
finally {
    Pop-Location
}
