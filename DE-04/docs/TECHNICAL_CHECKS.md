# Technical checks — perform in this order

Use the existing working installation, not the withdrawn GitHub checkout. Keep this guide and the completion-pack folder available separately. Run commands in Windows PowerShell. Never paste passwords or key contents into chat. Stop at a failing gate and inspect it before rebuilding anything.

## A. Start and inspect the services

1. Open Docker Desktop and wait until the engine is ready. Start the EXISTING source PostgreSQL, Airbyte installation, and Metabase. Do not recreate containers or delete volumes.
2. In a terminal:

```powershell
Set-Location 'C:\Users\Dell\Documents\retail-data-platform'
docker ps --format 'table {{.Names}}\t{{.Status}}\t{{.Ports}}'
```

Open Airbyte `http://localhost:8000` and Metabase `http://localhost:3001`. Check that the existing connection/dashboards remain visible. Airbyte's abctl installation has several components; a single running container is not proof that the UI/connectors are healthy.

3. Confirm the Python environments:

```powershell
.\.venv\Scripts\python.exe --version
.\.venv-dagster\Scripts\python.exe --version
.\.venv-feast\Scripts\python.exe --version
.\.venv\Scripts\python.exe -m pip check
.\.venv-dagster\Scripts\python.exe -m pip check
.\.venv-feast\Scripts\python.exe -m pip check
```

Expected: Python 3.11 and no broken requirements. An upgrade notice is not a failed dependency check. Do not upgrade working packages just to remove a notice.

## B. Run offline tests and validate definitions

```powershell
$env:PYTHONPATH = (Join-Path (Get-Location) 'orchestration')
.\.venv-dagster\Scripts\python.exe -m unittest discover -s orchestration\tests -v
if ($LASTEXITCODE -ne 0) { throw 'Airbyte unit checks failed; stop here.' }
$env:PYTHONPATH = (Join-Path (Get-Location) 'feature_platform')
.\.venv-feast\Scripts\python.exe -m unittest discover -s feature_platform\tests -v
if ($LASTEXITCODE -ne 0) { throw 'Feature comparison checks failed; stop here.' }
Remove-Item Env:PYTHONPATH
.\.venv-dagster\Scripts\python.exe orchestration\validate_definitions.py
if ($LASTEXITCODE -ne 0) { throw 'Dagster definitions failed validation.' }
```

Expected for the inspected files: 13 mocked Airbyte tests and six feature comparison tests, both ending OK. The negative cases deliberately simulate failure, missing entities, incorrect values, duplicate entities, and network problems. A test using `assertRaises` passes when the guard rejects the bad case. These unit checks do not call Airbyte or BigQuery. Definition validation imports the graph but starts no sync.

Capture the final result lines. Failed actual commands do not become successful evidence merely because older tests passed.

## C. Verify current warehouse data and tests

Check BigQuery access without changing models:

```powershell
$env:DBT_ENGINE_MANAGE_STATE = 'false'
.\.venv\Scripts\dbt.exe debug --project-dir .\olist_analytics
```

This uses the existing dbt profile. If it fails, fix the reported connection/profile issue; do not paste the profile or key into chat. If `DBT_PROFILES_DIR` is set, ensure it points to the intended profile directory, not the separately prepared checkout. The dbt engine environment warning previously seen is different from an error and does not explain missing feature rows by itself.

Run tests against the EXISTING models (test queries; no model rebuild or Airbyte refresh):

```powershell
.\.venv\Scripts\dbt.exe test --project-dir .\olist_analytics --select path:models/staging path:models/marts path:models/history path:models/metrics path:models/features path:tests
if ($LASTEXITCODE -ne 0) { throw 'Warehouse tests failed; inspect the failing test.' }
```

This selects production model tests and singular tests, excluding tutorial models. Exact totals can change with new tests; judge statuses and selected resources, not a forced expected total. `target/run_results.json` now describes this test-only command; the copied integration evidence under each Dagster run remains separate.

In BigQuery SQL editor, open `sql/acceptance_checks.sql` from this pack. Run sections separately, using the existing project `retail-data-platform-514710`. These are read-only aggregates and can consume query quota. They check source counts, joins/grain/history, metrics, feature coverage, and partition settings. Do not use CREATE/REPLACE/DROP statements to pass a check.

Expected for the unchanged historical source: 99,441 orders and 112,650 item rows; customer 905,254 snapshots/95,420 customers; product 341,831 snapshots/32,951 products; 25 cutoffs each. If source data legitimately changes, reconcile the new counts rather than hardcoding the old totals. MIN/MAX are shown in local cutoff time and UTC; Sao Paulo daylight saving means UTC clock hours need not be identical across months.

If a table is missing due to sandbox expiration, inspect what expired. A rebuild may be required, but it is a repair step and must be followed by fresh tests/evidence. Existing old artifacts do not prove a recreated table has passed.

## D. Verify Feast independently

Set the path to your existing Google service-account JSON without displaying its contents:

```powershell
$env:GOOGLE_APPLICATION_CREDENTIALS = Read-Host 'Full path to the existing Google service-account JSON'
if (-not (Test-Path -LiteralPath $env:GOOGLE_APPLICATION_CREDENTIALS -PathType Leaf)) { throw 'Credential file not found' }
.\.venv-feast\Scripts\python.exe feature_platform\run_feast_demo.py
if ($LASTEXITCODE -ne 0) { throw 'Feast verification failed.' }
```

