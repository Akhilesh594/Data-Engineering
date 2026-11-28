select
    c.customer_id, c.company_name, c.country,
    count(distinct f.order_id) as total_orders,
    count(f.order_item_key) as total_order_lines,
    coalesce(sum(f.quantity), 0) as total_units,
    coalesce(sum(f.net_sales_amount), 0)::numeric(24,6) as net_sales_amount
from {{ ref('stg_customers') }} c
left join {{ ref('fact_sales') }} f on c.customer_id = f.customer_id
group by c.customer_id, c.company_name, c.country
