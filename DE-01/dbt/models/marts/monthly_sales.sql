select
    date_trunc('month', order_date)::date as sales_month,
    count(distinct order_id) as total_orders,
    count(distinct customer_id) as purchasing_customers,
    count(*) as total_order_lines,
    sum(quantity) as total_units,
    sum(net_sales_amount)::numeric(24,6) as net_sales_amount
from {{ ref('fact_sales') }}
group by date_trunc('month', order_date)::date
