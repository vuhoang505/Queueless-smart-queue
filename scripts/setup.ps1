[CmdletBinding()]
param(
    [switch]$SkipFrontend
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$ProjectRoot = Split-Path -Parent $PSScriptRoot
$BackendPath = Join-Path $ProjectRoot 'backend'
$FrontendPath = Join-Path $ProjectRoot 'frontend'
$VenvPath = Join-Path $BackendPath '.venv'
$PythonPath = Join-Path $VenvPath 'Scripts\python.exe'

if (-not (Get-Command py -ErrorAction SilentlyContinue)) {
    throw 'Không tìm thấy Python launcher (py). Hãy cài Python 3.12 trước.'
}

if (-not (Test-Path -LiteralPath $PythonPath)) {
    & py -3.12 -m venv $VenvPath
}

& $PythonPath -m pip install --upgrade pip
& $PythonPath -m pip install -e "$BackendPath[dev]"

if (-not $SkipFrontend) {
    if (-not (Get-Command npm -ErrorAction SilentlyContinue)) {
        throw 'Không tìm thấy npm. Hãy cài Node.js 22 LTS trước.'
    }
    Push-Location $FrontendPath
    try {
        if (Test-Path -LiteralPath (Join-Path $FrontendPath 'package-lock.json')) {
            & npm ci
        } else {
            & npm install
        }
    } finally {
        Pop-Location
    }
}

Write-Host 'Đã cài dependency cục bộ. Chưa khởi động dịch vụ.'

