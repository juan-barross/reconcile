with periodo as (
    select
        cast($mes || '-01' as date) as inicio,
        cast($mes || '-01' as date) + interval 1 month as fim
)

select
    exists (
        select 1 from staging.stg_olist__orders as o
        cross join periodo as p
        where o.purchased_at >= p.inicio and o.purchased_at < p.fim
    )
    or exists (
        select 1 from staging.stg_olist__closed_deals as d
        cross join periodo as p
        where d.won_at >= p.inicio and d.won_at < p.fim
    )
    or exists (
        select 1 from staging.stg_olist__marketing_qualified_leads as m
        cross join periodo as p
        where m.first_contact_date >= p.inicio and m.first_contact_date < p.fim
    ) as tem
