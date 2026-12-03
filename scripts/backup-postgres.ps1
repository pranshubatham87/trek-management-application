param(
    [string]$OutputDirectory = ".\backups"
)

$ErrorActionPreference = 'Stop'
$timestamp = Get-Date -Format 'yyyyMMdd-HHmmss'
New-Item -ItemType Directory -Force -Path $OutputDirectory | Out-Null
$output = Join-Path $OutputDirectory "treks-$timestamp.dump"

docker compose exec -T postgres pg_dump -U app -d treks -Fc > $output
if ((Get-Item $output).Length -lt 1) {
    Remove-Item $output -Force
    throw 'PostgreSQL backup was empty.'
}

Write-Host "Backup created: $output"
