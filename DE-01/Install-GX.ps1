$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
if (-not (Test-Path -LiteralPath '.\pipeline\airflow_dbt.py')) { throw 'Install/verify Airflow-dbt step 5 first.' }
if (-not (Test-Path -LiteralPath '.\Dockerfile.pre-gx')) {
    Copy-Item -LiteralPath '.\Dockerfile' -Destination '.\Dockerfile.pre-gx'
}
Copy-Item -LiteralPath '.\gx\Dockerfile.airflow' -Destination '.\Dockerfile' -Force
docker compose config --quiet
if ($LASTEXITCODE -ne 0) { throw 'Compose configuration failed.' }
docker compose build airflow
if ($LASTEXITCODE -ne 0) { throw 'Airflow/GX image build failed.' }
docker compose up -d airflow
if ($LASTEXITCODE -ne 0) { throw 'Airflow startup failed.' }
docker compose exec -T -e PYTHONPATH=/opt/airflow/project airflow /opt/de01-gx/bin/python -m unittest discover -s /opt/airflow/project/gx -p test_gate.py -v
if ($LASTEXITCODE -ne 0) { throw 'GX fixture tests failed; stop before triggering the DAG.' }
Write-Host 'GX fixture tests passed. Check Airflow import errors and trigger a normal de01_transform run.'
