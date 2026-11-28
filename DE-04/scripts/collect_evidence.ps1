param(
    [Parameter(Mandatory=$true)][string]$ProjectRoot,
    [Parameter(Mandatory=$true)][Guid]$DagsterRunId,
    [string]$OutputDirectory = ''
)
$ErrorActionPreference = 'Stop'
$projectPath = (Resolve-Path -LiteralPath $ProjectRoot).Path
$runPath = Join-Path $projectPath ('orchestration\evidence\' + $DagsterRunId.ToString())
if (-not (Test-Path -LiteralPath $runPath -PathType Container)) { throw 'Chosen run evidence directory is missing.' }
if (-not $OutputDirectory) {
    $OutputDirectory = Join-Path (Split-Path $PSScriptRoot -Parent) ('evidence\capture-' + (Get-Date -Format 'yyyyMMdd-HHmmss-fff'))
}
if (Test-Path -LiteralPath $OutputDirectory) { throw 'Choose a new output directory; existing evidence will not be overwritten.' }
$phaseNames = @('staging','warehouse','history_metrics','ml_features')
$phaseReports = @()
$uniqueTests = New-Object 'System.Collections.Generic.HashSet[string]'
$allPassed = $true
foreach ($phase in $phaseNames) {
    $path = Join-Path $runPath ($phase + '_run_results.json')
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { throw "Missing artifact for phase: $phase" }
    $artifact = Get-Content -LiteralPath $path -Raw | ConvertFrom-Json
    $results = @($artifact.results)
    $models = @($results | Where-Object { $_.unique_id -like 'model.*' })
    $tests = @($results | Where-Object { $_.unique_id -like 'test.*' })
    foreach ($test in $tests) { [void]$uniqueTests.Add([string]$test.unique_id) }
    $bad = @($results | Where-Object { $_.status -notin @('pass','success') })
    $valid = $results.Count -gt 0 -and $models.Count -gt 0 -and $tests.Count -gt 0 -and $bad.Count -eq 0
    if (-not $valid) { $allPassed = $false }
    $phaseReports += [ordered]@{
        phase = $phase
        generated_at = $artifact.metadata.generated_at
        elapsed_seconds = $artifact.elapsed_time
        model_builds = $models.Count
        test_executions = $tests.Count
        status_counts = @($results | Group-Object status | ForEach-Object { [ordered]@{status=$_.Name;count=$_.Count} })
        observed_artifact_pass = $valid
        input_sha256 = (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash
    }
}
$feastPath = Join-Path $runPath 'feature_platform_verification.json'
if (-not (Test-Path -LiteralPath $feastPath -PathType Leaf)) { throw 'The selected run has no copied Feast report. Do not substitute an unrelated standalone report.' }
$feast = Get-Content -LiteralPath $feastPath -Raw | ConvertFrom-Json
$entityReports = @()
foreach ($entityName in @('customer','product')) {
    $entity = $feast.entities.$entityName
    if (-not $entity -or $entity.status -ne 'passed') { $allPassed = $false }
    $entityReports += [ordered]@{
        entity = $entityName
        status = $entity.status
        feature_rows = $entity.source.feature_rows
        distinct_entities = $entity.source.entities
        monthly_cutoffs = $entity.source.monthly_cutoffs
        earliest_feature_timestamp = $entity.source.earliest
        latest_feature_timestamp = $entity.source.latest
        partitioned = $entity.partitioned
        historical_values = $entity.historical_values
        before_first_snapshot = $entity.before_first_snapshot
        prior_snapshot_values = $entity.prior_snapshot_values
        archive_online_values = $entity.archive_online_values
        original_timestamps_preserved = $entity.original_timestamps_preserved
        historical_lookup_seconds = $entity.historical_lookup_seconds
        materialize_seconds = $entity.materialize_seconds
        online_lookup_seconds = $entity.online_lookup_seconds
    }
}
if ($feast.status -ne 'passed') { $allPassed = $false }
$summary = [ordered]@{
    schema_version = 1
    collected_at_utc = [DateTime]::UtcNow.ToString('o')
    dagster_run_id = $DagsterRunId.ToString()
    provenance = 'Allowlisted aggregate fields from saved per-run dbt and Feast artifacts; no execution performed by collector.'
    observed_artifact_status = $(if ($allPassed) { 'passed' } else { 'requires_review' })
    model_build_executions = ($phaseReports | ForEach-Object { $_.model_builds } | Measure-Object -Sum).Sum
    sql_test_executions = ($phaseReports | ForEach-Object { $_.test_executions } | Measure-Object -Sum).Sum
    unique_sql_test_ids = $uniqueTests.Count
    phases = $phaseReports
    feast = [ordered]@{
        status = $feast.status
        mode = $feast.mode
        version = $feast.feast_version
        started_at = $feast.started_at
        finished_at = $feast.finished_at
        total_seconds = $feast.total_seconds
        input_sha256 = (Get-FileHash -LiteralPath $feastPath -Algorithm SHA256).Hash
        entities = $entityReports
    }
    not_verified_by_collector = @('current service health','current BigQuery contents','how the run was triggered','Dagster overall run status','fresh standalone unit tests','dashboard rendering','clean-machine reproduction')
}
New-Item -ItemType Directory -Path $OutputDirectory -Force | Out-Null
$outputPath = Join-Path $OutputDirectory 'observed_run_summary.json'
$summary | ConvertTo-Json -Depth 9 | Set-Content -LiteralPath $outputPath -Encoding utf8
Write-Output ('Saved sanitized aggregate evidence: ' + $outputPath)
Write-Output ('Observed artifact status: ' + $summary.observed_artifact_status)
if (-not $allPassed) { throw 'One or more artifacts require review; evidence is saved without a success claim.' }
