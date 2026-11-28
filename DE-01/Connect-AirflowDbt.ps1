$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
if (-not (Test-Path -LiteralPath '.\dbt\dbt_project.yml')) { throw 'Existing dbt project is missing.' }
if (-not (Test-Path -LiteralPath '.\Dockerfile.pre-dbt-airflow')) {
    Copy-Item -LiteralPath '.\Dockerfile' -Destination '.\Dockerfile.pre-dbt-airflow'
}
Copy-Item -LiteralPath '.\airflow-dbt\Dockerfile' -Destination '.\Dockerfile' -Force
docker compose config --quiet
if ($LASTEXITCODE -ne 0) { throw 'Compose validation failed.' }
docker compose build airflow
if ($LASTEXITCODE -ne 0) { throw 'Airflow image build failed; inspect the first build error.' }
docker compose up -d source warehouse airflow-db
if ($LASTEXITCODE -ne 0) { throw 'Database startup failed.' }
docker compose up -d airflow
if ($LASTEXITCODE -ne 0) { throw 'Airflow startup failed.' }
docker compose exec -T airflow /opt/de01-dbt/bin/dbt --version
if ($LASTEXITCODE -ne 0) { throw 'Isolated dbt executable check failed.' }
docker compose exec -T airflow python -m unittest discover -s /opt/airflow/project/airflow-dbt/tests -v
if ($LASTEXITCODE -ne 0) { throw 'Airflow/dbt contract tests failed.' }
Write-Host 'Wait for Airflow startup/discovery, then open http://localhost:8085.'
Write-Host 'Check import errors; unpause and trigger de01_transform once.'
Write-Host 'Existing ingestion DAGs and CDC services remain separate.'
