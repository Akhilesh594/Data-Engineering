select
    (row_data->>'product_id')::integer as product_id,
    nullif(trim(row_data->>'product_name'), '') as product_name,
    (row_data->>'category_id')::integer as category_id,
    (row_data->>'unit_price')::numeric(18,4) as current_unit_price,
    (row_data->>'discontinued')::integer as discontinued,
    applied_at as cdc_applied_at
from {{ source('northwind_cdc', 'products') }}
