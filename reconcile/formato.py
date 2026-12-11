import re

TRACO = "—"
FORMATO_MES = re.compile(r"\d{4}-(0[1-9]|1[0-2])")
ABREVIACOES_MES = [
    "jan",
    "fev",
    "mar",
    "abr",
    "mai",
    "jun",
    "jul",
    "ago",
    "set",
    "out",
    "nov",
    "dez",
]


def validar_mes(mes: str) -> None:
    if not FORMATO_MES.fullmatch(mes):
        raise ValueError(f"mês inválido: {mes!r}, use AAAA-MM")


def tabela(cabecalho: list[str], corpo: list[list], alinhar: str = "") -> str:
    alinhar = alinhar or "l" + "r" * (len(cabecalho) - 1)
    regua = "|" + "|".join("---:" if lado == "r" else "---" for lado in alinhar) + "|"
    linhas = ["| " + " | ".join(map(str, celulas)) + " |" for celulas in [cabecalho, *corpo]]
    return "\n".join([linhas[0].replace("|  |", "| |"), regua, *linhas[1:]])


def numero(valor: float | None, casas: int = 0) -> str:
    if valor is None:
        return TRACO
    return f"{valor:,.{casas}f}".translate(str.maketrans(",.", ".,"))


def reais(valor: float | None, casas: int = 2) -> str:
    if valor is None:
        return TRACO
    texto = f"R$ {numero(abs(valor), casas)}"
    return f"−{texto}" if valor < 0 else texto


def reais_com_sinal(valor: float) -> str:
    sinal = "+" if valor >= 0 else "−"
    return f"{sinal} R$ {numero(abs(valor), 2)}"


def milhoes(valor: float, casas: int = 1) -> str:
    return f"R$ {numero(valor / 1e6, casas)} mi"


def pct(fracao: float, casas: int = 1) -> str:
    return f"{numero(100 * fracao, casas)}%"


def mes_extenso(mes: str) -> str:
    ano, numero_do_mes = mes.split("-")
    return f"{ABREVIACOES_MES[int(numero_do_mes) - 1]}/{ano}"
