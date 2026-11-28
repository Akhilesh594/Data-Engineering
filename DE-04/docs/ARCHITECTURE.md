# Architecture and boundaries

## Platform responsibilities

| Component | Responsibility | Current location |
|---|---|---|
| Kaggle files | Historical source records | Downloaded locally; not redistributed in Git |
| PostgreSQL `retail_source.raw` | Simulated operational source | Local Docker, persistent volume |
| Airbyte | Batch transport, Full Refresh/Overwrite | Local abctl-managed installation |
| BigQuery `olist_raw` | Landed source tables | Google Cloud, US |
| dbt / `olist_analytics` | Typed staging, warehouse, history, metrics, features | Local Python process executes SQL in BigQuery |
| Dagster | Dependencies, execution, schedule, run evidence | Local dev server and daemon |
| Metabase | Business SQL and charts | Local Docker; queries BigQuery |
| Feast | Feature definitions, historical retrieval, archival materialization | BigQuery offline; local registry and SQLite online |

The operational source and analytical warehouse are separate. BigQuery is already cloud-hosted; local interfaces do not make the whole system an always-on cloud deployment.

## Star schema

```mermaid
erDiagram
  DIM_CUSTOMER ||--o{ FACT_SALES : customer_key
  DIM_PRODUCT ||--o{ FACT_SALES : product_key
  DIM_STORE ||--o{ FACT_SALES : store_key
  DIM_DATE ||--o{ FACT_SALES : date_key
  DIM_CUSTOMER_HISTORY ||--o{ FACT_SALES_HISTORY : customer_version_key
  FACT_SALES ||--|| FACT_SALES_HISTORY : sale_key
```

These are intended logical relationships backed by tests, not declared/enforced BigQuery foreign keys. `fact_sales` grain is `(order_id, order_item_id)`. Sellers are the documented store equivalent. Stable buyers use `customer_unique_id`; `customer_id` identifies an order-associated profile. Historical matching uses purchase time and start-inclusive/end-exclusive validity.

Payments and reviews can have multiple records per order. They are retained in staging and are not directly joined into the sales fact, avoiding item duplication and inflated revenue.

## Dagster control flow

| Asset | Dependencies and work |
|---|---|
| `airbyte_raw` | Validate connection, start/attach sync, wait for success |
| `olist_staging` | After ingestion; build/test nine staging views |
| `olist_warehouse` | After staging; build/test fact and dimensions |
| `olist_history_metrics` | After warehouse; build/test observed history and metrics |
| `olist_ml_features` | After history/metrics; build/test features and verify Feast |

Each dbt phase requires successful execution and non-empty run results. Failure blocks downstream work. Temporary GET monitoring failures are retried; ambiguous job-creation POST failures are not automatically retried. The explicit resume mechanism validates the job's connection and status. Cancelling Dagster does not prove the Airbyte remote job stopped.

## Data time and feature serving

All business sales periods use purchase dates and delivered-order eligibility. Feature windows use placed-order events before a monthly cutoff; no retrospective final-status filter or delivery/review outcome is used. Naive purchase timestamps are interpreted as America/Sao_Paulo by explicit assumption.

Historical feature views use a 35-day TTL and are offline-only. Separate archive online views allow old 2018 values and retain their original timestamps. These views demonstrate mechanics; they are not fresh inputs for present-day predictions. The BigQuery work dataset is `olist_feast_work`.

## Storage and access

PostgreSQL data, Metabase application state, Dagster history, and Feast local state need preservation across restarts. Do not delete volumes to fix connectivity. Do not publish admin interfaces or port 5432 as a substitute for deployment. Use environment/configuration references for credentials and keep keys outside source control.

BigQuery sandbox expiration applies even to unpartitioned tables. Historical feature tables were made unpartitioned with entity clustering after an empty-table incident; removing partitioning does not establish infinite retention.
