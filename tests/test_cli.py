import pytest
from typer.testing import CliRunner

from reconcile import caminhos, crescimento, quebras, veredito
from reconcile.cli import app
from reconcile.quebras import Cenario, Resultado
from reconcile.veredito import Checagem

rodar = CliRunner().invoke


@pytest.fixture
def pasta_de_dados(tmp_path, monkeypatch):
    monkeypatch.setattr(caminhos, "DATA_DIR", tmp_path)
    return tmp_path / "amostra"


@pytest.mark.parametrize(
    "comando", ["tudo", "reuniao", "painel", "quebrar", "avaliar", "gerar-perguntas"]
)
def test_ajuda_lista_o_comando(comando):
    assert comando in rodar(app, ["--help"]).output


def test_baixar_na_amostra_escreve_os_csvs(pasta_de_dados):
    assert rodar(app, ["--amostra", "baixar"]).exit_code == 0
    assert len(list((pasta_de_dados / "csv").glob("*.csv"))) == 11


def test_carregar_na_amostra_cria_o_banco(pasta_de_dados):
    rodar(app, ["--amostra", "baixar"])
    resultado = rodar(app, ["--amostra", "carregar"])
    assert resultado.exit_code == 0
    assert (pasta_de_dados / "olist.duckdb").exists()
    assert "customers" in resultado.output


def test_auditar_na_amostra_escreve_o_relatorio(pasta_de_dados):
    for comando in ("baixar", "carregar", "auditar"):
        assert rodar(app, ["--amostra", comando]).exit_code == 0, comando
    assert "Checagens" in (pasta_de_dados / "auditoria.md").read_text(encoding="utf-8")


@pytest.mark.parametrize(("falhas", "codigo"), [([("a", 1)], 0), ([], 1)])
def test_quebrar_sai_com_erro_quando_o_teste_esperado_nao_pega(
    falhas, codigo, pasta_de_dados, monkeypatch
):
    resultado = Resultado(Cenario("x", "y", esperado=["a"]), falhas)
    monkeypatch.setattr(quebras, "gerar", lambda _, saida, __: (saida, [resultado]))

    assert rodar(app, ["--amostra", "quebrar"]).exit_code == codigo


def test_perguntar_recusa_versao_desconhecida():
    resultado = rodar(app, ["perguntar", "Quantos leads?", "--versao", "C"])
    assert resultado.exit_code == 2


def test_veredito_fecha_as_pontes_na_amostra(db_amostra_staging, tmp_path):
    resultado = veredito.checagens(db_amostra_staging, "2018-01")
    assert all(c.fecha for c in resultado)
    texto = veredito.escrever(resultado, tmp_path / "v.md", "2018-01").read_text(encoding="utf-8")
    assert "jan/2018" in texto and "**não**" not in texto


def test_veredito_acusa_ponte_que_nao_fecha(tmp_path):
    saida = veredito.escrever(
        [Checagem("receita", "1, 2", fecha=False)], tmp_path / "v.md", "2018-03"
    )
    assert "| receita | 1, 2 | **não** |" in saida.read_text(encoding="utf-8")


def test_growth_review_na_amostra(db_amostra_staging, tmp_path):
    texto = crescimento.gerar(db_amostra_staging, tmp_path).read_text(encoding="utf-8")
    assert "## Recomendações" in texto
    assert (tmp_path / "img" / "conversao_por_canal.png").exists()
