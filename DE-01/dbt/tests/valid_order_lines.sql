select * from {{ ref('stg_order_details') }}
where order_id is null or product_id is null
   or quantity is null or quantity <= 0
   or unit_price is null or unit_price < 0
   or discount is null or discount < 0 or discount > 1
