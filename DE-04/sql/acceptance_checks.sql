-- DE-04: read-only aggregate acceptance checks. Run one numbered section at a time.
-- Existing project: retail-data-platform-514710. Replace it consistently for another project.
-- No CREATE, DROP, UPDATE, DELETE, INSERT, or table replacement is performed.

-- 1. Raw source counts. These baseline expectations apply to the unchanged Kaggle release.
WITH counts AS (
 SELECT 'category_translation' AS source_table, COUNT(*) AS actual_rows, 71 AS baseline_rows FROM `retail-data-platform-514710.olist_raw.category_translation`
 UNION ALL SELECT 'customers', COUNT(*), 99441 FROM `retail-data-platform-514710.olist_raw.customers`
 UNION ALL SELECT 'geolocation', COUNT(*), 1000163 FROM `retail-data-platform-514710.olist_raw.geolocation`
 UNION ALL SELECT 'order_items', COUNT(*), 112650 FROM `retail-data-platform-514710.olist_raw.order_items`
 UNION ALL SELECT 'order_payments', COUNT(*), 103886 FROM `retail-data-platform-514710.olist_raw.order_payments`
 UNION ALL SELECT 'order_reviews', COUNT(*), 99224 FROM `retail-data-platform-514710.olist_raw.order_reviews`
 UNION ALL SELECT 'orders', COUNT(*), 99441 FROM `retail-data-platform-514710.olist_raw.orders`
 UNION ALL SELECT 'products', COUNT(*), 32951 FROM `retail-data-platform-514710.olist_raw.products`
 UNION ALL SELECT 'sellers', COUNT(*), 3095 FROM `retail-data-platform-514710.olist_raw.sellers`
)
SELECT *, IF(actual_rows=baseline_rows,'MATCHES_BASELINE','INVESTIGATE_OR_DOCUMENT_SOURCE_CHANGE') AS result
FROM counts ORDER BY source_table;

-- 2. Fact grain, counts, missing dimension/history references. All violation counts should be 0.
SELECT
 (SELECT COUNT(*) FROM `retail-data-platform-514710.olist_analytics.stg_order_items`) AS staged_item_rows,
 (SELECT COUNT(*) FROM `retail-data-platform-514710.olist_analytics.fact_sales`) AS fact_rows,
 (SELECT COUNT(*) FROM `retail-data-platform-514710.olist_analytics.fact_sales_history`) AS history_fact_rows,
 (SELECT COUNT(*) FROM (
   SELECT order_id,order_item_id FROM `retail-data-platform-514710.olist_analytics.fact_sales`
   GROUP BY 1,2 HAVING COUNT(*)>1)) AS duplicate_fact_groups,
 (SELECT COUNT(*) FROM (
   SELECT sale_key FROM `retail-data-platform-514710.olist_analytics.fact_sales_history`
   GROUP BY 1 HAVING COUNT(*)>1)) AS duplicate_history_fact_groups,
 (SELECT COUNT(*) FROM `retail-data-platform-514710.olist_analytics.fact_sales_history`
   WHERE customer_version_key IS NULL OR customer_unique_id IS NULL) AS missing_history_matches,
 (SELECT COUNT(*) FROM `retail-data-platform-514710.olist_analytics.fact_sales` f
   LEFT JOIN `retail-data-platform-514710.olist_analytics.dim_product` p USING(product_key)
   LEFT JOIN `retail-data-platform-514710.olist_analytics.dim_store` s USING(store_key)
   LEFT JOIN `retail-data-platform-514710.olist_analytics.dim_date` d USING(date_key)
   WHERE p.product_key IS NULL OR s.store_key IS NULL OR d.date_key IS NULL) AS missing_dimension_matches;

