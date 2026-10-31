with periodo as (
    select
        cast($mes || '-01' as date) as inicio,
        cast($mes || '-01' as date) + interval 1 month as fim
),

valores as (
    select
        (
            select count(*) from marts.dim_leads as t
            cross join periodo as p
            where t.primeiro_contato_em >= p.inicio and t.primeiro_contato_em < p.fim
        ) as leads,
        (
            select count(*) from marts.fct_jornada_lojista as t
            cross join periodo as p
            where t.contratado_em >= p.inicio and t.contratado_em < p.fim
        ) as lojistas_contratados,
        (
            select count(*) from marts.fct_jornada_lojista as t
            cross join periodo as p
            where t.foi_ativado and t.primeira_venda_em >= p.inicio and t.primeira_venda_em < p.fim
        ) as lojistas_ativados,
        (
            select count(*) from marts.dim_clientes as t
            cross join periodo as p
            where t.primeira_compra_em >= p.inicio and t.primeira_compra_em < p.fim
        ) as clientes_novos,
        (
            select count(*) from marts.fct_pedidos as t
            cross join periodo as p
            where t.eh_valido and t.comprado_em >= p.inicio and t.comprado_em < p.fim
        ) as pedidos_validos,
        (
            select coalesce(sum(t.receita_bruta), 0) from marts.fct_pedidos as t
            cross join periodo as p
            where t.comprado_em >= p.inicio and t.comprado_em < p.fim
        ) as receita_bruta,
        (
            select coalesce(sum(t.receita_paga), 0) from marts.fct_pedidos as t
            cross join periodo as p
            where t.receita_paga_em >= p.inicio and t.receita_paga_em < p.fim
        ) as receita_paga
)

select
    leads,
    lojistas_contratados,
    lojistas_ativados,
    clientes_novos,
    pedidos_validos,
    receita_bruta,
    receita_paga,
    coalesce(receita_bruta / nullif(pedidos_validos, 0), 0) as ticket_medio
from valores
