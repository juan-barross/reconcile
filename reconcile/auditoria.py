from datetime import date
from pathlib import Path

import duckdb

from reconcile import arquivos, banco, formato

CHECAGENS = arquivos.dados("auditoria")
ULTIMA_CARGA = (
    "select tabela, linhas from raw._cargas qualify row_number() over "
    "(partition by tabela order by carregado_em desc) = 1 order by tabela"
)


def rodar(con: duckdb.DuckDBPyConnection) -> list[tuple[dict, int]]:
    return [(checagem, con.execute(checagem["sql"]).fetchone()[0]) for checagem in CHECAGENS]


def auditar(db_path: Path, saida: Path) -> Path:
    with banco.ler(db_path) as con:
        cargas = con.execute(ULTIMA_CARGA).fetchall()
        resultados = rodar(con)
    checagens = [
        [checagem["categoria"], checagem["nome"], formato.numero(valor), checagem["leitura"]]
        for checagem, valor in resultados
    ]
    return arquivos.escrever(
        saida,
        "auditoria",
        data=date.today().isoformat(),
        tabelas=formato.tabela(
            ["tabela", "linhas"],
            [[f"`{tabela}`", formato.numero(quantidade)] for tabela, quantidade in cargas],
        ),
        checagens=formato.tabela(
            ["categoria", "checagem", "resultado", "leitura"], checagens, "llrl"
        ),
    )
