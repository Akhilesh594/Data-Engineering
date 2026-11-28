# Operations and failure-recovery runbook

Commands below run in DE-01 PowerShell unless a DataHub command is shown.
Read the current error before changing services. Stop does not delete volumes;
restart is not a backup. Keep source edits paused while diagnosing CDC.

## Normal startup and shutdown

```powershell
cd "$env:USERPROFILE\Documents\data-pipeline\DE-01"
docker compose up -d source warehouse broker debezium cdc-sink airflow-db airflow
docker compose ps
Invoke-RestMethod http://localhost:8086/connectors/de01-northwind-cdc/status | ConvertTo-Json -Depth 6
docker compose exec airflow airflow dags list-import-errors
```

Open Airflow, inspect active runs, and run a live transform if appropriate.
Do not rerun installation scripts or import Northwind on every startup.
For routine stop, let active runs finish, then `docker compose stop`.
Airflow can be off while CDC runs. DataHub can import existing warehouse metadata
with Airflow off; transformations need Airflow or the separate manual dbt runner.

For a memory-constrained DataHub-only session, first finish active transforms,
stop Airflow, then the capture services. Keep warehouse running and avoid source
mutations until capture resumes. Do not leave capture stopped indefinitely: WAL
and broker retention are finite.

```powershell
docker compose stop airflow
docker compose stop airflow-db debezium cdc-sink broker
```

## Symptom-to-action guide

| Symptom | Inspect | Recovery and success condition |
|---|---|---|
| Airflow page unavailable | docker compose ps; logs --tail 100 airflow | Start airflow-db then airflow; wait for UI and import check |
| DAG missing/import error | airflow dags list-import-errors; task imports | Fix the reported module/file, rebuild only if dependencies changed; DAG rediscovered |
| check_cdc_ready fails | Connector status AND task states; mirror counts | Start/fix capture services and wait for snapshot; both states RUNNING and four nonempty tables |
| CDC sink exits | docker compose logs --tail 100 cdc-sink | Fix the specific event/schema/offset issue; restart sink only; verify delivery |
| Connector just registered gives404 status | Connector list, then status again | Registration/status publication can be asynchronous; do not repeatedly recreate it |
| GX gate fails on invalid fixture | Fixture value and GX validation JSON | Expected negative test; NEW run with gx_fixture=live passes |
| GX live failure | Failing expectations and source/mirror values | Repair actual issue; rerun live; never bypass by marking success |
| dbt debug fails but connection is OK | All failed debug checks, especially git | Warehouse may be fine; missing git requires dbt image build, not database restart |
| dbt build/test fails | Failed model/test and build_run_results.json | Correct SQL/data; rerun; all build results success/pass |
| verify_business_marts mismatch | Source changes during build; fact/monthly comparisons | Allow CDC to settle; rerun live with no source edits; receipts match |
| Email missing | events.jsonl, callback/triggerer logs | Check local mode/SMTP auth/destination; new controlled test and inbox receipt |
| Scheduled run late/missing | Airflow availability, pause state, timetable, queued/start times | Keep scheduler online for next due time; confirm actual start rather than logical date |
| DataHub source fails | Run History → failed run → Logs | Resolve actual dependency/network/path error; don't start Airflow just for DataHub |
| DataHub artifacts missing | Actions-container path and copied manifest/catalog | Run artifact refresh helper, then rerun DataHub source |

Example log commands:

```powershell
docker compose logs --tail 100 airflow
docker compose logs --tail 100 debezium
docker compose logs --tail 100 cdc-sink
docker logs --tail 120 datahub-datahub-actions-quickstart-1
docker compose exec airflow tail -n 20 /opt/airflow/de01_alerts/events.jsonl
```

Logs can contain host/user information; review before publishing. Never print or
upload alert_settings.local.json. No fix requires sharing an App Password.

## Docker Desktop500 / WSL startup error

