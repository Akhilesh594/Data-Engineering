# Reusable metric definitions, version 1

These definitions describe the implemented SQL in `metrics_business_summary`, `metrics_daily_sales`, and `metrics_customer_summary`. `metrics/catalog.json` is the machine-readable contract. It is a custom documentation catalog, not dbt MetricFlow YAML and not proof of a deployed formal semantic engine.

## Common contract

- Currency: Brazilian real (BRL); no conversion or inflation adjustment.
- Business population: item-bearing orders with normalized `order_status = 'delivered'`.
- Date: purchase date, not delivery, approval, or ingestion date.
- Base: `fact_sales_history`, one row per order item. Verify no row multiplication after historical matching.
- Sales amount: `item_price`; excludes freight, tax reconstruction, product costs, and explicit refund/net-revenue accounting.
- Coverage: all loaded historical data. Dashboard v1 has no date filters.
- Zero-denominator ratios use `SAFE_DIVIDE`: undefined values are NULL. Metabase must not relabel these as zero.
- Revenue is an analytical gross delivered-item-sales proxy, not a financial recognition statement.

## Metric catalog

| ID / display label | Exact calculation | Source/output | Unit / aggregation |
|---|---|---|---|
| `delivered_item_sales_brl` / Delivered item sales | `SUM(item_price)` after delivered filter | business/daily `revenue_brl` | BRL; additive across disjoint items/days |
| `delivered_orders` / Delivered orders | `COUNT(DISTINCT order_id)` after delivered filter | business/daily `order_count` | Orders; do not sum across overlapping seller/category groups |
| `delivered_buyers` / Delivered buyers | Distinct `customer_unique_id` after delivered filter | business `customer_count`; daily `customer_count` | Buyers; daily distinct buyers are NOT additive over time |
| `average_order_value_brl` / Average order value | Delivered item sales / delivered orders | business/daily field of same name | BRL/order; ratio, not additive |
| `repeat_buyers` / Repeat buyers | Count buyers with >=2 distinct delivered orders in the full loaded period | business `repeat_customer_count` | Buyers; recompute for any changed population |
| `repeat_buyer_rate` / Repeat buyer rate | Repeat buyers / delivered buyers | business `repeat_customer_rate` | Fraction 0–1; dashboard multiplies by 100 |
| `freight_brl` / Customer freight charged | Sum `freight_value` after delivered filter | daily `freight_brl` | BRL; charged freight is not shipping cost/profit |
| `margin_brl` / Margin unavailable | NULL; explanatory `margin_note` | business summary | Unsupported without cost data |

## Revenue and average order value

For three delivered orders whose item totals are BRL 100, 200, and 300, delivered item sales are BRL 600 and AOV is BRL 200. An order with two items remains one order in the denominator. Payment installments are not additional orders.

Monthly AOV must be `SUM(monthly sales components) / SUM(monthly order components)` after establishing disjoint order dates. Do not average daily AOV values without weighting them by orders. Likewise, a category's distinct order count cannot be summed across categories when an order contains several categories.

## Repeat buyers

Stable identity is `customer_unique_id`, not `customer_id`. A buyer with two delivered items in ONE order is not a repeat buyer. The denominator includes buyers with at least one delivered item-bearing order. Non-delivered orders do not qualify.

The current full-period repeat rate is not 30-day retention, churn, or a rolling-cohort metric. If date filters are added, explicitly choose whether repeat means activity inside the selected period or lifetime status for buyers active in it, then recompute numerator and denominator consistently.

## Margin: documented requirement gap

The portal requests margin, but the source has no product acquisition cost/COGS. The existing SQL returns `CAST(NULL AS NUMERIC) AS margin_brl` and a note explaining this absence. Do not substitute `price - freight_value`, use payment values as costs, or call revenue profit.

A future defensible gross-item-margin measure would require an approved cost source, currency, applicable date range, and an item-level allocation rule. Its formula could be delivered item sales minus applicable item COGS. Margin percentage would then divide by delivered item sales. These are planned formulas, not computed results. Obtain evaluator acknowledgement of the source limitation or add approved cost data before marking the margin milestone complete.

## Reconciliation and acceptance

1. Business revenue/order totals equal a fresh aggregate of eligible `fact_sales_history` rows.
2. Summed daily revenue/order totals reconcile to business totals because each order has one purchase date.
3. Business buyer count equals the per-buyer summary population. Do not sum daily buyer counts.
4. Repeat numerator matches buyers with >=2 delivered orders, and the ratio matches the stored field.
5. There are no missing stable buyer IDs in the eligible population.
6. Margin remains NULL and the explanatory note is present until cost data is supplied.
7. Dashboard SQL uses these same definitions. All-status order distribution is explicitly a different population.

## Semantic-layer status

The implemented metric tables provide reusable SQL outputs and this catalog makes their meaning explicit. A formal semantic engine additionally needs configured semantic models/metrics, successful validation, and evidence of querying through that engine. No such engine validation is claimed here. Do not mark that interpretation of milestone 5 complete using documentation alone.

References: [dbt metric definitions](https://docs.getdbt.com/docs/build/build-metrics-intro), [MetricFlow](https://docs.getdbt.com/docs/build/about-metricflow). These explain the distinction; this pack does not install another engine or alter the working environment.
