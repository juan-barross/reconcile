import json
import os
import subprocess
import sys
from pathlib import Path

from reconcile.caminhos import RAIZ

DBT_DIR = RAIZ / "dbt"
TEMPO_MAXIMO = 900

_DBT = [sys.executable, "-c", "from dbt.cli.main import cli; cli()"]
_MF = [sys.executable, "-c", "from dbt_metricflow.cli.main import cli; cli()"]


def _ambiente(db_path: Path) -> dict[str, str]:
    return {
        **os.environ,
        "RECONCILE_DB_PATH": str(db_path.resolve()),
        "DBT_PROFILES_DIR": str(DBT_DIR),
        "PYTHONUTF8": "1",
    }


def _projeto(caminho: Path) -> list[str]:
    return ["--project-dir", str(caminho), "--profiles-dir", str(caminho)]


def instalar_pacotes() -> None:
    if not (DBT_DIR / "dbt_packages").exists():
        subprocess.run([*_DBT, "deps", "--quiet", *_projeto(DBT_DIR)], check=True)


def _executar(comando: list[str], db_path: Path, **extra) -> subprocess.CompletedProcess:
    instalar_pacotes()
    return subprocess.run(
        comando,
        env=_ambiente(db_path),
        text=True,
        encoding="utf-8",
        errors="replace",
        stdin=subprocess.DEVNULL,
        timeout=TEMPO_MAXIMO,
        **extra,
    )


def dbt(db_path: Path, *args: str) -> subprocess.CompletedProcess:
    return _executar([*_DBT, *args, *_projeto(DBT_DIR)], db_path)


def dbt_capturado(
    db_path: Path, *args: str, projeto: Path = DBT_DIR
) -> subprocess.CompletedProcess:
    return _executar([*_DBT, *args, *_projeto(projeto)], db_path, capture_output=True)


def mf(db_path: Path, *args: str) -> subprocess.CompletedProcess:
    return _executar([*_MF, *args], db_path, cwd=DBT_DIR, capture_output=True)


def resultados(alvo: Path = DBT_DIR / "target") -> list[dict]:
    return json.loads((alvo / "run_results.json").read_text(encoding="utf-8"))["results"]


def apagar_resultados(alvo: Path = DBT_DIR / "target") -> None:
    (alvo / "run_results.json").unlink(missing_ok=True)
