param(
    [Parameter(Mandatory = $true)]
    [string]$BackupFile
)

$ErrorActionPreference = 'Stop'
if (-not (Test-Path -LiteralPath $BackupFile)) {
    throw "Backup file not found: $BackupFile"
}

docker compose exec -T postgres dropdb --if-exists -U app treks
docker compose exec -T postgres createdb -U app treks
Get-Content -LiteralPath $BackupFile -Encoding Byte -Raw |
    docker compose exec -T postgres pg_restore -U app -d treks --clean --if-exists

$verification = docker compose exec -T postgres psql -U app -d treks -tAc 'SELECT count(*) FROM information_schema.tables WHERE table_schema = ''public'';'
if ([int]$verification.Trim() -lt 1) {
    throw 'Restore verification failed: no public tables were found.'
}

Write-Host "Restore completed and public tables verified."
