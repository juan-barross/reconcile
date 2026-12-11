import duckdb

from reconcile import banco, formato
from reconcile.caminhos import RAIZ

TOLERANCIA_REAIS = 0.005
AREAS = ("marketing", "vendas", "financeiro", "operacao")
COMPONENTES_RECEITA = [
    ("pedidos sem data de aprovação", "sem_aprovacao", -1),
    ("pedidos aprovados sem pagamento registrado", "sem_pagamento", -1),
    ("pagamentos de pedidos sem item", "pago_sem_item", 1),
    ("pago acima de itens + frete (em geral juros)", "pago_a_mais", 1),
    ("pago abaixo de itens + frete", "pago_a_menos", 1),
    ("data de aprovação em outro mês", "efeito_data", 1),
]

Respostas = dict[tuple[str, str, str], float]


def respostas(con: duckdb.DuckDBPyConnection) -> Respostas:
    consultas = [
        (RAIZ / "departamentos" / f"{area}.sql").read_text(encoding="utf-8") for area in AREAS
    ]
    return {
        (area, pergunta, mes): float(valor)
        for consulta in consultas
        for area, pergunta, mes, valor in con.execute(consulta).fetchall()
    }


def total(respostas: Respostas, area: str, pergunta: str, mes: str | None = None) -> float | None:
    valores = [
        valor
        for (area_da_resposta, pergunta_da_resposta, mes_da_resposta), valor in respostas.items()
        if (area_da_resposta, pergunta_da_resposta) == (area, pergunta)
        and mes in (None, mes_da_resposta)
    ]
    return sum(valores) if valores else None


def tem_dados(con: duckdb.DuckDBPyConnection, mes: str) -> bool:
    formato.validar_mes(mes)
    return banco.linha(con, "mes_com_dados", mes=mes)["tem"]


def exigir_mes_com_dados(con: duckdb.DuckDBPyConnection, mes: str) -> None:
    if not tem_dados(con, mes):
        raise ValueError(f"mês sem dados: {mes}")


def ponte_receita(con: duckdb.DuckDBPyConnection, mes: str | None = None) -> dict:
    if mes:
        exigir_mes_com_dados(con, mes)
    ponte = banco.linha(con, "ponte_receita", mes=mes)
    return ponte | {"efeito_data": ponte["financeiro"] - ponte["financeiro_pela_compra"]}


def componentes(ponte: dict) -> list[tuple[str, float]]:
    return [(nome, sinal * ponte[chave]) for nome, chave, sinal in COMPONENTES_RECEITA]


def fecha_receita(ponte: dict) -> bool:
    explicado = ponte["vendas"] + sum(valor for _, valor in componentes(ponte))
    return abs(explicado - ponte["financeiro"]) < TOLERANCIA_REAIS


def ponte_lojistas(con: duckdb.DuckDBPyConnection) -> dict:
    return banco.linha(con, "ponte_lojistas")


def ponte_lojistas_mes(con: duckdb.DuckDBPyConnection, mes: str) -> dict:
    exigir_mes_com_dados(con, mes)
    return banco.linha(con, "ponte_lojistas_mes", mes=mes)


def fecha_lojistas(ponte: dict) -> bool:
    vendas = (
        ponte["marketing"] - ponte["contato_fechou_em_outro"] + ponte["fechou_contato_em_outro"]
    )
    operacao = (
        ponte["vendas"]
        - ponte["fechou_nunca_vendeu"]
        - ponte["fechou_vendeu_depois"]
        + ponte["fechou_antes_vendeu_no_mes"]
    )
    return (vendas, operacao) == (ponte["vendas"], ponte["operacao"])


def ponte_clientes(con: duckdb.DuckDBPyConnection) -> dict:
    return banco.linha(con, "ponte_clientes")


def camada_unica(con: duckdb.DuckDBPyConnection, mes: str) -> dict:
    exigir_mes_com_dados(con, mes)
    return banco.linha(con, "camada_unica", mes=mes)
