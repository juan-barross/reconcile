import json
import os
import re
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

import duckdb
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_core.tools import StructuredTool
from pydantic import BaseModel, Field

from reconcile import banco
from reconcile.pontes import camada_unica
from reconcile.semantica import CATALOGO

OPENROUTER = os.environ.get("OPENROUTER_API_KEY")
MODELO = os.environ.get("RECONCILE_MODELO", "nvidia/nemotron-3-ultra-550b-a55b:free")
OPENROUTER_URL = "https://openrouter.ai/api/v1"
MOTIVOS = {"stop": "end_turn", "tool_calls": "tool_use", "length": "max_tokens"}
MAX_VOLTAS = 8
MAX_LINHAS = 50
AJUSTES_DA_CONEXAO = (
    "SET enable_external_access=false",
    "SET memory_limit='1GB'",
    "SET threads=2",
    "SET lock_configuration=true",
)
PREFIXO_ERRO = "erro: "


class Versao(StrEnum):
    A = "A"
    B = "B"


SISTEMA = (
    "Você responde perguntas de negócio sobre a Olist, um marketplace brasileiro, usando as "
    "ferramentas disponíveis. Termine sempre com uma linha no formato 'RESPOSTA: <número>', "
    "sem separador de milhar e com ponto como separador decimal."
)

DEFINICOES = {metrica["nome"]: metrica["definicao"] for metrica in CATALOGO}

DESCRICOES = {
    Versao.A: "Executa uma consulta SQL (DuckDB) de leitura nas tabelas do esquema raw, "
    "que guardam os CSVs da Olist como texto: raw.orders, raw.order_items, "
    "raw.order_payments, raw.customers, raw.sellers, raw.products, raw.order_reviews, "
    "raw.marketing_qualified_leads, raw.closed_deals.",
    Versao.B: "Devolve o valor oficial de uma métrica do contrato num mês. Métricas: "
    + "; ".join(f"{metrica}: {definicao}" for metrica, definicao in DEFINICOES.items())
    + ".",
}


class ConsultaSql(BaseModel):
    consulta: str


class PedidoDeMetrica(BaseModel):
    metrica: str = Field(description="Uma destas: " + ", ".join(DEFINICOES) + ".")
    mes: str = Field(description="Mês no formato AAAA-MM.")


FERRAMENTAS = {Versao.A: ("sql", ConsultaSql), Versao.B: ("metrica", PedidoDeMetrica)}


@dataclass(frozen=True)
class Resposta:
    texto: str
    valor: float | None
    tokens_entrada: int
    tokens_saida: int
    stop_reason: str


def extrair_valor(texto: str) -> float | None:
    achado = re.search(r"RESPOSTA:\s*(-?\d+(?:\.\d+)?)\s*$", texto, re.MULTILINE)
    return float(achado.group(1)) if achado else None


def _erro(motivo) -> str:
    return f"{PREFIXO_ERRO}{motivo}"


def _so_raw(db_path: Path) -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    con.execute(f"ATTACH '{db_path.as_posix()}' AS origem (READ_ONLY)")
    con.execute("CREATE SCHEMA raw")
    tabelas = con.execute(
        "select table_name from information_schema.tables "
        "where table_catalog = 'origem' and table_schema = 'raw'"
    ).fetchall()
    for (tabela,) in tabelas:
        con.execute(f'CREATE TABLE raw."{tabela}" AS FROM origem.raw."{tabela}"')
    con.execute("DETACH origem")
    return con


def _sql(con: duckdb.DuckDBPyConnection, entrada: dict) -> str:
    try:
        linhas = con.execute(entrada["consulta"]).fetchmany(MAX_LINHAS + 1)
    except duckdb.Error as erro:
        return _erro(erro)
    corte = [f"só as {MAX_LINHAS} primeiras linhas"] if len(linhas) > MAX_LINHAS else []
    return json.dumps(linhas[:MAX_LINHAS] + corte, default=str, ensure_ascii=False)


def _metrica(con: duckdb.DuckDBPyConnection, entrada: dict) -> str:
    if entrada["metrica"] not in DEFINICOES:
        return _erro(f"métrica desconhecida: {entrada['metrica']}")
    try:
        return json.dumps(camada_unica(con, entrada["mes"])[entrada["metrica"]])
    except ValueError as erro:
        return _erro(erro)


EXECUTORES = {Versao.A: (_so_raw, _sql), Versao.B: (banco.ler, _metrica)}


def executar(versao: Versao, entrada: dict, db_path: Path) -> str:
    conectar, responder = EXECUTORES[versao]
    with conectar(db_path) as con:
        for ajuste in AJUSTES_DA_CONEXAO:
            con.execute(ajuste)
        return responder(con, entrada)


def ferramenta(versao: Versao, db_path: Path) -> StructuredTool:
    nome, esquema = FERRAMENTAS[versao]
    return StructuredTool.from_function(
        func=lambda **entrada: executar(versao, entrada, db_path),
        name=nome,
        description=DESCRICOES[versao],
        args_schema=esquema,
    )


def _modelo():
    from langchain_openai import ChatOpenAI

    return ChatOpenAI(
        model=MODELO,
        base_url=OPENROUTER_URL,
        api_key=OPENROUTER,
        max_tokens=4096,
        extra_body={"reasoning": {"effort": "low"}},
    )


def motivo_da_parada(mensagem: AIMessage) -> str:
    motivo = mensagem.response_metadata.get("finish_reason", "")
    return MOTIVOS.get(motivo, motivo)


def _resposta(mensagem: AIMessage, tokens_entrada: int, tokens_saida: int) -> Resposta:
    motivo = motivo_da_parada(mensagem)
    valor = extrair_valor(mensagem.text) if motivo == "end_turn" else None
    return Resposta(mensagem.text, valor, tokens_entrada, tokens_saida, motivo)


def perguntar(pergunta: str, versao: Versao, db_path: Path, modelo=None) -> Resposta:
    ferramenta_da_versao = ferramenta(versao, db_path)
    chat = (modelo or _modelo()).bind_tools([ferramenta_da_versao])
    mensagens = [SystemMessage(SISTEMA), HumanMessage(pergunta)]
    entrada = saida = 0
    ultimo_erro = None
    for _ in range(MAX_VOLTAS):
        mensagem = chat.invoke(mensagens)
        uso = mensagem.usage_metadata or {}
        entrada += uso.get("input_tokens", 0)
        saida += uso.get("output_tokens", 0)
        if motivo_da_parada(mensagem) != "tool_use":
            return _resposta(mensagem, entrada, saida)
        mensagens.append(mensagem)
        for chamada in mensagem.tool_calls:
            resultado = ferramenta_da_versao.invoke(chamada)
            mensagens.append(resultado)
            if resultado.content.startswith(PREFIXO_ERRO):
                ultimo_erro = resultado.content
    motivo = f" (último erro: {ultimo_erro})" if ultimo_erro else ""
    texto = f"o agente não concluiu em {MAX_VOLTAS} voltas: {pergunta}{motivo}"
    return Resposta(texto, None, entrada, saida, "max_voltas")
