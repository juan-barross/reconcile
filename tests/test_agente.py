import json

import duckdb
import pytest
from langchain_core.messages import AIMessage, ToolMessage

from reconcile import agente, avaliacao
from reconcile.agente import Versao
from reconcile.pontes import camada_unica
from reconcile.semantica import CATALOGO


def mensagem(motivo, texto="", chamadas=(), tokens=(10, 5)):
    return AIMessage(
        content=texto,
        tool_calls=[{"name": "f", "args": args, "id": f"t{i}"} for i, args in enumerate(chamadas)],
        usage_metadata={
            "input_tokens": tokens[0],
            "output_tokens": tokens[1],
            "total_tokens": sum(tokens),
        },
        response_metadata={"finish_reason": motivo},
    )


class ModeloFalso:
    def bind_tools(self, ferramentas):
        assert len(ferramentas) == 1
        return self


class ModeloQueConsulta(ModeloFalso):
    def __init__(self, entrada_para, erra_em=None):
        self.entrada_para = entrada_para
        self.erra_em = erra_em

    def invoke(self, mensagens):
        pergunta = mensagens[1].content
        ultima = mensagens[-1]
        if isinstance(ultima, ToolMessage):
            resultado = json.loads(ultima.content)
            valor = resultado[0][0] if isinstance(resultado, list) else resultado
            if pergunta == self.erra_em:
                valor = -1
            return mensagem("stop", f"RESPOSTA: {valor}")
        return mensagem("tool_calls", chamadas=[self.entrada_para(pergunta)])


class ModeloSemFim(ModeloFalso):
    def __init__(self, entrada=None):
        self.entrada = entrada

    def invoke(self, _):
        chamadas = [self.entrada] if self.entrada else []
        return mensagem("tool_calls", chamadas=chamadas, tokens=(1, 1))


class ModeloInterrompido(ModeloFalso):
    def invoke(self, _):
        return mensagem("length", "RESPOSTA: 3", tokens=(1, 1))


@pytest.fixture(scope="module")
def perguntas(db_amostra_staging, tmp_path_factory):
    arquivo = tmp_path_factory.mktemp("avaliacao") / "perguntas.jsonl"
    return avaliacao.carregar_perguntas(avaliacao.gerar_perguntas(db_amostra_staging, arquivo))


MESES_DA_AMOSTRA = ["2018-01", "2018-02", "2018-03", "2018-04", "2018-05"]


def executar_sql(consulta, db):
    return agente.executar(Versao.A, {"consulta": consulta}, db)


def test_versao_b_responde_pela_camada_unica(db_amostra_staging):
    modelo = ModeloQueConsulta(lambda _: {"metrica": "lojistas_contratados", "mes": "2018-01"})
    resposta = agente.perguntar("Quantos lojistas?", Versao.B, db_amostra_staging, modelo)
    with duckdb.connect(str(db_amostra_staging), read_only=True) as con:
        assert resposta.valor == camada_unica(con, "2018-01")["lojistas_contratados"]
    assert (resposta.tokens_entrada, resposta.tokens_saida) == (20, 10)


def test_versao_b_devolve_erro_para_metrica_inexistente(db_amostra_staging):
    entrada = {"metrica": "inexistente", "mes": "2018-01"}
    assert agente.executar(Versao.B, entrada, db_amostra_staging).startswith("erro")


def test_versao_b_devolve_erro_para_mes_sem_dados(db_amostra_staging):
    entrada = {"metrica": "leads", "mes": "2030-01"}
    assert "mês sem dados" in agente.executar(Versao.B, entrada, db_amostra_staging)


def test_versao_a_consulta_o_raw(db_amostra_staging):
    assert executar_sql("select count(*) from raw.orders", db_amostra_staging) == "[[30]]"


