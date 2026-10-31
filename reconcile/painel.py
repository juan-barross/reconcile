from pathlib import Path

from reconcile import base, graficos, pontes

MESES_DO_PAINEL = [f"2018-{m:02d}" for m in range(1, 9)]
COLUNAS = {
    "lojistas_contratados": ("contratados", base.numero),
    "lojistas_ativados": ("ativados", base.numero),
    "leads": ("leads", base.numero),
    "clientes_novos": ("clientes novos", base.numero),
    "pedidos_validos": ("pedidos válidos", base.numero),
    "receita_bruta": ("receita bruta", base.milhoes),
    "receita_paga": ("receita paga", base.milhoes),
    "ticket_medio": ("ticket médio", base.reais),
}
LOJISTAS = {"marketing": "marketing", "vendas": "vendas", "operação": "operacao"}


def casas(metrica: str) -> int:
    return 0 if COLUNAS[metrica][1] is base.numero else 2


def _serie(r: pontes.Respostas, meses: list[str], area: str, pergunta: str) -> dict[str, float]:
    return {m: r[(area, pergunta, m)] for m in meses if (area, pergunta, m) in r}


def _graficos(pasta: Path, r: pontes.Respostas, oficial: dict[str, dict], meses: list[str]) -> None:
    lojistas = {
        nome: _serie(r, meses, area, "lojistas conquistados") for nome, area in LOJISTAS.items()
    }
    receita = {
        "vendas": _serie(r, meses, "vendas", "receita"),
        "financeiro": _serie(r, meses, "financeiro", "receita"),
        "oficial": {m: oficial[m]["receita_bruta"] for m in meses},
    }
    graficos.linhas_por_mes(
        lojistas,
        "Lojistas conquistados por mês, segundo cada área",
        "o número de vendas é o oficial: lojistas contratados, pela data do contrato",
        base.numero,
        pasta / "img" / "painel_lojistas.png",
    )
    graficos.linhas_por_mes(
        receita,
        "Receita por mês, segundo cada área e pela camada única",
        "oficial: itens + frete de pedidos válidos, pela data da compra",
        lambda v: base.milhoes(v, 2),
        pasta / "img" / "painel_receita.png",
    )


def _tabela(oficial: dict[str, dict], meses: list[str]) -> str:
    corpo = [
        [base.mes_extenso(m), *(fmt(oficial[m][k]) for k, (_, fmt) in COLUNAS.items())]
        for m in meses
    ]
    cabecalho = ["mês", *(nome for nome, _ in COLUNAS.values())]
    return base.tabela(cabecalho, corpo)


def gerar(db_path: Path, pasta: Path) -> Path:
    with base.ler(db_path) as con:
        r = pontes.respostas(con)
        meses = [m for m in MESES_DO_PAINEL if pontes.tem_dados(con, m)]
        oficial = {m: pontes.camada_unica(con, m) for m in meses}
    _graficos(pasta, r, oficial, meses)
    return base.escrever(pasta / "painel.md", "painel", tabela=_tabela(oficial, meses))
