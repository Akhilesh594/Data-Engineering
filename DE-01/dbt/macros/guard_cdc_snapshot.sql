{% macro guard_cdc_snapshot() %}
do $guard$
begin
  if not exists (select 1 from {{ source('northwind_cdc', 'customers') }})
     or not exists (select 1 from {{ source('northwind_cdc', 'products') }})
     or not exists (select 1 from {{ source('northwind_cdc', 'orders') }})
     or not exists (select 1 from {{ source('northwind_cdc', 'order_details') }}) then
    raise exception 'A required CDC source is empty. Stopped before transforming existing marts.';
  end if;
end
$guard$
{% endmacro %}
