import duckdb
import pytest

from reconcile import pontes, semantica


@pytest.mark.parametrize("mes", ["2018-01", "2018-02", "2018-03"])
def test_metricflow_bate_com_os_marts(db_amostra_staging, mes):
    via_mf = semantica.por_mes(db_amostra_staging, mes)
    with duckdb.connect(str(db_amostra_staging), read_only=True) as con:
        via_marts = pontes.camada_unica(con, mes)

    com_valor_nos_marts = {metrica: valor for metrica, valor in via_marts.items() if valor}
    com_valor_no_mf = {metrica: valor for metrica, valor in via_mf.items() if valor}
    assert com_valor_no_mf == pytest.approx(com_valor_nos_marts, abs=0.01)


def test_mes_sem_dados_no_metricflow_e_erro(db_amostra_staging):
    with pytest.raises(ValueError, match="mês sem dados"):
        semantica.por_mes(db_amostra_staging, "2030-01")


def test_leads_por_canal_soma_o_total(db_amostra_staging):
    linhas = semantica.consultar(
        db_amostra_staging, ("leads",), group_by=("metric_time__month", "lead__canal")
    )
    assert sum(float(x["leads"]) for x in linhas) == 10
    assert {x["lead__canal"] for x in linhas} >= {"unknown", "organic_search"}


def test_catalogo_tem_a_forma_do_contrato():
    nomes = [metrica["nome"] for metrica in semantica.CATALOGO]
    assert tuple(nomes) == semantica.METRICAS
    assert all("{mes}" in metrica["enunciado"] for metrica in semantica.CATALOGO)
