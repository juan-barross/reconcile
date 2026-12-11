from pathlib import Path

from reconcile import arquivos, banco, formato, graficos, pontes

MESES_DO_PAINEL = [f"2018-{m:02d}" for m in range(1, 9)]
COLUNAS = {
    "lojistas_contratados": ("contratados", formato.numero),
    "lojistas_ativados": ("ativados", formato.numero),
    "leads": ("leads", formato.numero),
    "clientes_novos": ("clientes novos", formato.numero),
    "pedidos_validos": ("pedidos válidos", formato.numero),
    "receita_bruta": ("receita bruta", formato.milhoes),
    "receita_paga": ("receita paga", formato.milhoes),
    "ticket_medio": ("ticket médio", formato.reais),
}
LOJISTAS = {"marketing": "marketing", "vendas": "vendas", "operação": "operacao"}


def casas(metrica: str) -> int:
    return 0 if COLUNAS[metrica][1] is formato.numero else 2


def _serie(
    respostas: pontes.Respostas, meses: list[str], area: str, pergunta: str
) -> dict[str, float]:
    return {
        mes: respostas[(area, pergunta, mes)] for mes in meses if (area, pergunta, mes) in respostas
    }


def _graficos(
    pasta: Path, respostas: pontes.Respostas, oficial: dict[str, dict], meses: list[str]
) -> None:
    lojistas = {
        nome: _serie(respostas, meses, area, "lojistas conquistados")
        for nome, area in LOJISTAS.items()
    }
    receita = {
        "vendas": _serie(respostas, meses, "vendas", "receita"),
        "financeiro": _serie(respostas, meses, "financeiro", "receita"),
        "oficial": {mes: oficial[mes]["receita_bruta"] for mes in meses},
    }
    graficos.linhas_por_mes(
        lojistas,
        "Lojistas conquistados por mês, segundo cada área",
        "o número de vendas é o oficial: lojistas contratados, pela data do contrato",
        formato.numero,
        pasta / "img" / "painel_lojistas.png",
    )
    graficos.linhas_por_mes(
        receita,
        "Receita por mês, segundo cada área e pela camada única",
        "oficial: itens + frete de pedidos válidos, pela data da compra",
        lambda valor: formato.milhoes(valor, 2),
        pasta / "img" / "painel_receita.png",
    )


def _tabela(oficial: dict[str, dict], meses: list[str]) -> str:
    corpo = [
        [
            formato.mes_extenso(mes),
            *(formatar(oficial[mes][metrica]) for metrica, (_, formatar) in COLUNAS.items()),
        ]
        for mes in meses
    ]
    cabecalho = ["mês", *(nome for nome, _ in COLUNAS.values())]
    return formato.tabela(cabecalho, corpo)


def gerar(db_path: Path, pasta: Path) -> Path:
    with banco.ler(db_path) as con:
        respostas = pontes.respostas(con)
        meses = [mes for mes in MESES_DO_PAINEL if pontes.tem_dados(con, mes)]
        oficial = {mes: pontes.camada_unica(con, mes) for mes in meses}
    _graficos(pasta, respostas, oficial, meses)
    return arquivos.escrever(pasta / "painel.md", "painel", tabela=_tabela(oficial, meses))
