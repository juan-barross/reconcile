import json
import os
import re
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

import duckdb

from reconcile import banco
from reconcile.pontes import camada_unica
from reconcile.semantica import CATALOGO

OPENROUTER = os.environ.get("OPENROUTER_API_KEY")
MODELO = os.environ.get(
    "RECONCILE_MODELO", "anthropic/claude-opus-5.5" if OPENROUTER else "claude-opus-5-5"
)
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

FERRAMENTAS = {
    Versao.A: {
        "name": "sql",
        "description": "Executa uma consulta SQL (DuckDB) de leitura nas tabelas do esquema raw, "
        "que guardam os CSVs da Olist como texto: raw.orders, raw.order_items, "
        "raw.order_payments, raw.customers, raw.sellers, raw.products, raw.order_reviews, "
        "raw.marketing_qualified_leads, raw.closed_deals.",
        "input_schema": {
            "type": "object",
            "properties": {"consulta": {"type": "string"}},
            "required": ["consulta"],
            "additionalProperties": False,
        },
    },
    Versao.B: {
        "name": "metrica",
        "description": "Devolve o valor oficial de uma métrica do contrato num mês. Métricas: "
        + "; ".join(f"{metrica}: {definicao}" for metrica, definicao in DEFINICOES.items())
        + ".",
        "input_schema": {
            "type": "object",
            "properties": {
                "metrica": {"type": "string", "enum": list(DEFINICOES)},
                "mes": {"type": "string", "pattern": "^\\d{4}-\\d{2}$"},
            },
            "required": ["metrica", "mes"],
            "additionalProperties": False,
        },
    },
}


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


def _cliente():
    import anthropic

    if OPENROUTER:
        return anthropic.Anthropic(base_url="https://openrouter.ai/api", auth_token=OPENROUTER)
    return anthropic.Anthropic()


def _resultados_das_ferramentas(blocos, versao: Versao, db_path: Path) -> list[dict]:
    return [
        {
            "type": "tool_result",
            "tool_use_id": bloco.id,
            "content": executar(versao, bloco.input, db_path),
        }
        for bloco in blocos
        if bloco.type == "tool_use"
    ]


def _resposta(mensagem, tokens_entrada: int, tokens_saida: int) -> Resposta:
    texto = "".join(bloco.text for bloco in mensagem.content if bloco.type == "text")
    valor = extrair_valor(texto) if mensagem.stop_reason == "end_turn" else None
    return Resposta(texto, valor, tokens_entrada, tokens_saida, mensagem.stop_reason)


def perguntar(pergunta: str, versao: Versao, db_path: Path, cliente=None) -> Resposta:
    cliente = cliente or _cliente()
    mensagens = [{"role": "user", "content": pergunta}]
    entrada = saida = 0
    ultimo_erro = None
    for _ in range(MAX_VOLTAS):
        mensagem = cliente.messages.create(
            model=MODELO,
            max_tokens=4096,
            system=SISTEMA,
            tools=[FERRAMENTAS[versao]],
            messages=mensagens,
            output_config={"effort": "low"},
        )
        entrada, saida = entrada + mensagem.usage.input_tokens, saida + mensagem.usage.output_tokens
        if mensagem.stop_reason != "tool_use":
            return _resposta(mensagem, entrada, saida)
        resultados = _resultados_das_ferramentas(mensagem.content, versao, db_path)
        erros = [
            resultado["content"]
            for resultado in resultados
            if resultado["content"].startswith(PREFIXO_ERRO)
        ]
        ultimo_erro = erros[-1] if erros else ultimo_erro
        mensagens.append({"role": "assistant", "content": mensagem.content})
        mensagens.append({"role": "user", "content": resultados})
    motivo = f" (último erro: {ultimo_erro})" if ultimo_erro else ""
    texto = f"o agente não concluiu em {MAX_VOLTAS} voltas: {pergunta}{motivo}"
    return Resposta(texto, None, entrada, saida, "max_voltas")
