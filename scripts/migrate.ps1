[CmdletBinding()]
param(
    [ValidatePattern('^[A-Za-z0-9_-]+$')]
    [string]$Revision = 'head',
    [switch]$Development,
    [switch]$CheckOnly
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$ProjectRoot = Split-Path -Parent $PSScriptRoot
Push-Location $ProjectRoot
try {
    $ComposeArgs = @('compose', '-f', 'docker-compose.yml')
    if ($Development) {
        $ComposeArgs += @('-f', 'docker-compose.dev.yml')
    }
    if ($CheckOnly) {
        & docker @ComposeArgs run --rm migrate alembic check
    } else {
        & docker @ComposeArgs run --rm migrate alembic upgrade $Revision
    }
    if ($LASTEXITCODE -ne 0) { throw "Migration thất bại với mã $LASTEXITCODE" }
} finally {
    Pop-Location
}

