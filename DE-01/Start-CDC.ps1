$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
docker compose config --quiet
if ($LASTEXITCODE -ne 0) { throw 'Compose validation failed.' }
Write-Host 'Starting CDC services. Source PostgreSQL will briefly restart; its volume is retained.'
docker compose up -d --build source broker debezium cdc-sink
if ($LASTEXITCODE -ne 0) { throw 'CDC startup failed. Inspect docker compose logs.' }

$endpoint = 'http://localhost:8086'
$ready = $false
for ($attempt = 0; $attempt -lt 60; $attempt++) {
    try {
        $null = Invoke-RestMethod "$endpoint/connectors" -TimeoutSec 3
        $ready = $true
        break
    } catch { Start-Sleep -Seconds 2 }
}
if (-not $ready) { throw 'Debezium REST API not ready. Check docker compose logs --tail 100 debezium' }
$spec = Get-Content -LiteralPath '.\cdc\northwind-connector.json' -Raw | ConvertFrom-Json
$exists = $true
try {
    $current = Invoke-RestMethod "$endpoint/connectors/$($spec.name)/config"
} catch {
    if ($_.Exception.Response.StatusCode.value__ -eq 404) { $exists = $false }
    else { throw }
}
if ($exists) {
    foreach ($property in $spec.config.PSObject.Properties) {
        if ([string]$current.($property.Name) -ne [string]$property.Value) {
            throw "Existing connector differs at $($property.Name). Stopped without replacing it."
        }
    }
    Write-Host 'Existing matching connector retained; no offsets or snapshots reset.'
} else {
    $body = $spec | ConvertTo-Json -Depth 10
    $created = Invoke-RestMethod -Method Post -Uri "$endpoint/connectors" -ContentType 'application/json' -Body $body
    Write-Host "Registered connector: $($created.name)"
}
$status = Invoke-RestMethod "$endpoint/connectors/$($spec.name)/status"
Write-Host "Connector state: $($status.connector.state)"
foreach ($task in $status.tasks) { Write-Host "Task $($task.id): $($task.state)" }
Write-Host 'Initial snapshot is asynchronous. Check warehouse CDC counts before running Test-CDC.ps1.'
Write-Host 'Do not delete broker/source/warehouse volumes or reset consumer offsets.'
