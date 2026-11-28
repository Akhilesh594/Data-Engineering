# Verification record — 28 November 2026

This record distinguishes observed runtime results from configuration
and code review. Seventeen supporting screenshots are included in
evidence/public/screenshots/.


| Requirement | Evidence observed | Scope / remaining limit |
|---|---|---|
| Docker source/warehouse/Airflow | Healthy databases; successful DAGs | Local deployment only |
| API + CSV raw ingestion | de01_ingestion success; all three raw inputs 10 rows | Synthetic fixtures and fake API users |
| Batch reliability | Five ingestion integration tests reported OK | Not a production load test |
| Northwind snapshot | Source/raw counts 91/77/830/2155 and successful batch DAG | Snapshot refresh independent from CDC |
| CDC insert/update/delete | Test-CDC.ps1 reported all three delivered, c/u/d audit present, no Airflow trigger | Exactly-once, long-outage recovery and crash fault injection not established |
| dbt layering/tests | 9 models, 30 data tests; PASS40 with 0 errors/warnings/skips in displayed build | PASS40 includes non-test execution results |
| Incremental fact | Test order 32000: qty2/net20, qty3/net30, then zero remaining lines | Specific controlled example, not arbitrary workload proof |
| Restored totals | 2155 lines, 830 orders, 1265793.04 | No currency/throughput claim |
| GX fail/recover | Invalid fixture stopped gate; next three tasks upstream_failed; new live run succeeded | Fixture in memory, no corrupt source mutation |
| Email | Failure and deadline messages received; events.jsonl smtp_accepted | Tests do not prove delivery during arbitrary outages |
| Scheduled execution | Scheduled Nov 26 run successful, 39.324s; scheduled Nov 25 run also successful | Actual starts late; punctual daily SLA unverified |
| DataHub warehouse | Source green Success; fact_sales has12 columns | Profiling disabled |
| DataHub dbt | 22 reported assets:9 models,4 sources,9 datasets; linked graph visible | Three documented warnings; full CDC-system lineage not emitted |

## Scheduled-run timing

| Due time (IST) | Actual start (IST) | Duration | State |
|---|---|---|---|
| 25 Nov 2026 09:00 | 25 Nov 2026 14:47:26 | 18.230s | Success |
| 26 Nov 2026 09:00 | 26 Nov 2026 15:05:57 | 39.324s | Success |

Airflow screenshot run IDs use UTC03:30 corresponding to IST09:00. These prove
the run type is Scheduled rather than Manual. Offline services are a possible
explanation for the delay, but the exact cause has not been established.
Keep a later run's scheduler continuously available before claiming on-time delivery.

## DataHub warning analysis

- URN lowercasing: default was not explicitly configured, so existing identifiers
  were preserved. Existing names are lowercase; no observed identity mismatch.
- Missing catalog node: operation.de01_northwind.de01_northwind-on-run-start-0.
  This is a hook operation, not a persisted table that should expose columns.
- Unsupported SQL: that same hook's PostgreSQL DO block checks for empty CDC
  inputs. DataHub cannot derive column lineage from it. Keep the safety hook.

Report counters showed sql_parser_successes=9, parse_failures=0,
table_errors=1, node_cll_failures=0 and no node emission failures. This supports
model parsing and hook-specific warning attribution, not a guarantee that every
possible column edge is complete. Inspect relevant column lineage separately.
The accepted catalog/manifest were generated on 25 Nov before the 26 Nov import.

## Reproduce selected checks

```powershell
docker compose exec airflow airflow dags list-import-errors
docker compose exec warehouse psql -U warehouse -d warehouse -c "SELECT source_table, COUNT(*) FROM cdc_northwind.current_rows GROUP BY source_table ORDER BY source_table;"
docker compose exec warehouse psql -U warehouse -d warehouse -c "SELECT COUNT(*) AS order_lines, COUNT(DISTINCT order_id) AS orders, ROUND(SUM(net_sales_amount),2) AS net_sales_amount FROM de01_marts.fact_sales;"
docker compose exec warehouse psql -U warehouse -d warehouse -c "SELECT run_id, completed_at, summary FROM audit.airflow_dbt_runs ORDER BY completed_at DESC LIMIT 3;"
```

Run mutation/invalid-fixture/notification tests only as deliberate demos; they
create expected failed runs or real messages. Existing failed GX/alert-test runs
are evidence of the controlled negative cases and should not be marked successful.

## Latest runtime verification — 28 November 2026

The submission copy at D:\DE-01 was tested using the existing
local services and databases.

| Check | Result |
|---|---|
| Airflow DAG imports | No import errors |
| Ingestion integration tests | 5 passed |
| Great Expectations quality-gate tests | 5 passed |
| Alert contract tests | 5 passed |
| CDC integration | Insert, update, delete and audit checks passed |
| Transformation workflow | All five tasks succeeded |
| Transformation duration | 36.477 seconds |

Screenshots 14–17 document these runtime checks.
A fresh installation with empty databases has not been tested.

## Evidence included
 evidence/public/screenshots/

01-ingestion-success.png
02-cdc-test.png
03-dbt-tests.png
04-warehouse-results.png
05-gx-invalid-block.png
06-gx-live-recovery.png
07-failure-email.png
08-deadline-email.png
09-datahub-columns.png
10-datahub-lineage.png
11-scheduled-run.png
12-project-containers.png
13-datahub-containers.png
14-runtime-gx-alert-tests.png
15-runtime-ingestion-tests.png
16-runtime-cdc-test.png
17-runtime-transform-success.png
