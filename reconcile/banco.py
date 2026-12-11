from decimal import Decimal
from pathlib import Path

import duckdb

from reconcile.arquivos import PACOTE


def ler(db_path: Path) -> duckdb.DuckDBPyConnection:
    return duckdb.connect(str(db_path), read_only=True)


def sql(nome: str) -> str:
    return (PACOTE / "sql" / f"{nome}.sql").read_text(encoding="utf-8")


def _tipo_python(valor):
    return float(valor) if isinstance(valor, Decimal) else valor


def linha(con: duckdb.DuckDBPyConnection, nome: str, **params) -> dict:
    cursor = con.execute(sql(nome), params)
    colunas = [coluna[0] for coluna in cursor.description]
    return {
        coluna: _tipo_python(valor)
        for coluna, valor in zip(colunas, cursor.fetchone(), strict=True)
    }


def linhas(con: duckdb.DuckDBPyConnection, nome: str, **params) -> list[tuple]:
    return [
        tuple(map(_tipo_python, registro)) for registro in con.execute(sql(nome), params).fetchall()
    ]
