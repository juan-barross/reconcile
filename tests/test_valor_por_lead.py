import numpy as np
import pytest

from reconcile.valor_por_lead import (
    Canal,
    encolher_medias,
    encolher_proporcoes,
    estimar,
    kaplan_meier,
    receita_media_geral,
)


@pytest.fixture(scope="module")
def canais():
    rng = np.random.default_rng(1)
    return [
        Canal("a", 500, 80, rng.exponential(1500, size=30)),
        Canal("b", 400, 20, rng.exponential(1500, size=8)),
        Canal("c", 50, 2, np.array([])),
    ]


@pytest.fixture(scope="module")
def estimativas(canais):
    return {e.canal: e for e in estimar(canais, simulacoes=300)}


@pytest.fixture(scope="module")
def amostras_de_receita():
    rng = np.random.default_rng(0)
    return [rng.exponential(100, size=k) for k in (3, 5, 8, 40, 60, 300)]


def test_kaplan_meier_confere_com_a_conta_a_mao():
    tempos = np.array([10, 15, 20, 30, 40], dtype=float)
    eventos = np.array([True, False, True, False, False])
    ativado = kaplan_meier(tempos, eventos, (5, 10, 25))
    assert ativado[5] == pytest.approx(0.0)
    assert ativado[10] == pytest.approx(0.2)
    assert ativado[25] == pytest.approx(1 - 0.8 * 2 / 3)


def test_encolhimento_nao_mexe_quando_os_canais_sao_iguais():
    x = np.array([10.0, 20.0, 40.0])
    n = np.array([100.0, 200.0, 400.0])
    assert encolher_proporcoes(x, n) == pytest.approx([0.1, 0.1, 0.1])


def test_encolhimento_puxa_mais_o_canal_pequeno():
    x = np.array([300.0, 280.0, 2.0])
    n = np.array([1000.0, 2000.0, 5.0])
    bruto = x / n
    p = encolher_proporcoes(x, n)
    assert abs(p[2] - bruto[2]) > abs(p[0] - bruto[0])


def test_encolhimento_leva_o_canal_pequeno_para_baixo():
    x = np.array([300.0, 280.0, 2.0])
    n = np.array([1000.0, 2000.0, 5.0])
    assert encolher_proporcoes(x, n)[2] < x[2] / n[2]


def test_media_encolhida_fica_entre_a_bruta_e_a_geral(amostras_de_receita):
    medias = encolher_medias(amostras_de_receita)
    geral = np.concatenate(amostras_de_receita).mean()
    for amostra, media in zip(amostras_de_receita, medias, strict=True):
        assert min(amostra.mean(), geral) - 1e-9 <= media <= max(amostra.mean(), geral) + 1e-9


def test_media_encolhida_anda_mais_nas_amostras_pequenas(amostras_de_receita):
    medias = encolher_medias(amostras_de_receita)
    geral = np.concatenate(amostras_de_receita).mean()
    andou = [
        abs(a.mean() - m) / abs(a.mean() - geral)
        for a, m in zip(amostras_de_receita, medias, strict=True)
    ]
    assert andou[0] >= andou[-1]


def test_receita_media_geral_e_a_media_de_todos_os_contratos(canais):
    todas = np.concatenate([c.receitas_180d for c in canais])
    assert receita_media_geral(canais) == pytest.approx(todas.mean())


def test_estimar_e_reprodutivel(canais, estimativas):
    de_novo = {e.canal: e for e in estimar(canais, simulacoes=300)}
    assert {c: e.valor_ic for c, e in estimativas.items()} == {
        c: e.valor_ic for c, e in de_novo.items()
    }


@pytest.mark.parametrize("canal", ["a", "b", "c"])
def test_intervalo_de_valor_contem_a_estimativa(estimativas, canal):
    e = estimativas[canal]
    assert e.valor_ic[0] <= e.valor <= e.valor_ic[1]


@pytest.mark.parametrize("canal", ["a", "b", "c"])
def test_intervalo_de_conversao_contem_a_estimativa(estimativas, canal):
    e = estimativas[canal]
    assert e.conversao_ic[0] <= e.conversao <= e.conversao_ic[1]
