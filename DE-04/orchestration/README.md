# Local retail pipeline orchestration

## Execution
airbyte_raw -> olist_staging -> olist_warehouse -> olist_history_metrics.
These are four asset bundles; the existing dbt files represent individual warehouse models.
The script calls the documented Airbyte public API, attaches to an already active sync rather than submitting a duplicate, and polls until succeeded. No automatic POST/job retries are performed after ambiguous failures.
Each downstream bundle runs dbt build on that phase's models and tests. An ingestion failure or dbt error blocks downstream execution. Warnings remain visible but are not hard failures.
Every dbt phase saves run_results.json under evidence/<Dagster run ID>/.

## Local prerequisites
Docker Desktop, PostgreSQL and Airbyte must run. BigQuery credentials remain in the existing dbt profile. This workflow refreshes the existing nine source tables; CSV ingestion itself is not scheduled here.
Airbyte's connection stays Manual: Dagster supplies the trigger. Existing Full Refresh/Overwrite behaviour remains.
Dedicated .venv-dagster avoids modifying the working dbt environment.
Starter asks for Airbyte APPLICATION Client-ID and Client-Secret, not the Airbyte login password or Google JSON. Find them via abctl local credentials or Airbyte User > User settings > Applications. They are passed through process environment without saving them in source files. Do not commit credentials.
Public API defaults to http://localhost:8000/api/public/v1. HTTP is restricted by the client to loopback endpoints.

## UI
Run .venv-dagster/Scripts/python.exe orchestration/start_pipeline.py from the project root.
Open http://127.0.0.1:3000, Jobs, retail_pipeline, Materialize all. Opening the server alone does not run the pipeline.
The daily 09:00 Asia/Kolkata schedule starts STOPPED. Enable it in the Schedules UI only when desired. Docker, internet, laptop and the Dagster server/daemon must stay running for local scheduling to operate.
Use the supplied launcher after restarting to supply credentials again.
Run queue permits at most one Dagster run at a time. This is a single-laptop prototype, not an exactly-once distributed execution guarantee. Do not manually edit or refresh the same BigQuery tables while it runs.
If a Dagster run times out or is cancelled, the Airbyte remote job may still be running. Inspect Airbyte Timeline; a subsequent workflow will attach to active work.
The startup connectivity check is read-only apart from obtaining an access token. No pipeline is automatically launched.

## Validation
Thirteen mocked API client tests cover active-job attachment, sync creation, success, failure, timeout and unknown status.
Dagster validates asset/job/schedule definitions after install.
A real full pipeline run is still required to validate local Airbyte API access and cloud execution.
Feast publication, Metabase dashboards and formal semantic-layer integration remain later tasks.

## Recovery after an Airbyte status read failure
GET requests retry temporary network failures and HTTP 408/429/5xx (four attempts). A 401 refreshes authentication once; 403 is not retried. Job-creation POST requests are never automatically retried on network failures.
Use start_pipeline.py --resume-job <ID> to validate and resume a prior running or successful job. A one-time marker binds the next ingestion asset to that job. Failed/cancelled jobs and jobs from another connection are rejected. The marker is atomically consumed by the run; normal later runs use ordinary sync logic. Stop the prior Dagster dev server before restarting with the resume option.
