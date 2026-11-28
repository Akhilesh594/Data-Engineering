# DE-04: Analytics Warehouse with ML Feature Platform

A historical retail analytics and feature platform built with PostgreSQL, Airbyte, BigQuery, dbt, Dagster, Feast, and Metabase. The source is the [Olist Brazilian E-Commerce dataset](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce).

## Problem and outcome

Raw marketplace data separates orders, items, customers, sellers, products, payments, and reviews. This project creates consistent analytical models and reusable customer/product features, with tests and orchestration to prevent downstream use of failed stages.

The demonstrated output is two Metabase dashboards, a dimensional warehouse with observed customer history, and verified historical/archive-online feature retrieval. There is no trained prediction model and no claim of real-time streaming or current production features.

## Architecture

```mermaid
flowchart TD
  K["Kaggle CSV files"] --> P["PostgreSQL source"]
  P --> A["Airbyte full-refresh ingestion"]
  A --> B["BigQuery raw dataset"]
  B --> D["dbt staging and star schema"]
  D --> H["Customer history and metric tables"]
  H --> M["Metabase dashboards"]
  H --> F["Monthly customer/product features"]
  F --> S["Feast offline and archive online retrieval"]
  G["Dagster orchestration and tests"] -. "controls" .-> A
  G -. "controls" .-> D
  G -. "controls" .-> H
  G -. "controls" .-> F
```

## Features

- Nine source tables loaded into PostgreSQL and ingested by Airbyte into `olist_raw`.
- Nine typed staging views, an order-item sales fact, four dimensions, observed Type 2 customer history, three metric tables, and three feature models.
- Revenue, delivered orders, AOV, and repeat-buyer rate with documented eligibility rules.
- Monthly customer and product features with cutoff-coverage, grain, reconciliation, and time-boundary checks.
- Feast BigQuery historical retrieval and local SQLite archive serving demonstration.
- Five dependent Dagster asset bundles and a daily 09:00 Asia/Kolkata schedule.
- Metabase Sales Overview and Marketplace Breakdown: ten custom questions.

## Observed evidence

The saved 16 November 2026 integration artifacts contain 22 successful model builds and 84 passing SQL-test executions across four dbt phases (78 unique test IDs). Both Feast entities passed sampled historical/online comparisons and time-boundary checks. Customer features: 905,254 snapshots / 95,420 customers; product features: 341,831 snapshots / 32,951 products; 25 cutoffs each.

On 18 November 2026, Dagster automatically launched retail_pipeline through retail_daily_9am_ist. All five steps succeeded, with a displayed duration of 13 minutes. Screenshots are available in evidence/Screenshots/. Clean-machine reproduction remains unverified.

## Local requirements and execution

Tested working environment: Windows PowerShell, Python 3.11.9, Docker Desktop/WSL2, PostgreSQL 17, local Airbyte, BigQuery US datasets, and Metabase. Top-level versions recorded in this project are dbt Core 1.12.7, dbt-bigquery 1.12.3, Dagster 1.13.30, and Feast 0.68.0. The live installation uses separate `.venv`, `.venv-dagster`, and `.venv-feast` environments.

See [fresh-machine installation](docs/INSTALLATION.md) for source imports, environment setup, profile template, and connection configuration. For the existing installation:

```powershell
Set-Location 'C:\Users\Dell\Documents\retail-data-platform'
.\.venv-dagster\Scripts\python.exe orchestration\start_pipeline.py --check-only
.\.venv-dagster\Scripts\python.exe orchestration\start_pipeline.py
```

Supply Airbyte application credentials privately. The check-only command obtains an authentication token and checks the configured connection, but starts no sync. Starting the dev server also starts no manual sync. In Dagster, open Jobs > retail_pipeline > Materialize all when a rebuild is intended.

Google credentials must remain outside source control and be accessible through the existing dbt profile and `GOOGLE_APPLICATION_CREDENTIALS`. Never paste a service-account key into a README. Full installation and verification steps are in [technical checks](docs/TECHNICAL_CHECKS.md); fresh-machine recreation is a separate acceptance check.

New schedules start disabled in code; the enabled state of an existing deployment is stored by Dagster and must be inspected. Services, daemon, laptop, credentials, and internet must remain available for local schedules.

## Documentation

- [Architecture](docs/ARCHITECTURE.md)
- [All production model definitions](docs/MODEL_DICTIONARY.md)
- [Metric contracts](docs/METRIC_DEFINITIONS.md)
- [Technical verification](docs/TECHNICAL_CHECKS.md)
- [Grounded results and performance](docs/TEST_EVIDENCE.md)

## Limitations and delivery

This is a batch historical platform. Customer history is reconstructed from observations, not audited move timestamps. ML availability is approximated from event times. Source costs are absent, so margin is NULL with an explanatory note. A formal semantic engine is not deployed. Sandbox table expiration still applies. Metabase charts query BigQuery; they are not stored inside Dagster.