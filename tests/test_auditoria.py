import csv

import pytest

from reconcile import amostra, banco
from reconcile.auditoria import CHECAGENS, auditar, rodar
from reconcile.caminhos import DATA_DIR, FONTES

DERIVADAS_DAS_PLANTADAS = {"pessoas com mais de um customer_id": 4}
CSV_REAL = DATA_DIR / "csv"


def test_auditoria_acha_cada_anomalia_plantada_e_mais_nada(db_amostra):
    with banco.ler(db_amostra) as con:
        resultados = {c["nome"]: n for c, n in rodar(con)}
    esperado = {c["nome"]: 0 for c in CHECAGENS} | DERIVADAS_DAS_PLANTADAS | amostra.PLANTADAS
    assert resultados == esperado


def test_relatorio_tem_uma_linha_por_checagem(db_amostra, tmp_path):
    texto = auditar(db_amostra, tmp_path / "auditoria.md").read_text(encoding="utf-8")
    for c in CHECAGENS:
        assert f"| {c['nome']} |" in texto


def test_relatorio_usa_quebra_de_linha_unix(db_amostra, tmp_path):
    saida = auditar(db_amostra, tmp_path / "auditoria.md")
    assert b"\r\n" not in saida.read_bytes()


@pytest.mark.skipif(not CSV_REAL.exists(), reason="sem os CSVs reais (rode `reconcile baixar`)")
@pytest.mark.parametrize("fonte", FONTES, ids=lambda fonte: fonte.arquivo)
def test_amostra_tem_os_mesmos_cabecalhos_do_dado_real(fonte):
    with (CSV_REAL / fonte.arquivo).open(encoding="utf-8-sig") as f:
        real = next(csv.reader(f))
    assert amostra.CABECALHOS[fonte.tabela] == real
