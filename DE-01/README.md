# DE-01 — Enterprise Data Platform with Orchestration and Data Quality

A local data engineering project that ingests PostgreSQL, REST API and CSV data,
captures Northwind database changes continuously, builds tested analytical tables,
blocks transformations on invalid data, sends email alerts, and catalogs datasets
and dbt lineage in DataHub.

Author: Akhilesh Vanaparthy · Nexvia Technologies Data Engineering internship.
Documentation updated: 27 November 2026. This is a laptop demonstration using
sample business data, single-node services, and Airflow standalone.

## Verified results

The following were observed in the author's local runs and shared execution
screenshots, rather than inferred from configuration alone:

| Check | Observed result |
|---|---|
| API, CSV and database demo ingestion | Successful DAG; 10 records per input; reruns retain 10 rather than append duplicates |
| Northwind source and warehouse snapshots | 91 customers, 77 products, 830 orders, 2,155 order lines |
| Continuous CDC | INSERT, UPDATE and DELETE reached the warehouse without an Airflow trigger; audit contained c/u/d events |
| dbt | 9 models and 30 data tests completed; console reported PASS=40, including model/hook results |
| Incremental change test | Test order 32000: quantity 2 and net amount 20; update to quantity 3 and amount 30; delete removed its fact row |
| Restored business baseline | 2,155 lines, 830 distinct orders, net sales amount 1,265,793.04 |
| GX blocking and recovery | Invalid in-memory fixture failed the gate and blocked the next three tasks; a new live run passed |
| Notifications | Failure and deadline test emails received; screenshots included in evidence |
| DataHub | Warehouse source succeeded; fact_sales exposed 12 columns; dbt lineage connected intermediate, fact and summary models |
| Scheduled execution | 26 Nov scheduled run succeeded in 39.324 s; due 09:00 IST, actually started 15:05:57 IST |

The late start verifies scheduler-triggered execution, not punctual delivery.
Its exact cause was not established. No throughput, capture-latency or production
availability benchmark is claimed. See [validation](docs/VALIDATION_FINAL.md).

## Architecture and responsibilities

```mermaid
flowchart TD
    subgraph Inputs["Data sources"]
        API["REST API"]
        CSV["CSV files"]
        PG["Source PostgreSQL"]
    end

    subgraph Batch["Batch ingestion"]
        AF["Airflow ingestion DAGs"]
        RAW["Warehouse raw layer"]
        API --> AF
        CSV --> AF
        PG --> AF
        AF --> RAW
    end

    subgraph CDC["Continuous change capture"]
        DEB["Debezium"]
        BROKER["Redpanda broker"]
        SINK["CDC consumer"]
        MIRROR["Warehouse CDC mirror"]
        PG --> DEB
        DEB --> BROKER
        BROKER --> SINK
        SINK --> MIRROR
    end

    subgraph Transform["Airflow transformation workflow"]
        GX["Great Expectations quality gate"]
        DBT["dbt staging and intermediate models"]
        MARTS["Sales fact and summary marts"]
        MIRROR --> GX
        GX -->|Pass| DBT
        DBT --> MARTS
    end

    GX -->|Failure notification| EMAIL["Email alerts"]
    RAW -.->|Metadata| HUB["DataHub: catalog and lineage"]
    DBT -.->|Metadata and lineage| HUB
    MARTS -.->|Metadata| HUB
```

CDC runs continuously as services. Airflow coordinates batch jobs and bounded
transformation runs. DataHub collects metadata; it does not replace the warehouse
or transfer business rows through the pipeline.

| Technology | Role / tested configuration |
|---|---|
| Docker Compose | Local services, named-volume persistence, isolated DE-01 network |
| PostgreSQL 16.6 | Source databases, warehouse, separate Airflow metadata database |
| Airflow 3.1.7 | Scheduling, dependencies, retries, GX/dbt tasks and callbacks |
| Debezium | PostgreSQL connector; running instance reported 3.3.2.Final; image tag is 3.3 |
| Redpanda v25.1.9 | Single-node Kafka-compatible event transport |
| Python | Batch loaders, idempotent CDC consumer, checks and alert delivery |
| dbt-core 1.9.8 / dbt-postgres 1.9.1 | SQL models, incremental fact, tests and artifacts |
| Great Expectations 0.18.22 | Direct PandasDataset expectation execution in isolated venv |
| DataHub server v1.6.0.4 | Local quickstart catalog; ingestion CLI override 1.6.0.17 |
| Gmail SMTP | Failure and queued-run deadline notifications via local App Password |

