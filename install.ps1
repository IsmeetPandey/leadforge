# LeadForge Windows PowerShell Installer
$ErrorActionPreference = "Stop"

Write-Host "==================================================" -ForegroundColor Cyan
Write-Host "           Installing LeadForge v2.0.0            " -ForegroundColor Cyan
Write-Host "==================================================" -ForegroundColor Cyan

$pythonCmd = Get-Command python -ErrorAction SilentlyContinue
if (-not $pythonCmd) {
    Write-Error "Python 3.10+ is required."
    exit 1
}

$antigravityPath = "$env:USERPROFILE\.gemini\config\skills"
if (Test-Path "$antigravityPath") {
    $targetDir = "$antigravityPath\leadforge"
    Write-Host "Detected Google Antigravity skills directory: $targetDir" -ForegroundColor Green
} else {
    $targetDir = "$env:USERPROFILE\.leadforge"
    Write-Host "Installing to user home: $targetDir" -ForegroundColor Yellow
}

$legacyDir = "$antigravityPath\hybrid-lead-architect"
if (Test-Path $legacyDir) {
    Remove-Item -Path $legacyDir -Recurse -Force
    Write-Host "Removed legacy hybrid-lead-architect skill folder." -ForegroundColor DarkGray
}

New-Item -ItemType Directory -Force -Path "$targetDir\scripts" | Out-Null
New-Item -ItemType Directory -Force -Path "$targetDir\templates" | Out-Null

$scriptDir = $PSScriptRoot
Copy-Item -Path "$scriptDir\SKILL.md" -Destination "$targetDir\SKILL.md" -Force
Get-ChildItem -Path "$scriptDir\scripts" -File | ForEach-Object {
    Copy-Item -Path $_.FullName -Destination "$targetDir\scripts\$($_.Name)" -Force
}
Get-ChildItem -Path "$scriptDir\templates" -File | ForEach-Object {
    Copy-Item -Path $_.FullName -Destination "$targetDir\templates\$($_.Name)" -Force
}

Write-Host "LeadForge v2.0.0 installed to $targetDir" -ForegroundColor Green
Write-Host "Optional Excel support: pip install openpyxl" -ForegroundColor Gray
Write-Host "Open Antigravity and say 'create' or paste your Google Sheet/Drive link!" -ForegroundColor Yellow
