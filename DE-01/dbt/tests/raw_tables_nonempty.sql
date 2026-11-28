select 'customers' as empty_source where not exists (select 1 from {{ source('northwind_cdc', 'customers') }})
union all
select 'products' where not exists (select 1 from {{ source('northwind_cdc', 'products') }})
union all
select 'orders' where not exists (select 1 from {{ source('northwind_cdc', 'orders') }})
union all
select 'order_details' where not exists (select 1 from {{ source('northwind_cdc', 'order_details') }})
