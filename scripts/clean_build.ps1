$ErrorActionPreference = "Stop"

$ProjectRoot = Split-Path -Parent $PSScriptRoot

$Targets = @(
    (Join-Path $ProjectRoot "build"),
    (Join-Path $ProjectRoot "dist"),
    (Join-Path $ProjectRoot "release"),
    (Join-Path $ProjectRoot ".pytest_cache"),
    (Join-Path $ProjectRoot "htmlcov"),
    (Join-Path $ProjectRoot ".coverage"),
    (Join-Path $ProjectRoot "pdf_merger.log")
)

foreach ($Target in $Targets) {
    if (Test-Path $Target) {
        Write-Host "Removing: $Target"
        Remove-Item $Target -Recurse -Force
    }
}

$CacheDirectories = Get-ChildItem `
    -Path $ProjectRoot `
    -Directory `
    -Filter "__pycache__" `
    -Recurse `
    -ErrorAction SilentlyContinue |
    Where-Object {
        $_.FullName -notlike "$ProjectRoot\.venv\*"
    }

foreach ($Cache in $CacheDirectories) {
    Write-Host "Removing: $($Cache.FullName)"

    Remove-Item `
        $Cache.FullName `
        -Recurse `
        -Force
}

Write-Host ""
Write-Host "Generated build files cleaned successfully."
