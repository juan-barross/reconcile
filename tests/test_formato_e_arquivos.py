import pytest

from reconcile import arquivos, banco, formato


@pytest.mark.parametrize(
    ("valor", "casas", "esperado"),
    [(1234567, 0, "1.234.567"), (1234.5, 2, "1.234,50"), (0, 0, "0"), (None, 0, "—")],
)
def test_numero(valor, casas, esperado):
    assert formato.numero(valor, casas) == esperado


@pytest.mark.parametrize(
    ("valor", "esperado"),
    [(1152656.99, "R$ 1.152.656,99"), (-10, "−R$ 10,00"), (None, "—")],
)
def test_reais(valor, esperado):
    assert formato.reais(valor) == esperado


@pytest.mark.parametrize(("valor", "esperado"), [(10, "+ R$ 10,00"), (-10, "− R$ 10,00")])
def test_reais_com_sinal(valor, esperado):
    assert formato.reais_com_sinal(valor) == esperado


@pytest.mark.parametrize(
    ("formatar", "esperado"),
    [
        (lambda: formato.pct(0.1215), "12,2%"),
        (lambda: formato.pct(0.51, 0), "51%"),
        (lambda: formato.milhoes(1152656.99, 2), "R$ 1,15 mi"),
        (lambda: formato.mes_extenso("2018-03"), "mar/2018"),
    ],
)
def test_pct_milhoes_e_mes(formatar, esperado):
    assert formatar() == esperado


@pytest.mark.parametrize("mes", ["2018-3", "2018-13", "2018-00", "18-03", "2018-03-01", ""])
def test_mes_mal_formado_e_recusado(mes):
    with pytest.raises(ValueError, match="mês inválido"):
        formato.validar_mes(mes)


def test_tabela_alinha_e_aceita_cabecalho_vazio():
    texto = formato.tabela(["", "R$"], [["vendas", "10"]])
    assert texto.splitlines() == ["| | R$ |", "|---|---:|", "| vendas | 10 |"]
    assert formato.tabela(["a", "b", "c"], [], "lrl").splitlines()[1] == "|---|---:|---|"


def test_escrever_preenche_o_modelo(tmp_path):
    saida = arquivos.escrever(tmp_path / "p.md", "painel", tabela="TABELA")
    texto = saida.read_text(encoding="utf-8")
    assert "TABELA" in texto and "{" not in texto


def test_cada_consulta_carrega():
    nomes = [p.stem for p in (arquivos.PACOTE / "sql").glob("*.sql")]
    assert {"camada_unica", "ponte_receita", "ativacao", "mes_com_dados"} <= set(nomes)
    assert all(banco.sql(n).strip() for n in nomes)


@pytest.mark.parametrize(
    ("arquivo", "chaves"),
    [
        ("auditoria", {"categoria", "nome", "sql", "leitura"}),
        ("quebras", {"nome", "o_que_mudou"}),
        ("metricas", {"nome", "definicao", "enunciado"}),
    ],
)
def test_yaml_tem_a_forma_esperada(arquivo, chaves):
    itens = arquivos.dados(arquivo)
    nomes = [item["nome"] for item in itens]
    assert itens
    assert all(chaves <= set(item) for item in itens)
    assert len(nomes) == len(set(nomes))
