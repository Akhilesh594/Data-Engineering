# Dictionary of the 22 production models

Based on the current local SELECT expressions, not inferred from screenshots. Two untouched dbt tutorial/example models may exist in the original project; they are not production scope and should not be selected for this acceptance run. Key uniqueness and relationships are tested logical contracts, not enforced BigQuery constraints.

Type notation: STRING identifiers/text, INT64 counts/keys, NUMERIC precise monetary values, FLOAT64 approximate feature values, DATETIME naive source/local time, TIMESTAMP absolute instant, DATE calendar date, BOOL flag. Casting failures can become NULL through SAFE_CAST and are checked by conversion tests.

## Staging: nine views

| Model / grain | Output columns and meanings | Important behavior |
|---|---|---|
| `stg_orders`: one `order_id` | STRING `order_id`, `customer_id`, `order_status`; DATETIME `order_purchase_at`, `order_approved_at`, `handed_to_carrier_at`, `delivered_to_customer_at`, `estimated_delivery_at` | Status trimmed/lowercased; purchase date drives analytics |
| `stg_customers`: one `customer_id` | STRING `customer_id`, `customer_unique_id`, `customer_zip_code_prefix`, `customer_city`, `customer_state` | Stable buyer is unique_id; city lowercase/state uppercase; keep postal prefix as text |
| `stg_products`: one `product_id` | STRING `product_id`, `product_category_name`; INT64 `product_name_length`, `product_description_length`, `product_photos_qty`; NUMERIC `product_weight_g`, `product_length_cm`, `product_height_cm`, `product_width_cm` | Corrects source column spelling in aliases; dimensions retain measurement units from source names |
| `stg_sellers`: one `seller_id` | STRING `seller_id`, `seller_zip_code_prefix`, `seller_city`, `seller_state` | Seller becomes store equivalent |
| `stg_order_items`: one `(order_id, order_item_id)` | STRING `order_id`, `product_id`, `seller_id`; INT64 `order_item_id`; DATETIME `shipping_limit_at`; NUMERIC `price`, `freight_value` | One item row, not one order |
| `stg_order_payments`: source payment row; tested `(order_id,payment_sequential)` | STRING `order_id`, `payment_type`; INT64 `payment_sequential`, `payment_installments`; NUMERIC `payment_value` | Multiple payments/installments do not create extra orders |
| `stg_order_reviews`: source review row; no global review_id uniqueness promised | STRING `review_id`, `order_id`, `review_comment_title`, `review_comment_message`; INT64 `review_score`; DATETIME `review_created_at`, `review_answered_at` | Several review records can relate to an order; not joined into sales fact |
| `stg_geolocation`: source geolocation row | STRING `geolocation_zip_code_prefix`, `city`, `state`; FLOAT64 `latitude`, `longitude` | Postal prefixes repeat; no one-row-per-prefix assumption |
| `stg_category_translation`: one `product_category_name` | STRING `product_category_name`, `product_category_name_english` | Translation lookup used by product dimension |

All read the identically named table without the `stg_` prefix in `olist_raw`, except category mapping still uses `category_translation` as source name. They preserve source row counts rather than silently deduplicating records.

## Warehouse: five tables

### `fact_sales`

Grain `(order_id, order_item_id)`; STRING `sale_key` is SHA256 of this pair. STRING `customer_key`, `product_key`, `store_key` relate to dimensions; INT64 `date_key` is purchase date formatted YYYYMMDD. Other fields: STRING `order_id`, `order_status`; INT64 `order_item_id`; DATETIME `order_purchase_at`, `delivered_to_customer_at`; NUMERIC `item_price`, `freight_value`, `item_value_including_freight`.

Source: order items LEFT JOIN orders. Retains all statuses. `item_value_including_freight = price + freight_value`; NULL components propagate. Business metrics must explicitly choose eligible statuses. Never sum after an uncontrolled one-to-many join to payments/reviews.

### `dim_customer`

One row per source `customer_id`. STRING columns: `customer_key` (same value as customer_id), `customer_id`, `customer_unique_id`, `zip_code_prefix`, `city`, `state`. This is an order-associated profile dimension, not the Type 2 history table. Repeat analysis uses `customer_unique_id` across those profiles.

### `dim_product`

One row per product. STRING `product_key`, `product_id`, `category_name_original`, `category_name`; NUMERIC `product_weight_g`, `product_length_cm`, `product_height_cm`, `product_width_cm`; INT64 `product_photos_qty`. Translated category falls back to original name, then `unknown`. Product name/description lengths remain available in staging but are not selected here.

### `dim_store`

One row per seller. STRING `store_key` (seller_id), `seller_id`, `zip_code_prefix`, `city`, `state`. A marketplace seller is the explicit interpretation of a store; there is no separately sourced physical store entity.

### `dim_date`

One row per calendar date from earliest through latest source purchase date, including days without orders. INT64 `date_key`, `year`, `quarter`, `month`, `iso_week`, `day_of_month`; DATE `calendar_date`; STRING `month_name`, `day_name`; BOOL `is_weekend`. ISO week uses ISO numbering; year is calendar year, not ISO year.

## History: two tables

### `dim_customer_history`

