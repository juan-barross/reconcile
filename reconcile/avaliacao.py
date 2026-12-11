import json
from pathlib import Path

from reconcile import arquivos, banco, formato
from reconcile.agente import MODELO, Versao, perguntar
from reconcile.caminhos import RAIZ
from reconcile.pontes import camada_unica, tem_dados
from reconcile.semantica import CATALOGO

PERGUNTAS = RAIZ / "avaliacao" / "perguntas.jsonl"
MESES_AVALIADOS = {
    "2018-01": "janeiro",
    "2018-02": "fevereiro",
    "2018-03": "março",
    "2018-04": "abril",
    "2018-05": "maio",
    "2018-06": "junho",
}
ENUNCIADOS = {metrica["nome"]: metrica["enunciado"] for metrica in CATALOGO}
PRECO_POR_MILHAO = {
    "claude-opus-5-5": (4.0, 20.0),
    "claude-sonnet-5-5": (2.0, 10.0),
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-haiku-4-5": (1.0, 5.0),
}
TOLERANCIA_RELATIVA = 0.005
TOLERANCIA_ABSOLUTA = 0.5
ACESSO = {Versao.A: "SQL nas tabelas brutas (raw)", Versao.B: "só as métricas do contrato"}
CABECALHO = ["versão", "acesso", "consistentes", "tokens (entrada / saída)", "custo"]


def gerar_perguntas(db_path: Path, saida: Path = PERGUNTAS) -> Path:
    with banco.ler(db_path) as con:
        meses = {mes: nome for mes, nome in MESES_AVALIADOS.items() if tem_dados(con, mes)}
        oficial = {mes: camada_unica(con, mes) for mes in meses}
    perguntas = [
        {
            "pergunta": texto.format(mes=f"{nome} de 2018"),
            "metrica": metrica,
            "mes": mes,
            "esperado": round(oficial[mes][metrica], 2),
        }
        for mes, nome in meses.items()
        for metrica, texto in ENUNCIADOS.items()
    ]
    saida.parent.mkdir(parents=True, exist_ok=True)
    linhas = (json.dumps(pergunta, ensure_ascii=False) for pergunta in perguntas)
    saida.write_text("\n".join(linhas) + "\n", encoding="utf-8", newline="\n")
    return saida


def carregar_perguntas(arquivo: Path = PERGUNTAS) -> list[dict]:
    return [json.loads(linha) for linha in arquivo.read_text(encoding="utf-8").splitlines()]


def consistente(valor: float | None, esperado: float) -> bool:
    if valor is None:
        return False
    return abs(valor - esperado) <= max(TOLERANCIA_RELATIVA * abs(esperado), TOLERANCIA_ABSOLUTA)


def avaliar(
    db_path: Path, perguntas: list[dict], versoes=(Versao.A, Versao.B), modelo=None
) -> dict:
    return {
        v: [(p, perguntar(p["pergunta"], v, db_path, modelo)) for p in perguntas] for v in versoes
    }


def acertos(respostas: list, metrica: str | None = None) -> tuple[int, int]:
    escolhidas = [(p, r) for p, r in respostas if metrica in (None, p["metrica"])]
    return sum(consistente(r.valor, p["esperado"]) for p, r in escolhidas), len(escolhidas)


def _custo(modelo: str, entrada: int, saida: int) -> str:
    if modelo.endswith(":free"):
        return "US$ 0,00"
    nome = modelo.removeprefix("anthropic/").replace(".", "-")
    if nome not in PRECO_POR_MILHAO:
        return formato.TRACO
    preco_entrada, preco_saida = PRECO_POR_MILHAO[nome]
    return f"US$ {formato.numero((entrada * preco_entrada + saida * preco_saida) / 1e6, 2)}"


def _resumo(versao: Versao, respostas: list, modelo: str) -> list[str]:
    certos, total = acertos(respostas)
    entrada = sum(resposta.tokens_entrada for _, resposta in respostas)
    saida = sum(resposta.tokens_saida for _, resposta in respostas)
    return [
        versao,
        ACESSO[versao],
        f"{certos} de {total} ({formato.pct(certos / total, 0)})",
        f"{formato.numero(entrada)} / {formato.numero(saida)}",
        _custo(modelo, entrada, saida),
    ]


def para_markdown(resultados: dict, modelo: str, saida: Path) -> Path:
    resumo = [_resumo(versao, respostas, modelo) for versao, respostas in resultados.items()]
    por_metrica = [
        [
            metrica,
            *("{} de {}".format(*acertos(respostas, metrica)) for respostas in resultados.values()),
        ]
        for metrica in ENUNCIADOS
    ]
    return arquivos.escrever(
        saida,
        "agente",
        modelo=modelo,
        n=len(next(iter(resultados.values()))),
        resumo=formato.tabela(CABECALHO, resumo, "llrrr"),
        por_metrica=formato.tabela(["métrica", *resultados], por_metrica),
    )


def gerar_relatorio(db_path: Path, saida: Path, modelo=None) -> Path:
    return para_markdown(avaliar(db_path, carregar_perguntas(), modelo=modelo), MODELO, saida)
