[CmdletBinding()]
param([switch]$FullRefresh)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$composeArgs = @('-f', 'compose.yaml', '-f', 'compose.override.yaml', '-f', 'compose.dbt.yaml')
docker compose @composeArgs config --quiet
if ($LASTEXITCODE -ne 0) { throw 'Compose validation failed.' }
$dbtLock = $null
try {
    # Prevent overlapping runs started through this script on this host.
    $dbtLock = [System.IO.File]::Open((Join-Path $PSScriptRoot 'dbt-run.lock'), 'OpenOrCreate', 'ReadWrite', 'None')
    docker compose @composeArgs build dbt
    if ($LASTEXITCODE -ne 0) { throw 'dbt image build failed.' }
    docker compose @composeArgs run --rm --no-deps dbt debug
    if ($LASTEXITCODE -ne 0) { throw 'dbt debug failed. Read the failed check above for the specific cause.' }
    $buildArgs = @('build')
    if ($FullRefresh) { $buildArgs += '--full-refresh' }
    docker compose @composeArgs run --rm --no-deps dbt @buildArgs
    if ($LASTEXITCODE -ne 0) { throw 'dbt build/test failed. Inspect dbt\target\run_results.json and dbt\logs\dbt.log' }
    # Save build results before docs generation updates manifest metadata.
    $reportDir = Join-Path $PSScriptRoot ('evidence\dbt-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))
    New-Item -ItemType Directory -Path $reportDir -Force | Out-Null
    Copy-Item -LiteralPath '.\dbt\target\run_results.json' -Destination $reportDir
    Copy-Item -LiteralPath '.\dbt\target\manifest.json' -Destination $reportDir
    docker compose @composeArgs run --rm --no-deps dbt docs generate
    if ($LASTEXITCODE -ne 0) { throw 'Models/tests passed, but documentation generation failed.' }
    Write-Host "Build and tests passed. Evidence: $reportDir"
    Write-Host 'Query de01_marts.fact_sales, customer_summary, product_summary, monthly_sales.'
} finally {
    if ($dbtLock) { $dbtLock.Dispose() }
}

