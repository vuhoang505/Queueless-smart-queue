[CmdletBinding()]
param(
    [ValidateSet('all', 'backend', 'frontend', 'e2e')]
    [string]$Suite = 'all'
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$BackendPython = Join-Path $ProjectRoot 'backend\.venv\Scripts\python.exe'

function Invoke-BackendTests {
    if (-not (Test-Path -LiteralPath $BackendPython)) {
        throw 'Thiếu backend/.venv. Hãy chạy scripts/setup.ps1 trước.'
    }
    Push-Location (Join-Path $ProjectRoot 'backend')
    try {
        & $BackendPython -m pytest --cov=app --cov-report=term-missing
        if ($LASTEXITCODE -ne 0) { throw "Pytest thất bại với mã $LASTEXITCODE" }
    }
    finally { Pop-Location }
}

function Invoke-FrontendCommand([string[]]$Arguments) {
    Push-Location (Join-Path $ProjectRoot 'frontend')
    try {
        & npm @Arguments
        if ($LASTEXITCODE -ne 0) { throw "npm $($Arguments -join ' ') thất bại với mã $LASTEXITCODE" }
    }
    finally { Pop-Location }
}

switch ($Suite) {
    'backend'  { Invoke-BackendTests }
    'frontend' { Invoke-FrontendCommand @('run', 'test', '--', '--run') }
    'e2e'      { Invoke-FrontendCommand @('run', 'test:e2e') }
    'all' {
        Invoke-BackendTests
        Invoke-FrontendCommand @('run', 'test', '--', '--run')
        Invoke-FrontendCommand @('run', 'build')
        Invoke-FrontendCommand @('run', 'test:e2e')
    }
}


