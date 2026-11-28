# Olist customer and product feature platform
Status: customer dbt build verified with 905254 rows, 95420 customers and 25 cutoffs
in the supplied screenshot. Product extension and Feast end-to-end verification
must be executed; no successful run is claimed before the report says passed.

## Data and definitions
- Customer grain: customer_unique_id and feature_timestamp. Seven features:
  lifetime/30d/90d placed order counts; 90d placed item value (BRL, no freight);
  90d average placed order value; days since last order; customer age in days.
- Product grain: product_id and feature_timestamp. Seven features:
  30d/90d distinct placed order counts; 30d/90d units; 90d placed item value;
  90d average unit price; days since last order.
- Units mean order-item rows, not distinct products or orders.
- Windows: inclusive lower bound, exclusive monthly cutoff. Final delivery status,
  future reviews and delivery outcomes are not used.
- Source order/item values assumed available at purchase. No audit/CDC log exists.
  Source timestamps are naive; America/Sao_Paulo is an explicit assumption.
  These are reconstructed event-time snapshots, not audited availability-time data.
- Customers/products with no prior item-bearing placed orders are absent.
- Current source corrections can change rebuilt history.

## Historical storage and expiration
Both feature tables are UNPARTITIONED, clustered by their entity IDs.
The BigQuery sandbox imposes expiration. Historical date partitions can expire
relative to their old boundaries; clustering does not cause that behavior.
An unpartitioned table can still expire as a whole under sandbox rules.
The cutoff-coverage test detects missing first, intermediate and last snapshots.
Do not restore partition_by from the old installer.

## Feast configuration
BigQuery offline store and temporary-work dataset olist_feast_work (US).
Local registry and SQLite online store in feature_repo/data/.
Historical views customer_activity/product_activity use 35-day TTL and online=False.
Explicit archive online views use zero TTL solely to demonstrate old 2018 lookups.
They preserve original event timestamps and are NOT fresh production data.
No disable_event_timestamp option is used. Freshness guards are required for real
predictions. Never use archive views to claim real-time predictive readiness.

## Verification
- dbt: 3 models, 13 data tests (16 tasks in the selected feature build).
- Six local comparison unit tests.
- Schema and historical coverage checks before Feast registration.
- Five customer and five product examples compared to BigQuery.
- Requests before first snapshot must return missing feature values.
- Requests just before final cutoff must return the preceding available snapshot.
- Archive online values and their original timestamps compared to source.
- Evidence in evidence/feature_platform_verification.json and CSV/JSON samples.
  Evidence contains entity IDs: keep local and do not commit publicly.

## Execution
Use advance_olist_feature_platform.py --build --demo. No pip install, Airbyte sync,
model training or automatic Dagster run is performed.
--integrate-dagster is optional and requires a freshly successful demo report.
After integration, reload the Dagster code location (or restart its launcher).
The feature step needs GOOGLE_APPLICATION_CREDENTIALS in the server environment.

## Next requirements
Verify unattended schedules, formalize semantic metric definitions, finish repo/docs,
10-minute presentation and individual reflection. Model training is an optional
extension unless required separately; Feast feature serving is the core ML requirement.
Margin cannot be asserted without product cost data. Existing Type 2 histories
describe observed order locations, not audited customer change events.