This queries BigQuery and writes the local registry, archive online store, and report; it does not train a model. Expected final message: CUSTOMER AND PRODUCT FEATURE DEMO PASSED. It checks historical values, before-first absence, before-cutoff selection, archive online values, and original timestamps. The latest standalone report is not automatically evidence for an earlier Dagster run. Keep their provenance separate.

## E. Inspect the integrated Dagster run and Metabase

Start the existing launcher in a dedicated terminal:

```powershell
.\.venv-dagster\Scripts\python.exe orchestration\start_pipeline.py --check-only
.\.venv-dagster\Scripts\python.exe orchestration\start_pipeline.py
```

Supply Airbyte APPLICATION credentials, not the web password. Set GOOGLE_APPLICATION_CREDENTIALS in this terminal before starting it; environment variables in another PowerShell window are not inherited retroactively. A green connection status is not proof of a successful sync or warehouse build.

In Dagster `http://127.0.0.1:3000`, open the CURRENT retail_pipeline job and verify all five assets. Reload its code location if needed. An older run snapshot may show four assets even when the current job has five.

If a recent complete successful run and its copied evidence already exist, use them for the manual integration record. Do not trigger repeated full refreshes merely to obtain screenshots. If fresh integration is needed, launch Materialize all ONCE; this starts/attaches Airbyte Full Refresh/Overwrite and rebuilds tables. Wait for all five stages, inspect any failures, and retain the run ID. Do not run standalone dbt/Feast commands concurrently with this run.

Open:

- `http://localhost:3001/dashboard/2` — Sales Overview.
- `http://localhost:3001/dashboard/3` — Marketplace Breakdown.

Confirm every card renders without query errors. Compare revenue, orders, AOV, and repeat rate to BigQuery's stored business summary; account for chart rounding and the repeat-rate percent multiplier. Do not average ratios or sum daily distinct buyers. Capture each full dashboard with tooltips/pop-ups closed. Existing chart values must be read before stating business insights.

## F. Prove automatic scheduling

A manual run is NOT schedule evidence. The normal definition is daily 09:00 Asia/Kolkata. Open Dagster Automation/Schedules, find `retail_daily_9am_ist`, inspect daemon health and enable it. Keep the server, daemon, Docker, internet, credentials, and laptop running and prevent sleep. Starting a schedule in the afternoon does not retroactively run today's missed 09:00 tick.

Option 1: let the next actual 09:00 India tick launch the run. Capture the successful tick and its linked completed five-stage run. Record the actual date/time and timezone.

Option 2: a clearly labeled temporary scheduler smoke test can be completed sooner. Do it only when no run is active:

1. Back up `orchestration/definitions.py` to a local file outside the final repository.
2. Temporarily replace ONLY `cron_schedule="0 9 * * *"` with `cron_schedule="*/5 * * * *"` in that file, keeping the same timezone. Reload the code location and confirm the displayed next tick is within five minutes.
3. Enable the schedule. Wait for the automatic tick to create a run; do not press Materialize all.
4. As soon as that run is queued/started, disable the schedule to prevent more runs. Inspect for extra queued runs before proceeding; retain only the intended test run.
5. Let that one run finish. Capture the tick linked to the run and the successful five stages.
6. Restore the backed-up original definition and reload. Confirm `0 9 * * *` and Asia/Kolkata are restored. Enable the daily schedule only if desired and the services can remain available.

Label option 2 as "temporary five-minute automatic schedule smoke test; daily configuration restored." It proves scheduling mechanics, not a historical 09:00 daily execution. Do not leave the temporary schedule enabled or claim a manual launch was scheduled. The existing run limit helps prevent simultaneous runs but does not prevent accumulating queued work.

## G. Collect sanitized evidence

From the extracted completion-pack folder, run:

```powershell
.\scripts\collect_evidence.ps1 -ProjectRoot 'C:\Users\Dell\Documents\retail-data-platform' -DagsterRunId 'f60e3e56-17a8-4255-84af-1e5d354aaa90'
```

For a new integration/schedule run, replace that ID with the actual new run ID. The collector reads the four copied dbt artifacts and that run's copied Feast report, writes only aggregate allowlisted data, and fingerprints the inputs. It does not launch jobs, read keys, copy rows, or modify models. It cannot prove a schedule triggered the run; add the tick/run screenshots separately.

Collect these screenshots/recordings with personal account panels hidden:

| Evidence | What must be visible |
|---|---|
| Unit checks | Command and Ran ... tests / OK |
| dbt current tests | PASS/WARN/ERROR counts and completion time |
| BigQuery aggregates | Row/grain/metric/feature checks, without entity records |
| Feast terminal | Both entity checks and final passed message |
| Dagster integration | Run ID, all five stages, completed status |
| Schedule | Tick status/time and link to the same run |
| Metabase | Both dashboards with rendered cards |

Finish the recording after the checks. Keep raw logs/evidence private; publish only reviewed aggregate reports and sanitized images. Leave semantic-engine validation, missing costs, or any failing check explicitly pending.