## Repository layout

```text
DE-01/
  compose.yaml                 # PostgreSQL and Airflow
  compose.override.yaml        # source logical WAL, Redpanda, Debezium, sink
  compose.dbt.yaml             # manual one-off dbt runner
  Dockerfile                   # Airflow plus isolated dbt/GX environments
  dags/                        # ingestion, Northwind batch, transform, alert test
  pipeline/                    # ingestion, quality, dbt/GX and alert helpers
  cdc/                         # connector config, consumer, contract tests
  dbt/                         # models, macros, tests, profiles, build image
  gx/                          # GX environment and fixture tests
  data/                        # synthetic CSV and Northwind SQL fixture
  sql/                         # initial schemas and demo queries
  tests/                       # ingestion integration tests
  datahub/                     # recipes; local artifacts excluded from Git
  docs/                        # current guides plus historical milestone notes
  evidence/public/             # selected sanitized evaluation evidence
  Refresh-DataHubArtifacts.ps1 # copy latest successful Airflow dbt artifacts
  Run-Dbt.ps1                  # optional manual build/test/docs
  Start-CDC.ps1                # start/register matching CDC connector
  Test-CDC.ps1                 # controlled customer insert/update/delete test
```

## Prerequisites

- Windows PowerShell and Docker Desktop running Linux containers.
- Internet for container images, package installs and the sample REST API.
- Python 3.11 for the optional Windows DataHub CLI environment.
- Sufficient free disk/RAM for the services. DataHub is a separate multi-service
  stack; it can be stopped when not needed. The inspected host exposed 16 CPUs and
  about 7.6 GB RAM to Docker; this is an observed host setting, not a minimum.
- This README assumes commands run from the DE-01 directory. A public checkout
  should contain the source files and Northwind fixture listed above.

```powershell
cd "$env:USERPROFILE\Documents\data-pipeline\DE-01"
docker info --format '{{.ServerVersion}}'
docker compose config --quiet
```

Local access: Airflow http://localhost:8085, Debezium API http://localhost:8086,
warehouse host endpoint 127.0.0.1:55432, DataHub http://localhost:9002.
Inside the DE-01 Docker network, warehouse is `warehouse:5432`.
Committed database passwords are local demo values. They must be replaced for
any shared deployment. Personal email secrets belong only in ignored local files.

## Start an existing installation

```powershell
docker compose up -d source warehouse broker debezium cdc-sink airflow-db airflow
docker compose ps
Invoke-RestMethod http://localhost:8086/connectors/de01-northwind-cdc/status |
    ConvertTo-Json -Depth 6
docker compose exec airflow airflow dags list-import-errors
```

Both connector and connector-task states must be RUNNING. If a connector has not
yet been registered, use `Start-CDC.ps1` after loading the source database.
Read the generated Airflow password locally, log in as admin, and unpause the
required DAGs. Do not put the generated password in the repository.

```powershell
docker compose exec airflow cat /opt/airflow/simple_auth_manager_passwords.json.generated
```

Trigger `de01_transform` with `gx_fixture=live` for ordinary runs. Its daily
schedule is `0 9 * * *` in Asia/Kolkata. The computer, Docker engine and Airflow
services must be available for the scheduler to run on time.

## First installation on an empty machine

1. Clone/extract the complete codebase, enter DE-01, and run the configuration check.
2. Build/start the source, warehouse and Airflow services:

```powershell
docker compose up -d --build source warehouse airflow-db airflow
```

3. Import the bundled Northwind SQL into a NEW empty source database. Do this only
   on first installation. If `northwind` already exists, inspect it instead of
   reimporting or dropping it.

```powershell
docker compose exec source createdb -U demo northwind
# Stop here if createdb failed; an existing DB is not a reason to overwrite it.
docker compose cp .\data\northwind.sql source:/tmp/de01-northwind.sql
docker compose exec source psql -U demo -d northwind -v ON_ERROR_STOP=1 -f /tmp/de01-northwind.sql
```

4. Start CDC and register its connector, then wait for snapshot completion:

