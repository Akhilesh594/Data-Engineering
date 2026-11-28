# Test evidence and performance report

Prepared 17 November 2026 from existing local artifacts. Evidence mode: inspection of saved results, not re-execution. Initial live access was unavailable; a subsequent read-only Dagster inspection confirmed the manual integration run and current scheduler state, as recorded below.

## Subsequent live Dagster inspection and supplied screenshot

The user supplied `Google Chrome Appshot 2026-11-17T09-59-39.324Z.jpg` (retained with this conversation as Library file `libfile_2767252e4a0c8191b379df91360c5abe`). It shows run f60e3e56 as manually launched, successful, created 16 November at 20:48, and lasting 11 minutes 10 seconds. The runs-list screenshot alone does not display all five individual steps.

A read-only query of the active Dagster server independently confirmed overall SUCCESS and SUCCESS for airbyte_raw, olist_staging, olist_warehouse, olist_history_metrics, and olist_ml_features. Returned timestamps imply approximately 670.384 seconds of run execution. This is the observed duration of this specific run, not a general full-refresh runtime guarantee.

The schedule retail_daily_9am_ist is configured with cron `0 9 * * *`, timezone Asia/Kolkata, and current state STOPPED. The scheduler daemon was healthy. Ticks at 09:00 IST on 15 and 16 November have status SUCCESS, but their linked run IDs returned RunNotFoundError. A successful tick is not proof of a completed pipeline, and no reason for the missing records is asserted. Automatic execution was unverified at the 17 November inspection; the successful 18 November scheduled run is documented below.

The structured inspection is `evidence/dagster_live_check_2026-11-17.json`. No run was launched and no schedule was enabled/changed. The screenshot is referenced here; its image bytes are not included in this ZIP. Export the supplied screenshot or capture the run detail again as a reviewed image for the final submission evidence folder.

## Update: successful scheduled execution — 18 November 2026

The scheduled run `022f3c43` was launched automatically by
`retail_daily_9am_ist`. The run-detail screenshot shows a start
time of approximately 09:00 IST, overall Success, all five steps
succeeded, and a displayed duration of 13 minutes.

Evidence: the scheduled-success and run-steps screenshots
in `../evidence/Screenshots/`.

This confirms one successful scheduled execution. It does not
guarantee future availability or on-time execution while the
local services are stopped.

## Grounded integrated dbt evidence

Selected saved run: `f60e3e56-17a8-4255-84af-1e5d354aaa90`. Its evidence directory contains all four dbt phase artifacts and the copied Feast verification report.

| Phase | Model successes | Test passes | Recorded dbt elapsed seconds |
|---|---:|---:|---:|
| Staging | 9 | 31 | 94.323 |
| Warehouse | 5 | 22 | 70.586 |
| History and metrics | 5 | 18 | 83.901 |
| ML features | 3 | 13 | 66.331 |
| Total executions | 22 | 84 | Not an end-to-end runtime |

There are 78 distinct SQL test IDs across these phases. Six test executions repeat across phase boundaries. Do not describe 84 executions as 84 unique tests or 106 test passes: the latter would mix successful models and tests.

All recorded resource statuses in these four artifacts were `success` or `pass`. The supplied screenshot identifies this run as manual, and the subsequent live inspection confirms its five-step overall success. Scheduled execution was subsequently verified on 18 November 2026. Run 022f3c43 was launched by retail_daily_9am_ist, and all five steps succeeded with a displayed duration of 13 minutes.

## Feast verification

The copied report records `status=passed`, `mode=historical_archive_demo`, Feast 0.68.0, starting 16 November 2026 at 20:55:08 IST and finishing at 20:59:21 IST. Recorded total duration: 252.332 seconds.

| Entity | Feature rows | Distinct entities | Monthly cutoffs |
|---|---:|---:|---:|
| Customer | 905,254 | 95,420 | 25 |
| Product | 341,831 | 32,951 | 25 |

Both entity checks reported success for sampled historical values, missing values before the first snapshot, prior-snapshot selection immediately before the final cutoff, archive online values, and original timestamps. Each retrieval comparison used five entities. SQL coverage/grain checks complement the samples.

| Operation | Customer seconds | Product seconds |
|---|---:|---:|
| Historical retrieval | 22.767 | 23.283 |
| Archive materialization | 85.059 | 25.574 |
| Online lookup of five sampled entities | 0.0420 | 0.0157 |

These are single observed local run timings. They are not average latency, p95, a per-entity latency guarantee, a load test, or full-pipeline throughput. Total report time includes additional setup/source queries, so it differs from simply adding the listed operations. No model was trained, so no prediction accuracy is reported.

## Offline checks

The inspected source defines 13 mocked Airbyte client tests and six feature comparison tests. The separately prepared publication checkout previously passed GitHub CI, including definition validation. Its connection/path configuration differs from the working installation. Run the checks in `TECHNICAL_CHECKS.md` against the CURRENT working project and retain fresh output; do not use the earlier CI result as proof of a current local run.

## Evidence generated by this pack

`evidence/inspected-run/observed_run_summary.json` was generated by the included collector against this selected run. It contains aggregate counts, statuses, timing fields, source-file SHA256 fingerprints, and run provenance. It excludes entity IDs, example records, credentials, and compiled SQL. Hashes identify the inspected input bytes; they are not an independent signature or authenticity certification.

The collector was exercised successfully against the existing artifacts and its PowerShell syntax was checked. It intentionally does not read service-account files, invoke cloud jobs, or mutate models. A report marked passed means the inspected artifacts passed its checks, not that current services are online.

## Current evidence and remaining deliverables

The evidence folder includes:
- Warehouse-test output showing 78 passing tests.
- Airbyte and feature unit-test screenshots.
- Successful Dagster definition validation.
- Scheduled-run success and five-step execution screenshots.
- BigQuery warehouse and customer-history screenshots.
- Sales Overview and Marketplace Breakdown screenshots.
- SQL-to-chart comparison screenshots for categories, seller
  states, order statuses and top sellers.

The saved Feast verification report records a passed run on
28 November 2026. The completed Feast verification screenshot is included in evidence/Screenshots/11_feast_customer_product_passed.png

Remaining deliverables:
- Personally completed individual reflection.
- Working-demo recording and its accessible link.
- Final presentation.
- Final review of staged GitHub files.

The source dataset lacks product cost/COGS, so actual margin
remains unavailable and is documented as a limitation.