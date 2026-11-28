{{ config(
    materialized='incremental',
    unique_key='order_item_key',
    incremental_strategy='delete+insert',
    on_schema_change='fail',
    pre_hook='{{ remove_deleted_order_lines() }}'
) }}

select current_line.*
from {{ ref('int_order_lines') }} current_line
{% if is_incremental() %}
where not exists (
    select 1 from {{ this }} previous
    where previous.order_item_key = current_line.order_item_key
      and previous.row_signature = current_line.row_signature
)
{% endif %}