```powershell
powershell -ExecutionPolicy Bypass -File .\Start-CDC.ps1
docker compose exec warehouse psql -U warehouse -d warehouse -c "SELECT source_table, COUNT(*) FROM cdc_northwind.current_rows GROUP BY source_table ORDER BY source_table;"
```

5. In Airflow, run `de01_ingestion` to demonstrate API/CSV/database inputs and
   `de01_northwind` to demonstrate typed batch snapshots. Then run
   `de01_transform` with `gx_fixture=live`. Wait for all five tasks to succeed.
6. Configure alerts and DataHub below. They are separate steps; a successful DAG
   alone does not prove email delivery or lineage ingestion.

The Airflow image already includes isolated dbt/GX environments. The historical
Install-GX/Connect-AirflowDbt scripts were incremental installers and are not
required when the current Dockerfile and complete source tree are present.

## DAGs and data semantics

| DAG | Purpose |
|---|---|
| de01_ingestion | Synthetic database accounts + CSV regions + JSONPlaceholder users into raw and demo preview |
| de01_northwind | Four-table Northwind batch snapshot with reconciliation |
| de01_transform | check_cdc_ready → gx_quality_gate → dbt_build_and_test → dbt_docs → verify_business_marts |
| de01_alert_test | Manual failure/deadline notification acceptance tests |

The 10-row demo and Northwind business flow are separate examples. There is no
claim that fake API users are real Northwind customers or are business-joined to
the sales mart. Northwind is sample business data, not a Kaggle dataset or real
customer activity. Its provenance is https://github.com/pthom/northwind_psql.
JSONPlaceholder provenance: https://jsonplaceholder.typicode.com/.
Preserve upstream attribution/license notices for redistributed fixtures.

Rerunning batch ingestion replaces snapshots without adding duplicates. CDC uses
upserts/deletes keyed by source primary keys. The fact model uses content-signature
comparison and deletion reconciliation. These are three different load mechanisms.

## Models and business definitions

| Layer | Relations | Grain |
|---|---|---|
| raw_northwind | customers, products, orders, order_details | Typed batch source records |
| cdc_northwind | current_rows and four table-specific views | Current source row keyed by table + JSON key |
| de01_staging | stg_customers, stg_products, stg_orders, stg_order_details | Typed current entities/order lines |
| de01_intermediate | int_order_lines | One product line per order, joined to order header |
| de01_marts | fact_sales | One order line, key order_item_key |
| de01_marts | customer_summary, product_summary, monthly_sales | One customer / product / calendar month |

Gross sales = order-line unit_price × quantity.
Net sales = gross sales × (1 − discount). Freight and taxes are excluded.
Use the historical order-line price, not the current product price.
The dataset has no explicit currency field; totals are deliberately not labelled
INR/USD/BRL. See [data dictionary](docs/DATA_DICTIONARY.md) and
[SQL walkthrough](docs/SQL_WALKTHROUGH.md).

```powershell
docker compose exec warehouse psql -U warehouse -d warehouse -c "SELECT COUNT(*) AS order_lines, COUNT(DISTINCT order_id) AS orders, ROUND(SUM(net_sales_amount),2) AS net_sales_amount FROM de01_marts.fact_sales;"
docker compose exec warehouse psql -U warehouse -d warehouse -c "SELECT run_id, completed_at, summary FROM audit.airflow_dbt_runs ORDER BY completed_at DESC LIMIT 5;"
```

For an optional manual build, wait until no Airflow transformation is running:

```powershell
powershell -ExecutionPolicy Bypass -File .\Run-Dbt.ps1
```

The manual runner bypasses the Airflow GX task. It is a development tool, not the
preferred quality-gated production path. Never overlap manual and Airflow builds;
their locks do not coordinate with each other.

## Quality, tests and email alerts

GX checks nonempty inputs, null/duplicate keys, composite order-line uniqueness,
names, quantities, prices, discounts, dates and relationships. Select
`gx_fixture=invalid` only for a deliberate failure demonstration. It corrupts an
in-memory copy, not the source/warehouse. The gate must fail and downstream dbt,
docs and verification must be upstream_failed. Recover with a NEW live run.

