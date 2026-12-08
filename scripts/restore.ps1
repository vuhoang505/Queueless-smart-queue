[CmdletBinding(SupportsShouldProcess, ConfirmImpact = 'High')]
param(
    [Parameter(Mandatory)]
    [string]$BackupFile,
    [Parameter(Mandatory)]
    [string]$ExpectedDatabase
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$ResolvedBackup = (Resolve-Path -LiteralPath $BackupFile).Path
$ContainerBackup = "/tmp/queueless-restore-$([Guid]::NewGuid().ToString('N')).dump"

if ([System.IO.Path]::GetExtension($ResolvedBackup) -ne '.dump') {
    throw 'Chỉ chấp nhận backup định dạng .dump do scripts/backup.ps1 tạo.'
}

$DatabaseLine = Select-String -LiteralPath (Join-Path $ProjectRoot '.env') -Pattern '^POSTGRES_DB=(.+)$' | Select-Object -First 1
if (-not $DatabaseLine) { throw 'Không đọc được POSTGRES_DB trong .env.' }
$ConfiguredDatabase = $DatabaseLine.Matches[0].Groups[1].Value.Trim()
if ($ExpectedDatabase -cne $ConfiguredDatabase) {
    throw "ExpectedDatabase không khớp database cấu hình ($ConfiguredDatabase)."
}

if (-not $PSCmdlet.ShouldProcess($ConfiguredDatabase, "Ghi đè dữ liệu từ $ResolvedBackup")) {
    return
}

Push-Location $ProjectRoot
try {
    & docker compose cp $ResolvedBackup "db:$ContainerBackup"
    if ($LASTEXITCODE -ne 0) { throw "Không copy được backup vào container (mã $LASTEXITCODE)" }

    & docker compose exec -T db sh -c 'exec pg_restore --clean --if-exists --no-owner --no-acl --exit-on-error --username="$POSTGRES_USER" --dbname="$POSTGRES_DB" "$1"' _ $ContainerBackup
    if ($LASTEXITCODE -ne 0) { throw "Restore thất bại với mã $LASTEXITCODE" }
} finally {
    & docker compose exec -T db rm -f -- $ContainerBackup 2>$null
    Pop-Location
}

Write-Host 'Restore hoàn tất. Hãy chạy smoke test và kiểm tra migration/version ngay.'

