-- Grain: one current customer. Blank optional strings become SQL NULL.
select
    row_data->>'customer_id' as customer_id,
    nullif(trim(row_data->>'company_name'), '') as company_name,
    nullif(trim(row_data->>'country'), '') as country,
    nullif(trim(row_data->>'city'), '') as city,
    applied_at as cdc_applied_at
from {{ source('northwind_cdc', 'customers') }}
