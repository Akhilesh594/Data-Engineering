select 'monthly sales differ from fact' as error
where (select coalesce(sum(net_sales_amount), 0) from {{ ref('monthly_sales') }})
   <> (select coalesce(sum(net_sales_amount), 0) from {{ ref('fact_sales') }})
