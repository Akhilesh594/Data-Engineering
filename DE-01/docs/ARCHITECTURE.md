# Architecture and design decisions

Read the main README for the topology. This page explains why each boundary exists.

## Two ingestion examples

The API/CSV demo uses synthetic account/region fixtures and fake API users with
deliberately matching identifiers. It proves heterogeneous ingestion and repeatable
snapshots. It is separate from Northwind and does not enrich Northwind customers.
The Northwind batch DAG copies four typed tables together; the CDC path maintains
a separate current-state mirror. Both paths are retained to compare approaches.

## Continuous capture boundary

Debezium reads PostgreSQL logical WAL using the connector configuration under cdc/.
It first snapshots customers/products/orders/order_details, then streams events.
Redpanda provides the Kafka interface. The consumer validates keys and event kinds,
upserts snapshot/read/create/update records and removes deleted rows.

The consumer transaction includes current-row change, audit event and per-partition
high-water mark in PostgreSQL. Kafka is acknowledged after that commit. Replayed
offsets are ignored; assignment resumes at persisted database offset + 1. This
handles a crash between database commit and Kafka commit without applying the same
offset twice. It does not create a distributed exactly-once protocol.

Cross-table changes arrive on separate topics. A multi-table source transaction
can therefore be partially visible temporarily. A RUNNING connector is a readiness
signal; only observed warehouse changes prove delivery.

## Quality and transformation boundary

Airflow de01_transform first checks connector/task state and nonempty mirror tables.
GX reads a REPEATABLE READ snapshot into memory and executes expectations. A failed
gate raises a task exception; normal all-success dependencies block the remaining
three tasks. An invalid-fixture run mutates only the in-memory copy.

dbt stages JSON values into typed fields, joins order details to orders, maintains
the incremental fact and rebuilds summaries. The fact uses order_item_key and
row_signature to choose new/changed business records. A pre-hook removes missing
order lines. An on-run-start guard rejects empty required sources.

dbt tests and final reconciliation check the outputs. Airflow preserves the build
results before docs generation, then records an audit receipt only after mart
verification. dbt and GX use separate virtual environments inside the Airflow image.
No Docker socket is mounted into Airflow.

## Serving, metadata and alert boundaries

PostgreSQL marts are the analytical serving layer. There is no Azure/Snowflake
warehouse in DE-01. DataHub reads PostgreSQL metadata and dbt artifacts; it indexes
schemas, descriptions, model definitions and lineage. DataHub does not execute the
business transformations. Its actions container needs network access to warehouse
and local Linux paths to the copied dbt artifacts.

Failure callbacks and queued-run deadline callbacks send SMTP messages according
to ignored local configuration. They record delivery outcomes separately from
task success. SMTP acceptance plus observed inbox receipt was verified for the
test cases. Deduplication markers reduce duplicate sends but are not a durable
exactly-once notification queue.

## Deliberate limits

This design is for learning on a laptop. Standalone Airflow, a single broker,
unreplicated services and local demo credentials are not a production deployment.
GX and dbt do not share an immutable input snapshot. Models commit separately;
passing an early task does not imply every mart publishes atomically. Manual dbt
and Airflow runners must not overlap. Batch raw snapshots can be older than the
live mirror. A content hash detects changes but is not a security mechanism.

The daily cron schedules transformations. The 30-minute deadline starts at queuing,
so it does not detect that Airflow was down when a daily run should have started.
Production extensions would include missing-run/freshness monitoring, coordinated
publication, CDC lag/retention observability, protected service identities and a
tested backup/restore procedure.