-- 3. Observed SCD validity. All violation counts should be 0.
WITH ordered AS (
 SELECT *, LEAD(valid_from) OVER(PARTITION BY customer_unique_id ORDER BY valid_from) AS next_start
 FROM `retail-data-platform-514710.olist_analytics.dim_customer_history`
), current_counts AS (
 SELECT customer_unique_id, COUNTIF(is_current) AS current_versions
 FROM ordered GROUP BY 1
)
SELECT
 (SELECT COUNT(*) FROM current_counts WHERE current_versions!=1) AS invalid_current_counts,
 COUNTIF(valid_from IS NULL OR (valid_to IS NOT NULL AND valid_to<=valid_from)) AS invalid_intervals,
 COUNTIF(next_start IS NOT NULL AND (valid_to IS NULL OR valid_to!=next_start)) AS noncontiguous_or_overlapping_intervals,
 COUNTIF(is_current != (valid_to IS NULL)) AS inconsistent_current_flags
FROM ordered;

-- 4. Metric reconciliation. All *_matches should be true; missing buyer IDs should be 0.
WITH computed AS (
 SELECT SUM(item_price) AS revenue_brl,COUNT(DISTINCT order_id) AS order_count,
 COUNT(DISTINCT customer_unique_id) AS buyer_count,
 COUNTIF(customer_unique_id IS NULL) AS missing_buyer_ids
 FROM `retail-data-platform-514710.olist_analytics.fact_sales_history` WHERE order_status='delivered'
), buyers AS (
 SELECT customer_unique_id,COUNT(DISTINCT order_id) AS orders
 FROM `retail-data-platform-514710.olist_analytics.fact_sales_history`
 WHERE order_status='delivered' GROUP BY 1
), repeats AS (
 SELECT COUNTIF(orders>=2) AS repeat_buyers FROM buyers
), daily AS (
 SELECT SUM(revenue_brl) AS revenue_brl,SUM(order_count) AS orders
 FROM `retail-data-platform-514710.olist_analytics.metrics_daily_sales`
)
SELECT
 (SELECT COUNT(*) FROM `retail-data-platform-514710.olist_analytics.metrics_business_summary`) AS business_summary_rows,
 c.revenue_brl AS recomputed_sales_brl,b.revenue_brl AS stored_sales_brl,
 c.order_count AS recomputed_orders,b.order_count AS stored_orders,
 c.missing_buyer_ids,
 COALESCE(c.revenue_brl=b.revenue_brl,FALSE) AS sales_matches,
 COALESCE(c.order_count=b.order_count,FALSE) AS orders_matches,
 COALESCE(c.buyer_count=b.customer_count,FALSE) AS buyers_matches,
 COALESCE(r.repeat_buyers=b.repeat_customer_count,FALSE) AS repeat_buyers_matches,
 NOT (SAFE_DIVIDE(c.revenue_brl,c.order_count) IS DISTINCT FROM b.average_order_value_brl) AS aov_matches,
 NOT (SAFE_DIVIDE(r.repeat_buyers,c.buyer_count) IS DISTINCT FROM b.repeat_customer_rate) AS repeat_rate_matches,
 COALESCE(d.revenue_brl=b.revenue_brl AND d.orders=b.order_count,FALSE) AS daily_totals_match,
 b.margin_brl,b.margin_note
FROM computed c CROSS JOIN repeats r CROSS JOIN daily d
CROSS JOIN `retail-data-platform-514710.olist_analytics.metrics_business_summary` b;
-- Require exactly one result row. A missing business summary can otherwise produce no output.
-- NULL margin with note is an honestly unsupported measure, NOT proof that margin is implemented.

-- 5. Feature population and boundaries. Expect positive rows, 25 cutoffs for unchanged data,
-- local earliest=2016-10-01 and latest=2018-10-01. Do not equate UTC hours across DST changes.
SELECT 'customer' AS entity_type,COUNT(*) AS feature_rows,
 COUNT(DISTINCT customer_unique_id) AS entities,COUNT(DISTINCT feature_timestamp) AS cutoffs,
 MIN(cutoff_local) AS earliest_local,MAX(cutoff_local) AS latest_local,
 MIN(feature_timestamp) AS earliest_utc,MAX(feature_timestamp) AS latest_utc,
 COUNTIF(last_purchase_at>=cutoff_local OR first_purchase_at>last_purchase_at) AS time_violations,
 COUNTIF(customer_unique_id IS NULL OR feature_timestamp IS NULL OR cutoff_local IS NULL) AS missing_grain_keys
