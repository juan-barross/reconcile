with periodo as (
    select
        cast($mes || '-01' as date) as inicio,
        cast($mes || '-01' as date) + interval 1 month as fim
),

primeira_venda as (
    select
        i.seller_id,
        min(o.purchased_at) as em
    from staging.stg_olist__order_items as i
    inner join staging.stg_olist__orders as o on i.order_id = o.order_id
    group by 1
),

contratos as (
    select
        v.em is not null as vendeu,
        m.first_contact_date >= p.inicio and m.first_contact_date < p.fim as contato_no_mes,
        d.won_at >= p.inicio and d.won_at < p.fim as fechou_no_mes,
        coalesce(v.em >= p.inicio and v.em < p.fim, false) as vendeu_no_mes
    from staging.stg_olist__closed_deals as d
    inner join staging.stg_olist__marketing_qualified_leads as m on d.mql_id = m.mql_id
    left join primeira_venda as v on d.seller_id = v.seller_id
    cross join periodo as p
)

select
    count(*) filter (where contato_no_mes) as marketing,
    count(*) filter (where contato_no_mes and not fechou_no_mes) as contato_fechou_em_outro,
    count(*) filter (where fechou_no_mes and not contato_no_mes) as fechou_contato_em_outro,
    count(*) filter (where fechou_no_mes) as vendas,
    count(*) filter (where fechou_no_mes and not vendeu) as fechou_nunca_vendeu,
    count(*) filter (where fechou_no_mes and vendeu and not vendeu_no_mes) as fechou_vendeu_depois,
    count(*) filter (where vendeu_no_mes and not fechou_no_mes) as fechou_antes_vendeu_no_mes,
    count(*) filter (where vendeu_no_mes) as operacao
from contratos
