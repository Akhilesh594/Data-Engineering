$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$ignoreFile = Join-Path $PSScriptRoot '.gitignore'
$ignoreText = if (Test-Path -LiteralPath $ignoreFile) { Get-Content -LiteralPath $ignoreFile -Raw } else { '' }
if ($ignoreText -notmatch '(?m)^alert_settings\.local\.json\s*$') {
    Add-Content -LiteralPath $ignoreFile -Value "`nalert_settings.local.json"
}
if (-not (Test-Path -LiteralPath '.\alert_settings.local.json')) {
    Copy-Item -LiteralPath '.\alert_settings.example.json' -Destination '.\alert_settings.local.json'
}
docker compose exec -T airflow python -m unittest discover -s /opt/airflow/project/alerts/tests -v
if ($LASTEXITCODE -ne 0) { throw 'Alert contract tests failed. Stop before configuring email.' }
docker compose restart airflow
if ($LASTEXITCODE -ne 0) { throw 'Airflow restart failed.' }
Write-Host 'Installed in dry_run mode unless you already configured a delivery mode.'
Write-Host 'No email/Slack credentials have been added. Inspect alert_settings.local.json privately.'
Write-Host 'Check imports, then test de01_alert_test in failure and deadline modes.'