@pytest.mark.parametrize(
    "consulta",
    [
        "select * from read_text('pyproject.toml')",
        "select * from read_csv('pyproject.toml')",
        "select * from glob('*')",
        "copy (select 1) to 'saida_do_agente.csv'",
        "attach 'outro.duckdb' as outro",
        "install httpfs",
        "set enable_external_access = true",
    ],
)
def test_versao_a_nao_sai_do_banco(consulta, db_amostra_staging):
    assert executar_sql(consulta, db_amostra_staging).startswith("erro")


def test_versao_a_so_enxerga_o_raw(db_amostra_staging):
    esquemas = "select distinct table_schema from information_schema.tables"

    assert executar_sql(esquemas, db_amostra_staging) == '[["raw"]]'
    assert executar_sql("use marts", db_amostra_staging).startswith("erro")


def test_versao_a_avisa_quando_corta_o_resultado(db_amostra_staging):
    linhas = json.loads(executar_sql("select * from range(60)", db_amostra_staging))

    assert len(linhas) == agente.MAX_LINHAS + 1
    assert "primeiras" in linhas[-1]


def test_avaliacao_compara_as_versoes(db_amostra_staging, perguntas, tmp_path):
    total = len(CATALOGO) * len(MESES_DA_AMOSTRA)
    entradas = {p["pergunta"]: {"metrica": p["metrica"], "mes": p["mes"]} for p in perguntas}
    resultados = avaliacao.avaliar(
        db_amostra_staging, perguntas, versoes=(Versao.B,), modelo=ModeloQueConsulta(entradas.get)
    )
    assert sorted({p["mes"] for p in perguntas}) == MESES_DA_AMOSTRA
    assert len(perguntas) == total
    assert avaliacao.acertos(resultados[Versao.B]) == (total, total)
    relatorio = avaliacao.para_markdown(resultados, "claude-opus-5-5", tmp_path / "agente.md")
    assert f"{total} de {total} (100%)" in relatorio.read_text(encoding="utf-8")


def test_avaliacao_conta_a_resposta_errada(db_amostra_staging, perguntas):
    entradas = {p["pergunta"]: {"metrica": p["metrica"], "mes": p["mes"]} for p in perguntas}
    modelo = ModeloQueConsulta(entradas.get, erra_em=perguntas[0]["pergunta"])
    resultados = avaliacao.avaliar(
        db_amostra_staging, perguntas, versoes=(Versao.B,), modelo=modelo
    )
    total = len(perguntas)
    assert avaliacao.acertos(resultados[Versao.B]) == (total - 1, total)


def test_agente_que_nao_conclui_fica_sem_valor_e_guarda_os_tokens(db_amostra_staging):
    resposta = agente.perguntar("Quantos leads?", Versao.B, db_amostra_staging, ModeloSemFim())

    assert "não concluiu" in resposta.texto
    assert resposta.valor is None
    assert resposta.tokens_entrada == agente.MAX_VOLTAS


def test_agente_que_nao_conclui_informa_o_ultimo_erro(db_amostra_staging):
    modelo = ModeloSemFim({"metrica": "inexistente", "mes": "2018-01"})
    resposta = agente.perguntar("Quantos leads?", Versao.B, db_amostra_staging, modelo)

    assert "métrica desconhecida: inexistente" in resposta.texto


def test_resposta_interrompida_nao_vira_valor(db_amostra_staging):
    resposta = agente.perguntar(
        "Quantos leads?", Versao.B, db_amostra_staging, ModeloInterrompido()
    )
    assert (resposta.valor, resposta.stop_reason) == (None, "max_tokens")


def test_ferramentas_saem_do_langchain_com_o_esquema_certo(db_amostra_staging):
    sql = agente.ferramenta(Versao.A, db_amostra_staging)
    metrica = agente.ferramenta(Versao.B, db_amostra_staging)

    assert (sql.name, metrica.name) == ("sql", "metrica")
    assert all(m["nome"] in metrica.args["metrica"]["description"] for m in CATALOGO)
    assert sql.invoke({"consulta": "select count(*) from raw.orders"}) == "[[30]]"
