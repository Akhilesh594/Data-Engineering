-- Grain stays one product line per order. No customer/product joins to multiply it.
select
    d.order_item_key, d.order_id, d.product_id,
    o.customer_id, o.order_date,
    d.quantity, d.unit_price, d.discount,
    (d.unit_price * d.quantity)::numeric(24,6) as gross_sales_amount,
    (d.unit_price * d.quantity * (1 - d.discount))::numeric(24,6) as net_sales_amount,
    greatest(o.cdc_applied_at, d.cdc_applied_at) as cdc_applied_at,
    md5(jsonb_build_array(d.order_id, d.product_id, o.customer_id, o.order_date,
                         d.quantity, d.unit_price, d.discount)::text) as row_signature
from {{ ref('stg_order_details') }} d
join {{ ref('stg_orders') }} o on d.order_id = o.order_id
