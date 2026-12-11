import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import duckdb

from reconcile import arquivos, formato, projeto_dbt


@dataclass(frozen=True)
class Cenario:
    nome: str
    o_que_mudou: str
    esperado: list[str] = field(default_factory=list)
    sql_raw: list[str] = field(default_factory=list)
    trocas: list[dict] = field(default_factory=list)


@dataclass(frozen=True)
class Resultado:
    cenario: Cenario
    falhas: list[tuple[str, int]]

    @property
    def testes_que_falharam(self) -> set[str]:
        return {teste for teste, _ in self.falhas}

    @property
    def se_comportou(self) -> bool:
        esperado = set(self.cenario.esperado)
        return self.testes_que_falharam == esperado if esperado else not self.falhas


CENARIOS = [Cenario(**dados) for dados in arquivos.dados("quebras")]


def _preparar(cenario: Cenario, db: Path, projeto: Path) -> None:
    with duckdb.connect(str(db)) as con:
        for comando in cenario.sql_raw:
            con.execute(comando)
    for troca in cenario.trocas:
        arquivo = projeto / troca["arquivo"]
        texto = arquivo.read_text(encoding="utf-8")
        if troca["antes"] not in texto:
            raise ValueError(f"{cenario.nome}: trecho não encontrado em {troca['arquivo']}")
        arquivo.write_text(texto.replace(troca["antes"], troca["depois"]), encoding="utf-8")


def _resultados_do_build(processo: subprocess.CompletedProcess, alvo: Path) -> list[dict]:
    if not (alvo / "run_results.json").exists():
        raise RuntimeError(
            "dbt build não gerou run_results.json:\n"
            f"{processo.stdout[-2000:]}\n{processo.stderr[-2000:]}"
        )
    return projeto_dbt.resultados(alvo)


def _falhas_dos_testes(resultados: list[dict]) -> list[tuple[str, int]]:
    falhas = []
    for resultado in resultados:
        if resultado["status"] not in ("fail", "error"):
            continue
        if not resultado["unique_id"].startswith("test."):
            raise RuntimeError(f"{resultado['unique_id']}: {resultado.get('message')}")
        falhas.append((resultado["unique_id"].split(".")[2], int(resultado.get("failures") or 0)))
    return sorted(falhas)


def rodar(cenario: Cenario, db_origem: Path) -> list[tuple[str, int]]:
    projeto_dbt.instalar_pacotes()
    with tempfile.TemporaryDirectory() as pasta:
        pasta = Path(pasta)
        db, projeto, alvo = pasta / "olist.duckdb", pasta / "dbt", pasta / "target"
        shutil.copyfile(db_origem, db)
        shutil.copytree(
            projeto_dbt.DBT_DIR, projeto, ignore=shutil.ignore_patterns("target", "logs")
        )
        _preparar(cenario, db, projeto)
        args = ["build", "--target-path", str(alvo), "--quiet"]
        processo = projeto_dbt.dbt_capturado(db, *args, projeto=projeto)
        resultados = _resultados_do_build(processo, alvo)
    return _falhas_dos_testes(resultados)


def _falhas(falhas: list[tuple[str, int]]) -> str:
    def linhas(quantidade: int) -> str:
        if not quantidade:
            return ""
        return f" ({formato.numero(quantidade)} {'linha' if quantidade == 1 else 'linhas'})"

    return "<br>".join(f"`{teste}`{linhas(quantidade)}" for teste, quantidade in falhas) or "nenhum"


def gerar(db_origem: Path, saida: Path, descricao: str) -> tuple[Path, list[Resultado]]:
    resultados = [Resultado(cenario, rodar(cenario, db_origem)) for cenario in CENARIOS]
    corpo = [
        [f"**{resultado.cenario.nome}**", resultado.cenario.o_que_mudou, _falhas(resultado.falhas)]
        for resultado in resultados
    ]
    tabela = formato.tabela(["cenário", "o que mudou", "testes que falharam"], corpo, "lll")
    hoje = date.today().isoformat()
    return arquivos.escrever(saida, "quebras", data=hoje, base=descricao, tabela=tabela), resultados
