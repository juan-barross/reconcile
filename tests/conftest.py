import shutil

import pytest

from reconcile import amostra, projeto_dbt
from reconcile.carregar import carregar


@pytest.fixture(scope="session")
def db_amostra(tmp_path_factory):
    pasta = tmp_path_factory.mktemp("amostra")
    amostra.escrever(pasta / "csv")
    db = pasta / "olist.duckdb"
    carregar(pasta / "csv", db)
    return db


@pytest.fixture(scope="session")
def db_amostra_staging(db_amostra, tmp_path_factory):
    db = tmp_path_factory.mktemp("dbt") / "olist.duckdb"
    shutil.copyfile(db_amostra, db)
    processo = projeto_dbt.dbt_capturado(db, "run", "--quiet")
    assert processo.returncode == 0, processo.stdout + processo.stderr
    return db
