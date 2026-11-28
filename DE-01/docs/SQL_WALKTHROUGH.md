# Understanding the SQL and measuring your progress

## Follow one order line

An order header describes one purchase. order_details contains the products in
that purchase. Joining on order_id repeats header information for each product
line. That is expected because the intended grain is one product line per order.
Joining details to a table with multiple rows for the same order_id by accident
would multiply records. First state the key/grain, then write the JOIN.

Run SQL using psql in the warehouse. This first example deliberately chooses a
small known order rather than LIMIT without an ordering rule:

```sql
SELECT order_id, product_id, quantity, unit_price, discount
FROM de01_staging.stg_order_details
WHERE order_id = 10248
ORDER BY product_id;
```

For each line, calculate quantity×unit_price×(1−discount) on paper. Compare with:

```sql
SELECT order_id, product_id, quantity, unit_price, discount,
       gross_sales_amount, net_sales_amount
FROM de01_intermediate.int_order_lines
WHERE order_id = 10248
ORDER BY product_id;
```

## Read a complex query in layers

Use this example as a single SQL query:

```sql
WITH monthly AS (
    SELECT date_trunc('month', order_date)::date AS sales_month,
           count(DISTINCT order_id) AS orders,
           sum(net_sales_amount) AS sales
    FROM de01_marts.fact_sales
    GROUP BY date_trunc('month', order_date)::date
), compared AS (
    SELECT sales_month, orders, sales,
           lag(sales) OVER (ORDER BY sales_month) AS previous_sales
    FROM monthly
)
SELECT sales_month, orders, round(sales, 2) AS sales,
       round(100.0 * (sales - previous_sales) /
             nullif(previous_sales, 0), 2) AS growth_pct
FROM compared
ORDER BY sales_month;
```

1. Start with fact_sales: each row is a line, so COUNT(*) would count lines.
2. monthly groups by calendar month and sums line amounts; distinct order_id counts orders.
3. compared uses LAG on the monthly output to attach the previous observed month's amount.
4. The final expression calculates percentage change. NULLIF protects division
   by zero; the first row has no previous month, so growth is NULL.

A CTE names a logical intermediate result; it is not a separately maintained
warehouse table. LAG means previous observed row, not necessarily the previous
calendar month if some months are absent. Fill a calendar spine before claiming
gap-free month-over-month comparisons.

## Why the customer summary uses LEFT JOIN

```sql
SELECT c.customer_id, c.company_name,
       count(DISTINCT f.order_id) AS orders,
       coalesce(sum(f.net_sales_amount), 0) AS sales
FROM de01_staging.stg_customers c
LEFT JOIN de01_marts.fact_sales f ON c.customer_id = f.customer_id
GROUP BY c.customer_id, c.company_name
ORDER BY sales DESC, c.customer_id;
```

All customers remain, including those with no sales. COUNT(f.order_id) overcounts
orders with several products; COUNT(DISTINCT...) avoids that. SUM over an unmatched
customer is NULL and COALESCE makes its reported amount0. A filter on f in WHERE
can accidentally eliminate unmatched customers; reason about its placement.

## Read the incremental model as a decision

For every current joined line: find a previously published row with the same
order_item_key AND row_signature. If that match exists, unchanged data is skipped.
If not, the line is new or changed and dbt's delete+insert strategy replaces it.
The pre-hook separately removes keys absent from current lines. INSERT/UPDATE
logic alone would leave deleted source records in the fact forever.

This is why a rerun need not double row counts and why net_sales changed from 20
to 30 for the controlled test line. Signature comparison scans the current small
dataset; 'incremental' does not by itself imply a faster query on large data.

## Quality and metadata are different

dbt/GX tests evaluate actual data. DataHub catalogs columns and relationships.
A populated graph does not prove all data is correct. A successful test on one
run does not prove future runs will pass. A named volume persists data but does
not prove that a backup or recoverable CDC history exists.

## Self-assessment

Score each task 0–3: 0 cannot explain; 1 explain with notes; 2 explain unaided;
3 explain and perform a changed example. Record the date and one piece of evidence.

| Skill | Practical assessment |
|---|---|
| Architecture | Trace one row from source to mart; identify where metadata differs from business data |
| Docker | Start only required services and explain container/image/volume/network |
| SQL joins | State input/output grain and predict row multiplication before running |
| Aggregation | Explain line count vs distinct order count and no-sales customers |
| CTE/window SQL | Build monthly comparison and explain first row/zero/gaps |
| CDC | Explain r/c/u/d, keys, offset acknowledgements and replay behavior |
| dbt incremental | Explain signature changes and why deletions need separate handling |
| GX | Demonstrate invalid block and new live recovery without changing source data |
| Alerting | Distinguish task failure, queued-run deadline and missing daily run |
| DataHub | Explain an upstream/downstream graph and its hook warning |
| Debugging | Read the first useful root cause rather than assume every failure is the warehouse |

Use the same questions again after a week. Evidence of growth is a higher score,
less help and a correct changed example—not the number of tools installed. The
author reports being able to explain all components; scores remain unfilled until
personally assessed. No interview readiness or mastery score is invented here.
