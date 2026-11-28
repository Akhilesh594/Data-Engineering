[CmdletBinding()]
param([switch]$CheckOnly)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
docker compose config --quiet
if ($LASTEXITCODE -ne 0) { throw 'Compose configuration check failed.' }
if ($CheckOnly) { Write-Host 'Compose configuration passed.'; exit 0 }
docker info --format '{{.ServerVersion}}'
if ($LASTEXITCODE -ne 0) { throw 'Docker engine is unavailable. Start Docker Desktop with Linux containers and retry in your terminal.' }
docker compose up -d --build
if ($LASTEXITCODE -ne 0) { throw 'Container startup failed. Inspect docker compose logs.' }
Write-Host 'Wait for Airflow startup, then open http://localhost:8085'
Write-Host 'Username: admin. Read the generated local password with:'
Write-Host 'docker compose exec airflow cat /opt/airflow/simple_auth_manager_passwords.json.generated'
Write-Host 'Unpause de01_ingestion, then trigger it once in Airflow.'
