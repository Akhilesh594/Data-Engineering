# Data dictionary and business definitions

## Provenance

Northwind SQL came from https://github.com/pthom/northwind_psql. The bundled
compatible file removed obsolete PostgreSQL `SET default_with_oids = false;`.
It is sample business data, not live customer data and not a Kaggle import.
The original download is retained locally as data/northwind_original.sql.
The API demo uses https://jsonplaceholder.typicode.com/users and synthetic CSV/
database fixtures; matching demo IDs are a teaching convention.

## Names and grain

Source `northwind` is a database inside the source container. `raw_northwind` and
`cdc_northwind` are schemas inside the separate warehouse database. Schema names
do not identify separate servers.

| Relation | Grain / key | Purpose |
|---|---|---|
| northwind.public.customers | customer_id | Source customer |
| northwind.public.products | product_id | Source product |
| northwind.public.orders | order_id | Order header |
| northwind.public.order_details | order_id + product_id | Product line within an order |
| raw_northwind.* | Same source keys | Typed batch snapshots |
| cdc_northwind.current_rows | source_table + row_key | JSONB current mirror, applied offset/time |
| cdc_northwind.customers/products/orders/order_details | Same source keys in row_key | Table-filtered mirror views with JSON payload |
| de01_staging.stg_* | Same business grain | Typed fields extracted from JSON; dates normalized |
| de01_intermediate.int_order_lines | order_item_key | Detail line joined to its order header |
| de01_marts.fact_sales | order_item_key | Incrementally maintained analytical line |
| de01_marts.customer_summary | customer_id | All customers, including no-sales customers |
| de01_marts.product_summary | product_id | All products, including no-sales products |
| de01_marts.monthly_sales | sales_month | Monthly measures |

## fact_sales: 12 columns

| Column | Meaning |
|---|---|
| order_item_key | Derived identity for order_id + product_id |
| order_id | Source order identifier; many product lines can share it |
| product_id | Product identifier within the order |
| customer_id | Customer from order header; source may allow NULL |
| order_date | Header date, converted from Debezium epoch-day representation |
| quantity | Units purchased on the line |
| unit_price | Historical order-line unit price, normalized numeric(18,4) |
| discount | Fraction from 0 to 1, normalized numeric(9,6) |
| gross_sales_amount | quantity × unit_price, numeric(24,6) |
| net_sales_amount | quantity × unit_price × (1 − discount), numeric(24,6) |
| cdc_applied_at | Later of the header/detail mirror application timestamps |
| row_signature | MD5 change-detection checksum of business fields |

cdc_applied_at is not a measured source-to-warehouse latency. A PostgreSQL nullable
column label in DataHub describes DDL; a dbt not_null test checks actual values at
test time and does not automatically create a database NOT NULL constraint.

## Summary measures

Customer summary: company_name, country, total_orders, total_order_lines,
total_units and net_sales_amount. Product summary: product_name, category_id,
total_orders, total_units and net_sales_amount. Monthly summary: total_orders,
purchasing_customers, total_order_lines, total_units and net_sales_amount.

Use COUNT(DISTINCT order_id) for order counts, since fact_sales is at line grain.
LEFT JOIN keeps customers/products with zero sales; COALESCE supplies zero sums.
Distinct customer counts exclude NULL customer IDs. No profit, taxes, freight or
currency conversion is calculated. The 1,265,793.04 verified baseline is an amount
in the dataset's unspecified currency, not a claim of revenue in a named currency.

## Audit and evidence

| Object | Meaning |
|---|---|
| audit.ingestion_runs | Demo per-input load receipts |
| audit.northwind_runs | Northwind batch table counts/content receipts |
| audit.cdc_events | Captured event history; op codes include r/c/u/d and tombstones |
| audit.airflow_dbt_runs | Successful final-verification summary keyed by Airflow run_id |
| /opt/airflow/de01_dbt_runs/<24-character hash>/ | Airflow model copy, target artifacts, build results, GX output and verification JSON |
| /opt/airflow/de01_alerts/events.jsonl | Notification event kind and delivery outcome |

CDC offset storage is internal state; do not edit it or replay events by deleting
rows. Audit history grows; archival/retention automation is not implemented.
