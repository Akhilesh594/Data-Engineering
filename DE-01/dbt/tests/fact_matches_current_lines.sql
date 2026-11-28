-- Both EXCEPT ALL directions detect omitted, extra, duplicate or changed lines.
with fact as (
  select order_item_key, order_id, product_id, customer_id, order_date,
         quantity, unit_price, discount, gross_sales_amount, net_sales_amount, row_signature
  from {{ ref('fact_sales') }}
), expected as (
  select order_item_key, order_id, product_id, customer_id, order_date,
         quantity, unit_price, discount, gross_sales_amount, net_sales_amount, row_signature
  from {{ ref('int_order_lines') }}
)
(select * from fact except all select * from expected)
union all
(select * from expected except all select * from fact)