```powershell
docker compose exec airflow python -m unittest discover -s /opt/airflow/project/tests -v
docker compose exec cdc-sink python -m unittest -v
docker compose exec airflow /opt/de01-gx/bin/python -m unittest discover -s /opt/airflow/project/gx -p test_gate.py -v
```

These are separate test suites; see validation notes before interpreting coverage.
`Test-CDC.ps1` changes a labelled test customer and verifies delivery. Run it only
when the source/CDC/warehouse are healthy and no other test uses that ID.

Set up SMTP privately with `Setup-EmailAlerts.ps1`; its hidden prompt takes a
Google App Password, not the normal Google password. The ignored
`alert_settings.local.json` holds personal credentials. An example file is
provided for a fresh checkout. Never publish the local settings file.

The main DAG sends failure callbacks after retries are exhausted and a deadline
callback 30 minutes after the run is queued. Run timeout is 35 minutes. This is
a run-duration threshold, not an alert for a missing 09:00 run or a source-freshness
SLA. Intentional test DAG modes are failure and deadline; actual emails were
received in both tests. See [runbook](docs/RUNBOOK.md).

## DataHub catalog and dbt lineage

DataHub uses its own quickstart Compose project, separate from DE-01. Start its
existing quickstart with the installed `.venv-datahub` CLI as documented in
[DataHub operations](docs/DATAHUB_OPERATIONS.md). Warehouse ingestion uses
`warehouse:5432` after connecting the DataHub actions container to the DE-01
network. Register only the five business schemas listed in that guide.

Use ingestion CLI override `1.6.0.17` on BOTH UI sources. Version 1.6.0 failed
installing sqlglotc 30.8.0. The verified override resolved the installation.
The dbt source reads manifest/catalog files inside the actions container.

```powershell
powershell -ExecutionPolicy Bypass -File .\Refresh-DataHubArtifacts.ps1
```

Then rerun DE01 dbt Lineage in DataHub. The helper copies from the latest
successful Airflow verification receipt; it does not run dbt or change marts.
Recipes are in `datahub/`. The earlier accepted import used manual dbt artifacts
generated on 25 Nov; the helper is supplied to keep later imports current.

Verified graph: int_order_lines → fact_sales → customer_summary/monthly_sales/
product_summary, with dbt transformations and corresponding PostgreSQL relations.
Expand upstream to inspect staging/source nodes. A complete original source
database → Debezium topic → consumer lineage is not yet emitted automatically.

## Persistence, recovery and limitations

- Source, warehouse, Airflow metadata/home and broker use named volumes. DataHub
  has its own volumes. Stopping containers preserves those volumes.
- Named volumes are not backups. Code belongs in Git; databases need dumps and
  CDC recovery must coordinate source, broker and warehouse offset history.
- At-least-once delivery with idempotent application; no distributed exactly-once
  guarantee, broker HA or tested disaster recovery claim.
- Cross-table CDC is eventually consistent. GX validates an in-memory snapshot;
  dbt subsequently reads live views. Marts commit separately, not as one atomic
  publication. Avoid concurrent source experiments during demonstrations.
- The 1 GB source WAL-retention cap and broker retention can make a long outage
  unrecoverable by restart alone. Do not delete slots/topics/offsets to hide this.
- Incremental comparison still scans this small dataset. Historical SCD2,
  production IAM, missing-run detection and capture-lag monitoring are future work.
- DataHub import has documented warnings about naming and the non-table dbt
  safety hook; all nine model SQL parses succeeded. Stats were not collected.

```powershell
# Stop DE-01 without deleting data; DataHub is a separate project.
docker compose stop
```

Do not run volume-deleting commands or factory-reset Docker to resolve ordinary
errors. The [runbook](docs/RUNBOOK.md) covers diagnosis, restart and backups.

## Presentation and evidence.

- [Evidence and verification record](docs/VALIDATION_FINAL.md)
- [SQL walkthrough and learning assessment](docs/SQL_WALKTHROUGH.md)

This DE-01 documentation accompanies the complete project source, tests, setup,
architecture, results, demo and reflection.
No repository has been published or portal form submitted by this documentation update.


## Documentation precedence

This README and the final guides linked above describe the verified state on
28 Nov 2026. STEP2–STEP7 guides are historical installation notes and contain
earlier pending-status statements. They are retained for implementation history,
not the current acceptance record.