One row per observed change in a stable buyer's location profile. STRING `customer_version_key`, `customer_unique_id`, `observed_customer_id`, `zip_code_prefix`, `city`, `state`; DATETIME `valid_from`, nullable `valid_to`; BOOL `is_current`; INT64 `version_number`.

Order/customer observations are ordered by purchase time. At identical timestamps, customer_id descending breaks ties. Consecutive identical location hashes are collapsed. Intervals are `[valid_from, valid_to)`; the final version has NULL end/current=true. This does not establish actual move dates. Historical observations with conflicting same-time profiles are subject to the documented deterministic choice and conflict test.

### `fact_sales_history`

Same grain and all columns as `fact_sales`, plus STRING `customer_unique_id` and `customer_version_key`. LEFT JOIN customer identity, then the version whose interval includes purchase time. Tests check matching and preserve original fact totals/grain. A left join alone does not guarantee a successful match; inspect those tests.

## Metrics: three tables

### `metrics_daily_sales`

One row per eligible purchase DATE `sales_date`. NUMERIC `revenue_brl`, `freight_brl`, `average_order_value_brl`; INT64 `order_count`, `customer_count`, `item_count`. Delivered items only. Revenue/freight/item counts are additive across dates; buyer counts and AOV are not. Stored ratios use SAFE_DIVIDE.

### `metrics_customer_summary`

One row per delivered buyer STRING `customer_unique_id`. INT64 `order_count`; NUMERIC `total_spend_brl`; DATETIME `first_purchase_at`, `last_purchase_at`. Full loaded-period summary. It includes future purchases relative to earlier cutoffs, so it must NOT serve as a historical ML feature source.

### `metrics_business_summary`

One aggregate row. NUMERIC `revenue_brl`, `average_order_value_brl`, nullable `margin_brl`; INT64 `order_count`, `item_count`, `customer_count`, `repeat_customer_count`; FLOAT64 `repeat_customer_rate` from integer SAFE_DIVIDE; STRING `margin_note`. Empty-input SUM and undefined ratios can be NULL. Margin remains unsupported because product cost data is absent. See the metric catalog for populations and formulas.

## Feature models: one view and two tables

### `int_ml_order_events` (view)

One row per item-bearing order joined to a customer. STRING `order_id`, `customer_unique_id`; DATETIME `purchase_at`; NUMERIC `placed_item_value_brl`; INT64 `item_count`, `invalid_price_count`.

Aggregates item prices per order before joining orders/customers. Includes placed orders regardless of eventual delivery/cancellation status. Checks source validity and non-empty events. Missing item-bearing eligibility explains why this population differs from all 99,441 source orders.

### `customer_features_monthly` (table)

Grain `(customer_unique_id, feature_timestamp)`. STRING `customer_unique_id`; TIMESTAMP `feature_timestamp`; DATETIME `cutoff_local`, `first_purchase_at`, `last_purchase_at`; STRING `source_timezone_assumption`.

Feature columns:

| Feature | Type | Definition before cutoff |
|---|---|---|
| orders_lifetime | INT64 | All prior eligible placed orders |
| orders_30d / orders_90d | INT64 | Orders in lower-inclusive 30/90-day window |
| placed_item_value_90d_brl | FLOAT64 | Prior 90-day item totals, excluding freight |
| average_order_value_90d_brl | FLOAT64 | 90-day item value / 90-day orders; zero when no recent orders |
| days_since_last_order | INT64 | DATETIME_DIFF(cutoff,last purchase,DAY) |
| customer_age_days | INT64 | DATETIME_DIFF(cutoff,first purchase,DAY) |

Only buyers with at least one prior event have a row. Unpartitioned, clustered by customer_unique_id. Cutoffs are generated from historical source bounds. TIMESTAMP converts assumed Sao Paulo local midnight to UTC, so UTC clock hours can vary with historical daylight saving; do not assert all snapshots occur at 03:00 UTC.

### `product_features_monthly` (table)

Grain `(product_id, feature_timestamp)`. STRING `product_id`; TIMESTAMP `feature_timestamp`; DATETIME `cutoff_local`, `last_order_at`. Reuses customer feature cutoffs and joins order events to item rows.

| Feature | Type | Definition |
|---|---|---|
| orders_30d / orders_90d | INT64 | Distinct orders containing the product in the window |
| units_30d / units_90d | INT64 | Item rows for the product in the window |
| placed_item_value_90d_brl | FLOAT64 | Sum of item prices in the 90-day window |
| average_item_price_90d_brl | FLOAT64 | Value / units; zero when no recent units |
| days_since_last_order | INT64 | Days from latest prior product purchase to cutoff |

Only products with a prior event have a row. Unpartitioned, clustered by product_id. No final delivery/review outcomes are included. Zero-default feature averages differ deliberately from undefined business AOV: preserve these documented definitions rather than interchanging them.

## Cross-cutting caveats

Currency is BRL. Feature conversions to FLOAT64 permit rounding and are compared with tolerances; do not compare floating monetary features for exact equality. Time-window lower bounds are inclusive; cutoff upper bounds are exclusive. Event-time availability is assumed because per-field availability logs are absent. Both whole tables and old time partitions can be affected by sandbox expiration; retain source data and reproducible SQL.
