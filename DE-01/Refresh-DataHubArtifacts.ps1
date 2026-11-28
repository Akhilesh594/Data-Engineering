[CmdletBinding()]
param([switch]$UseManualArtifacts)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$actionsContainer = 'datahub-datahub-actions-quickstart-1'
$artifactDir = Join-Path $PSScriptRoot 'datahub\artifacts'
New-Item -ItemType Directory -Path $artifactDir -Force | Out-Null

function Assert-DockerCommand([string]$Message) {
    if ($LASTEXITCODE -ne 0) { throw $Message }
}

if ($UseManualArtifacts) {
    foreach ($name in @('manifest.json', 'catalog.json')) {
        $sourceFile = Join-Path $PSScriptRoot "dbt\target\$name"
        if (-not (Test-Path -LiteralPath $sourceFile -PathType Leaf)) { throw "Missing $sourceFile" }
        Copy-Item -LiteralPath $sourceFile -Destination (Join-Path $artifactDir $name) -Force
    }
    Write-Host 'Using the manual runner artifacts. Verify their timestamps below.'
} else {
    $query = "SELECT summary->>'evidence_directory' FROM audit.airflow_dbt_runs ORDER BY completed_at DESC LIMIT 1;"
    $runPathLines = docker compose exec -T warehouse psql -U warehouse -d warehouse -At -c $query
    Assert-DockerCommand 'Cannot read successful Airflow verification receipts. Keep warehouse running.'
    $runPath = ($runPathLines -join "`n").Trim()
    if ($runPath -notmatch '^/opt/airflow/de01_dbt_runs/[a-f0-9]{24}$') {
        throw 'No valid completed Airflow evidence directory found. Complete a live transform first, or explicitly use -UseManualArtifacts.'
    }
    $airflowContainerLines = docker compose ps -a -q airflow
    Assert-DockerCommand 'Cannot locate the Airflow container.'
    $airflowContainer = ($airflowContainerLines -join '').Trim()
    if ($airflowContainer -notmatch '^[a-f0-9]{12,64}$') { throw 'Expected one Airflow container ID.' }
    foreach ($name in @('manifest.json', 'catalog.json')) {
        docker cp "${airflowContainer}:$runPath/target/$name" (Join-Path $artifactDir $name)
        Assert-DockerCommand "Cannot copy $name from the completed Airflow run. Its files may have been removed."
    }
    Write-Host "Using verified Airflow run directory: $runPath"
}

$manifest = Get-Content -Raw -LiteralPath (Join-Path $artifactDir 'manifest.json') | ConvertFrom-Json
$catalog = Get-Content -Raw -LiteralPath (Join-Path $artifactDir 'catalog.json') | ConvertFrom-Json
$models = @($manifest.nodes.PSObject.Properties | Where-Object { $_.Value.resource_type -eq 'model' })
if ($models.Count -eq 0) { throw 'Manifest contains no models.' }
foreach ($model in $models) {
    if ($model.Value.database -ne 'warehouse') { throw "Unexpected model database: $($model.Value.database)" }
    if ($null -eq $catalog.nodes.PSObject.Properties[$model.Name]) {
        throw "Model missing from catalog: $($model.Name). Generate matching dbt docs before copying."
    }
}
Write-Host "Manifest generated_at: $($manifest.metadata.generated_at)"
Write-Host "Catalog generated_at: $($catalog.metadata.generated_at)"
Write-Host "Validated model catalog entries: $($models.Count)"

docker exec $actionsContainer mkdir -p /tmp/de01-dbt
Assert-DockerCommand 'DataHub actions container is unavailable. Start DataHub first.'
foreach ($name in @('manifest.json', 'catalog.json')) {
    docker cp (Join-Path $artifactDir $name) "${actionsContainer}:/tmp/de01-dbt/$name"
    Assert-DockerCommand "Cannot copy $name into DataHub."
}
Write-Host 'Artifacts copied. Run DE01 dbt Lineage in DataHub using CLI version 1.6.0.17.'
Write-Host 'This script did not run dbt, alter business records, or trigger DataHub ingestion.'
