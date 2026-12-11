from pathlib import Path

import yaml

PACOTE = Path(__file__).parent


def dados(nome: str):
    return yaml.safe_load((PACOTE / f"{nome}.yml").read_text(encoding="utf-8"))


def escrever(saida: Path, modelo: str, /, **valores) -> Path:
    texto = (PACOTE / "modelos" / f"{modelo}.md").read_text(encoding="utf-8")
    saida.parent.mkdir(parents=True, exist_ok=True)
    saida.write_text(texto.format(**valores), encoding="utf-8", newline="\n")
    return saida
