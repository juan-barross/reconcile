import subprocess
from types import SimpleNamespace

import pytest

from reconcile import quebras
from reconcile.quebras import CENARIOS, Cenario, Resultado


def test_todo_cenario_tem_nome_unico_e_descricao():
    assert len({c.nome for c in CENARIOS}) == len(CENARIOS)
    assert all(c.o_que_mudou for c in CENARIOS)


@pytest.mark.slow
@pytest.mark.parametrize("cenario", CENARIOS, ids=lambda cenario: cenario.nome)
def test_cada_cenario_falha_so_os_testes_esperados(cenario, db_amostra):
    falhas = quebras.rodar(cenario, db_amostra)
    assert Resultado(cenario, falhas).testes_que_falharam == set(cenario.esperado)


def test_cenario_se_comporta_quando_falha_o_esperado():
    cenario = Cenario("x", "y", esperado=["a"])
    assert Resultado(cenario, [("a", 1)]).se_comportou
    assert not Resultado(cenario, []).se_comportou
    assert not Resultado(cenario, [("a", 1), ("b", 1)]).se_comportou


def test_controle_so_se_comporta_sem_falhas():
    controle = Cenario("controle", "nada")
    assert Resultado(controle, []).se_comportou
    assert not Resultado(controle, [("a", 1)]).se_comportou


def test_erro_em_modelo_nao_conta_como_teste_que_pegou():
    resultados = [
        {"status": "error", "unique_id": "model.reconcile.fct_pedidos", "message": "boom"}
    ]
    with pytest.raises(RuntimeError, match="model.reconcile.fct_pedidos: boom"):
        quebras._falhas_dos_testes(resultados)


def test_so_testes_com_falha_sao_contados():
    resultados = [
        {"status": "pass", "unique_id": "test.reconcile.ok.abc"},
        {"status": "fail", "unique_id": "test.reconcile.quebrado.abc", "failures": 3},
        {"status": "skipped", "unique_id": "model.reconcile.fct_pedidos"},
    ]
    assert quebras._falhas_dos_testes(resultados) == [("quebrado", 3)]


def test_build_sem_run_results_levanta_erro_com_a_saida_do_dbt(tmp_path):
    processo = SimpleNamespace(stdout="saida do dbt", stderr="erro do dbt")
    with pytest.raises(RuntimeError, match="(?s)não gerou run_results.json.*saida do dbt"):
        quebras._resultados_do_build(processo, tmp_path)


def test_build_com_run_results_devolve_os_resultados(tmp_path):
    (tmp_path / "run_results.json").write_text('{"results": [{"status": "pass"}]}')
    processo = subprocess.CompletedProcess([], 0, "", "")
    assert quebras._resultados_do_build(processo, tmp_path) == [{"status": "pass"}]
