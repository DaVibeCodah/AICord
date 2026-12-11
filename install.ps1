$ErrorActionPreference = "Stop"
$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot ".")).Path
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
