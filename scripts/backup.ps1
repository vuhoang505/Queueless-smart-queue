[CmdletBinding()]
param(
    [string]$OutputDirectory
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$ProjectRoot = Split-Path -Parent $PSScriptRoot

if (-not $OutputDirectory) {
    $OutputDirectory = Join-Path $ProjectRoot 'backups'
}
$ResolvedOutput = [System.IO.Path]::GetFullPath($OutputDirectory)
New-Item -ItemType Directory -Force -Path $ResolvedOutput | Out-Null

$Timestamp = (Get-Date).ToUniversalTime().ToString('yyyyMMddTHHmmssZ')
$Target = Join-Path $ResolvedOutput "queueless-$Timestamp.dump"
$ContainerTarget = "/tmp/queueless-$Timestamp.dump"

Push-Location $ProjectRoot
try {
    & docker compose exec -T db sh -c 'exec pg_dump --format=custom --no-owner --no-acl --username="$POSTGRES_USER" --dbname="$POSTGRES_DB" --file="$1"' _ $ContainerTarget
    if ($LASTEXITCODE -ne 0) { throw "pg_dump thất bại với mã $LASTEXITCODE" }

    & docker compose cp "db:$ContainerTarget" $Target
    if ($LASTEXITCODE -ne 0) { throw "docker compose cp thất bại với mã $LASTEXITCODE" }
} finally {
    & docker compose exec -T db rm -f -- $ContainerTarget 2>$null
    Pop-Location
}

if (-not (Test-Path -LiteralPath $Target) -or (Get-Item -LiteralPath $Target).Length -eq 0) {
    Remove-Item -LiteralPath $Target -ErrorAction SilentlyContinue
    throw 'Backup không tồn tại hoặc rỗng.'
}

$Hash = Get-FileHash -Algorithm SHA256 -LiteralPath $Target
"$($Hash.Hash.ToLowerInvariant())  $([System.IO.Path]::GetFileName($Target))" | Set-Content -LiteralPath "$Target.sha256" -Encoding utf8
Write-Host "Backup đã tạo: $Target"

