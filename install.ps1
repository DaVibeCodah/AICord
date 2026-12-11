$ErrorActionPreference = "Stop"
$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot ".")).Path
Push-Location $projectRoot
python -m pip install -e ".[ocr]"
Pop-Location
if (-not (Get-Command tesseract -ErrorAction SilentlyContinue)) {
    if (Get-Command winget -ErrorAction SilentlyContinue) {
        winget install --id UB-Mannheim.TesseractOCR -e --accept-source-agreements --accept-package-agreements
    } else {
        throw "Tesseract is not installed and winget is unavailable"
    }
}
$binRoot = Join-Path $env:LOCALAPPDATA "AICord\bin"
$launcher = Join-Path $binRoot "aicord.cmd"
New-Item -ItemType Directory -Force -Path $binRoot | Out-Null
$launcherText = "@echo off`r`nset PYTHONPATH=$projectRoot;%PYTHONPATH%`r`npython -m aicord.cli %*`r`n"
Set-Content -Path $launcher -Value $launcherText -Encoding ascii
$userPath = [Environment]::GetEnvironmentVariable("Path", "User")
$entries = @($userPath -split ";" | Where-Object { $_ })
if ($entries -notcontains $binRoot) {
    [Environment]::SetEnvironmentVariable("Path", (($entries + $binRoot) -join ";"), "User")
}
Write-Host "Installed AICord launcher to $launcher"
Write-Host "Restart PowerShell, then run: aicord doctor"
