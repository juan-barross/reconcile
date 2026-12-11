from dataclasses import dataclass
from pathlib import Path

from reconcile import arquivos, banco, formato, pontes
from reconcile.formato import numero, reais


@dataclass(frozen=True)
class Checagem:
    nome: str
    valores: str
    fecha: bool


def checagens(db_path: Path, mes: str) -> list[Checagem]:
    with banco.ler(db_path) as con:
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
    corpo = [
        [checagem.nome, checagem.valores, "sim" if checagem.fecha else "**não**"]
        for checagem in resultado
    ]
    return arquivos.escrever(
        saida,
        "veredito",
        mes=formato.mes_extenso(mes),
        tabela=formato.tabela(["checagem", "números", "a ponte fecha?"], corpo, "lll"),
    )