Earlier host errors included Docker API500 and WSL disk-device-busy startup.
Check engine status first; container-level stop commands cannot repair a stopped
engine. Quit Docker Desktop. With no active WSL work, run `wsl --shutdown`, then
open Docker Desktop and wait for the engine. This stops all running WSL2
distributions; Docker starts its own environment again, while other distributions
start when opened. Unsaved processes in WSL are interrupted. It does not delete
files or named volumes. Recheck Docker and start only needed services afterward.

Avoid factory reset, WSL unregister, pruning volumes or deleting virtual disks.
If the same storage error persists, inspect Docker diagnostics and protect the
existing data before any repair involving its disk.

## CDC history and retention

The source is configured with max_slot_wal_keep_size=1GB. An inactive connector
can accumulate WAL; a long outage can invalidate required history. Inspect locally:

```powershell
docker compose exec source psql -U demo -d northwind -c "SELECT slot_name, active, pg_size_pretty(pg_wal_lsn_diff(pg_current_wal_lsn(), restart_lsn)) AS retained_wal FROM pg_replication_slots;"
```

If the consumer reports that its required broker offset is below the low watermark,
or PostgreSQL reports missing WAL/invalid slot, stop dependent transformations.
Preserve logs and source data. Do not reset offsets, delete the slot or silently
start from latest. Recovery needs a planned consistent snapshot and coordinated
re-bootstrap of connector, broker/mirror offsets and marts. That destructive
re-bootstrap and full disaster restore have not been acceptance-tested here.

## Alerts: meaning and recovery

Main task callbacks run after configured retries. Main run deadline is30 minutes
after queued_at, timeout35 minutes. Alert-test deadline is15 seconds and its task
sleeps45 seconds. A deadline callback does not stop a run; the task can complete
successfully after a deadline notification. A failed test run may also generate a
deadline event later. Distinguish event kinds and run IDs.

delivery=recorded_only means dry run; smtp_accepted means server acceptance;
delivery_failed means delivery failed. Confirm the inbox to prove receipt.
Correct local settings and use a new test run after an error. Callbacks are not
a durable delivery retry queue; a crash after send can duplicate a message.

## Saving work and backups

1. Save editor files and commit reviewed code in Git. Running services do not save
   unsaved editor buffers. Ignore local secrets, venvs and generated private data.
2. Wait for active writes/experiments to finish. Pause transformations and capture
   for a coordinated backup window; avoid new source changes during that window.
3. Use PostgreSQL custom-format dumps for database contents. The commands below
   create files inside containers and copy binary files without PowerShell text
   redirection, which can corrupt binary output on Windows PowerShell5.1.

```powershell
$backupDir = Join-Path $PWD ('backups\' + (Get-Date -Format 'yyyyMMdd-HHmmss'))
New-Item -ItemType Directory -Path $backupDir -Force | Out-Null
docker compose exec -T source pg_dump -U demo -d northwind -Fc -f /tmp/de01-northwind.dump
docker compose cp source:/tmp/de01-northwind.dump "$backupDir\northwind.dump"
docker compose exec -T warehouse pg_dump -U warehouse -d warehouse -Fc -f /tmp/de01-warehouse.dump
docker compose cp warehouse:/tmp/de01-warehouse.dump "$backupDir\warehouse.dump"
docker compose exec -T airflow-db pg_dump -U airflow -d airflow -Fc -f /tmp/de01-airflow.dump
docker compose cp airflow-db:/tmp/de01-airflow.dump "$backupDir\airflow.dump"
```

Check EACH command's exit status and that files exist with nonzero length before
considering the backup successful. Keep another copy outside Docker storage.
These dumps do not include the demo source database, Airflow home evidence,
broker logs, replication slots, global roles or DataHub volumes. Back those up
separately when needed. Do not independently restore warehouse offsets against
an unrelated broker history. Restore into isolated databases and validate before
planning a cutover. A backup is not a verified recovery until a restore is tested.

Persist selected Airflow evidence with docker cp; find its exact directory from
audit.airflow_dbt_runs.summary or task logs. Persist code/alert settings privately
on the host; never put personal credentials in the public evidence folder.