FROM `retail-data-platform-514710.olist_analytics.customer_features_monthly`
UNION ALL
SELECT 'product',COUNT(*),COUNT(DISTINCT product_id),COUNT(DISTINCT feature_timestamp),
 MIN(cutoff_local),MAX(cutoff_local),MIN(feature_timestamp),MAX(feature_timestamp),
 COUNTIF(last_order_at>=cutoff_local),
 COUNTIF(product_id IS NULL OR feature_timestamp IS NULL OR cutoff_local IS NULL)
FROM `retail-data-platform-514710.olist_analytics.product_features_monthly`;

-- 6. Feature duplicate grains. Both counts should be 0.
SELECT 'customer' AS entity_type,COUNT(*) AS duplicate_groups FROM (
 SELECT customer_unique_id,feature_timestamp FROM `retail-data-platform-514710.olist_analytics.customer_features_monthly`
 GROUP BY 1,2 HAVING COUNT(*)>1)
UNION ALL SELECT 'product',COUNT(*) FROM (
 SELECT product_id,feature_timestamp FROM `retail-data-platform-514710.olist_analytics.product_features_monthly`
 GROUP BY 1,2 HAVING COUNT(*)>1);

-- 7. Coverage: detect missing AND extra cutoffs for either entity, not just a cutoff count.
WITH bounds AS (
 SELECT DATE_ADD(DATE_TRUNC(DATE(MIN(purchase_at)),MONTH),INTERVAL 1 MONTH) AS first_cutoff,
 DATE_ADD(DATE_TRUNC(DATE(MAX(purchase_at)),MONTH),INTERVAL 1 MONTH) AS last_cutoff
 FROM `retail-data-platform-514710.olist_analytics.int_ml_order_events`
), expected AS (
 SELECT cutoff FROM bounds,UNNEST(GENERATE_DATE_ARRAY(first_cutoff,last_cutoff,INTERVAL 1 MONTH)) AS cutoff
), actual AS (
 SELECT 'customer' AS entity_type,DATE(cutoff_local) AS cutoff
 FROM `retail-data-platform-514710.olist_analytics.customer_features_monthly` GROUP BY 1,2
 UNION ALL SELECT 'product',DATE(cutoff_local)
 FROM `retail-data-platform-514710.olist_analytics.product_features_monthly` GROUP BY 1,2
), entity_types AS (SELECT 'customer' AS entity_type UNION ALL SELECT 'product')
SELECT t.entity_type,(SELECT COUNT(*) FROM expected) AS expected_cutoffs,
 (SELECT COUNT(*) FROM actual a WHERE a.entity_type=t.entity_type) AS actual_cutoffs,
 (SELECT COUNT(*) FROM expected e WHERE NOT EXISTS(
   SELECT 1 FROM actual a WHERE a.entity_type=t.entity_type AND a.cutoff=e.cutoff)) AS missing_cutoffs,
 (SELECT COUNT(*) FROM actual a WHERE a.entity_type=t.entity_type AND NOT EXISTS(
   SELECT 1 FROM expected e WHERE e.cutoff=a.cutoff)) AS extra_cutoffs
FROM entity_types t;

-- 8. Historical table configuration. First query should show partitioning_columns=0 for both.
SELECT table_name,COUNTIF(is_partitioning_column='YES') AS partitioning_columns
FROM `retail-data-platform-514710.olist_analytics.INFORMATION_SCHEMA.COLUMNS`
WHERE table_name IN ('customer_features_monthly','product_features_monthly') GROUP BY 1;

SELECT table_name,option_name,option_value
FROM `retail-data-platform-514710.olist_analytics.INFORMATION_SCHEMA.TABLE_OPTIONS`
WHERE table_name IN ('customer_features_monthly','product_features_monthly')
AND option_name IN ('partition_expiration_days','expiration_timestamp') ORDER BY 1,2;
-- No returned option is not a guarantee of no dataset/sandbox expiry. Missing tables are a failure to investigate.
