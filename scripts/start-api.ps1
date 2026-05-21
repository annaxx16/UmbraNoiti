# Arranca la API usando el Python del venv directamente.
# No depende de Activate.ps1.

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root ".venv\Scripts\python.exe"

if (-not (Test-Path $python)) {
    Write-Error "No se encontro el venv en $python. Crea uno con: py -3.11 -m venv .venv"
    exit 1
}

Set-Location $root
& $python "scripts\run_api.py"
