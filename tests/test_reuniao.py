import duckdb
import pytest

from reconcile import pontes, reuniao


@pytest.fixture
def con(db_amostra_staging):
    with duckdb.connect(str(db_amostra_staging), read_only=True) as c:
        yield c


MESES_COM_PEDIDOS = ["2018-01", "2018-02", "2018-03", "2018-04", "2018-05"]


def test_ponte_de_receita_fecha_na_base(con):
    assert pontes.fecha_receita(pontes.ponte_receita(con))


@pytest.mark.parametrize("mes", MESES_COM_PEDIDOS)
def test_ponte_de_receita_fecha_em_cada_mes(con, mes):
    assert pontes.fecha_receita(pontes.ponte_receita(con, mes))


def test_ponte_de_receita_acha_as_causas_plantadas(con):
    p = pontes.ponte_receita(con)
    assert p["pago_a_mais_pedidos"] == 3
    assert p["pago_a_mais_parcelados"] == 3
    assert p["pago_sem_item"] == pytest.approx(160.0)
    assert p["sem_pagamento"] == pytest.approx(20.0)
    assert p["pago_a_menos"] == 0


def test_ponte_de_receita_bate_com_as_consultas_das_areas(con):
    r = pontes.respostas(con)
    p = pontes.ponte_receita(con)
    assert pontes.total(r, "vendas", "receita") == pytest.approx(p["vendas"])
    assert pontes.total(r, "financeiro", "receita") == pytest.approx(p["financeiro"])


def test_ponte_de_lojistas(con):
    p = pontes.ponte_lojistas(con)
    assert (p["contratos"], p["nunca_venderam"], p["venderam"]) == (4, 2, 2)


@pytest.mark.parametrize(
    ("mes", "ponte", "consultas"),
    [
        ("2017-11", (4, 2, 0), (4, 2, None)),
        ("2017-12", (0, 1, 0), (None, 1, None)),
        ("2018-01", (0, 1, 2), (None, 1, 2)),
        ("2018-02", (0, 0, 0), (None, None, None)),
    ],
)
def test_ponte_de_lojistas_mensal_fecha_e_bate_com_as_consultas(con, mes, ponte, consultas):
    p = pontes.ponte_lojistas_mes(con, mes)
    r = pontes.respostas(con)
    assert pontes.fecha_lojistas(p)
    assert (p["marketing"], p["vendas"], p["operacao"]) == ponte
    areas = ("marketing", "vendas", "operacao")
    assert tuple(pontes.total(r, area, "lojistas conquistados", mes) for area in areas) == consultas


@pytest.mark.parametrize("mes", ["2018-3", "2018-13", "2030-01", "2017-01"])
@pytest.mark.parametrize(
    "consulta", [pontes.camada_unica, pontes.ponte_lojistas_mes, pontes.ponte_receita]
)
def test_mes_mal_digitado_ou_sem_dados_e_erro(con, consulta, mes):
    with pytest.raises(ValueError, match="mês"):
        consulta(con, mes)


def test_ponte_de_clientes(con):
    p = pontes.ponte_clientes(con)
    assert (p["customer_ids"], p["pessoas"], p["contados_a_mais"]) == (30, 26, 4)


def test_pagina_gerada(db_amostra_staging, tmp_path):
    saida = reuniao.gerar(db_amostra_staging, tmp_path / "a_reuniao.md", "2018-03")
    texto = saida.read_text(encoding="utf-8")
    assert "## A pauta: mar/2018" in texto
    assert "| lojistas conquistados |" in texto
    assert "None" not in texto
    assert "R$ nan" not in texto
