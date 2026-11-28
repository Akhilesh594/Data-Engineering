-- Debezium encodes PostgreSQL DATE as a number of days since 1970-01-01.
select
    (row_data->>'order_id')::integer as order_id,
    row_data->>'customer_id' as customer_id,
    date '1970-01-01' + (row_data->>'order_date')::integer as order_date,
    date '1970-01-01' + (row_data->>'shipped_date')::integer as shipped_date,
    nullif(trim(row_data->>'ship_country'), '') as ship_country,
    applied_at as cdc_applied_at
from {{ source('northwind_cdc', 'orders') }}
