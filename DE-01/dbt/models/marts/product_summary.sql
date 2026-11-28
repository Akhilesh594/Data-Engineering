select
    p.product_id, p.product_name, p.category_id,
    count(distinct f.order_id) as total_orders,
    coalesce(sum(f.quantity), 0) as total_units,
    coalesce(sum(f.net_sales_amount), 0)::numeric(24,6) as net_sales_amount
from {{ ref('stg_products') }} p
left join {{ ref('fact_sales') }} f on p.product_id = f.product_id
group by p.product_id, p.product_name, p.category_id
