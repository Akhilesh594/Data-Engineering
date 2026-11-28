$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot

function Query-Db([string]$Service, [string]$Query) {
    if ($Service -eq 'source') { $dbUser = 'demo'; $dbName = 'northwind' }
    else { $dbUser = 'warehouse'; $dbName = 'warehouse' }
    $result = docker compose exec -T $Service psql -U $dbUser -d $dbName -v ON_ERROR_STOP=1 -qAt -c $Query
    if ($LASTEXITCODE -ne 0) { throw "SQL failed in $Service" }
    return (($result | Out-String).Trim())
}

function Wait-Mirror([string]$Expected) {
    for ($attempt = 0; $attempt -lt 45; $attempt++) {
        $actual = Query-Db 'warehouse' "SELECT COALESCE((SELECT row_data->>'company_name' FROM cdc_northwind.customers WHERE row_key->>'customer_id' = 'ZCDC1'), 'ABSENT');"
        if ($actual -eq $Expected) { return }
        Start-Sleep -Seconds 1
    }
    throw "CDC timeout: expected $Expected, observed $actual. Inspect connector status and sink logs."
}

$existing = Query-Db 'source' "SELECT COUNT(*) FROM customers WHERE customer_id = 'ZCDC1';"
if ($existing -ne '0') { throw 'Reserved test ID ZCDC1 exists in source. Stopped without changing it.' }
Wait-Mirror 'ABSENT'
$inserted = $false
try {
    $null = Query-Db 'source' "INSERT INTO customers(customer_id, company_name, country) VALUES ('ZCDC1', 'DE01 CDC Insert', 'India');"
    $inserted = $true
    Wait-Mirror 'DE01 CDC Insert'
    Write-Host 'PASS: source INSERT appeared in warehouse CDC mirror.'
    $null = Query-Db 'source' "UPDATE customers SET company_name = 'DE01 CDC Update' WHERE customer_id = 'ZCDC1' AND company_name = 'DE01 CDC Insert';"
    Wait-Mirror 'DE01 CDC Update'
    Write-Host 'PASS: source UPDATE appeared in warehouse CDC mirror.'
    $null = Query-Db 'source' "DELETE FROM customers WHERE customer_id = 'ZCDC1' AND company_name = 'DE01 CDC Update';"
    Wait-Mirror 'ABSENT'
    Write-Host 'PASS: source DELETE removed the warehouse CDC row.'
    $ops = Query-Db 'warehouse' "SELECT operation FROM audit.cdc_events WHERE source_table = 'customers' AND row_key->>'customer_id' = 'ZCDC1' AND operation IN ('c','u','d') GROUP BY operation ORDER BY operation;"
    if (($ops -replace '\s','') -ne 'cdu') { throw 'Missing insert/update/delete audit evidence.' }
    Write-Host 'PASS: audit contains c, u, d events. No Airflow trigger was used.'
} finally {
    if ($inserted) {
        $null = Query-Db 'source' "DELETE FROM customers WHERE customer_id = 'ZCDC1' AND company_name IN ('DE01 CDC Insert', 'DE01 CDC Update');"
    }
}
