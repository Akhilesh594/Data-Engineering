select
    (row_data->>'order_id')::integer as order_id,
    (row_data->>'product_id')::integer as product_id,
    (row_data->>'order_id') || '-' || (row_data->>'product_id') as order_item_key,
    (row_data->>'unit_price')::numeric(18,4) as unit_price,
    (row_data->>'quantity')::integer as quantity,
    (row_data->>'discount')::numeric(9,6) as discount,
    applied_at as cdc_applied_at
from {{ source('northwind_cdc', 'order_details') }}
