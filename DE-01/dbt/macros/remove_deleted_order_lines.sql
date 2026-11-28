{% macro remove_deleted_order_lines() %}
  {% if is_incremental() %}
    delete from {{ this }} as target
    where not exists (
      select 1 from {{ ref('int_order_lines') }} as current_line
      where current_line.order_item_key = target.order_item_key
    )
  {% else %}
    select 1
  {% endif %}
{% endmacro %}
