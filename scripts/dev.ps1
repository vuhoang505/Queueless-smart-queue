[CmdletBinding()]
param(
    [switch]$Build,
    [switch]$Detached
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$ProjectRoot = Split-Path -Parent $PSScriptRoot
$EnvPath = Join-Path $ProjectRoot '.env'

function New-DevelopmentSecret {
    $bytes = New-Object byte[] 32
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    try {
        $rng.GetBytes($bytes)
        return [System.BitConverter]::ToString($bytes).Replace('-', '').ToLowerInvariant()
    } finally {
        $rng.Dispose()
    }
}

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    throw 'Cần cài Docker Desktop và mở Docker Desktop trước khi chạy QueueLess.'
}

# CreateNew prevents a first-time launch from overwriting an existing .env.
if (-not (Test-Path -LiteralPath $EnvPath)) {
    $templatePath = Join-Path $ProjectRoot '.env.example'
    $envContent = [System.IO.File]::ReadAllText($templatePath)
    $placeholders = @(
        'CHANGE_ME_LONG_RANDOM_DATABASE_PASSWORD'
        'CHANGE_ME_LONG_RANDOM_REDIS_PASSWORD'
        'CHANGE_ME_AT_LEAST_64_RANDOM_CHARACTERS'
        'CHANGE_ME_INDEPENDENT_TICKET_TOKEN_SECRET_AT_LEAST_64_CHARACTERS'
        'CHANGE_ME_DEVELOPMENT_ONLY'
    )
    foreach ($placeholder in $placeholders) {
        $envContent = $envContent.Replace($placeholder, (New-DevelopmentSecret))
    }
    if ($envContent -match '(?m)^\s*[A-Z_][A-Z0-9_]*\s*=.*CHANGE_ME') {
        throw 'Mẫu .env.example có biến chưa được script khởi tạo.'
    }
    $envFile = [System.IO.File]::Open(
        $EnvPath, [System.IO.FileMode]::CreateNew,
        [System.IO.FileAccess]::Write, [System.IO.FileShare]::None
    )
    try {
        $encoded = [System.Text.Encoding]::UTF8.GetBytes($envContent)
        $envFile.Write($encoded, 0, $encoded.Length)
    } finally {
        $envFile.Dispose()
    }
    Write-Host 'Đã tạo .env với mật khẩu và khóa riêng cho máy này.'
}
if (Select-String -LiteralPath $EnvPath -Pattern '^\s*[A-Z_][A-Z0-9_]*\s*=.*CHANGE_ME' -Quiet) {
    throw '.env hiện có còn giá trị CHANGE_ME. Hãy điền các giá trị đó rồi chạy lại lệnh.'
}

$Arguments = @('compose', '-f', 'docker-compose.yml', '-f', 'docker-compose.dev.yml', 'up')
if ($Build) { $Arguments += '--build' }
if ($Detached) { $Arguments += '--detach' }

Push-Location $ProjectRoot
try {
    Write-Host 'QueueLess sẽ khả dụng tại http://localhost:5173 sau khi các dịch vụ khởi động.'
    & docker @Arguments
    if ($LASTEXITCODE -ne 0) { throw "docker compose thất bại với mã $LASTEXITCODE" }
} finally {
    Pop-Location
}

