from dataclasses import dataclass
from pathlib import Path

from reconcile import base, pontes
from reconcile.base import numero, reais


@dataclass(frozen=True)
class Checagem:
    nome: str
    valores: str
    fecha: bool


def checagens(db_path: Path, mes: str) -> list[Checagem]:
    with base.ler(db_path) as con:
        lojistas = pontes.ponte_lojistas_mes(con, mes)
        receita = pontes.ponte_receita(con, mes)
        oficial = pontes.camada_unica(con, mes)
    return [
        Checagem(
            "lojistas conquistados",
            f"marketing {numero(lojistas['marketing'])}, vendas {numero(lojistas['vendas'])}, "
            f"operação {numero(lojistas['operacao'])}",
            pontes.fecha_lojistas(lojistas),
        ),
        Checagem(
            "receita",
            f"vendas {reais(receita['vendas'])}, financeiro {reais(receita['financeiro'])}",
            pontes.fecha_receita(receita),
        ),
        Checagem(
            "lojistas contratados na camada única",
            numero(oficial["lojistas_contratados"]),
            oficial["lojistas_contratados"] == lojistas["vendas"],
        ),
    ]


def escrever(resultado: list[Checagem], saida: Path, mes: str) -> Path:
    corpo = [[c.nome, c.valores, "sim" if c.fecha else "**não**"] for c in resultado]
    return base.escrever(
        saida,
        "veredito",
        mes=base.mes_extenso(mes),
        tabela=base.tabela(["checagem", "números", "a ponte fecha?"], corpo, "lll"),
    )
