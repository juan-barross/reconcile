from collections import defaultdict
from dataclasses import dataclass

import duckdb
import numpy as np

from reconcile import banco

JANELA = 180
PONTOS_ATIVACAO = (30, 90, JANELA)
SIMULACOES = 2000
SEMENTE = 42

TemposPorCanal = dict[str, tuple[np.ndarray, np.ndarray]]


@dataclass(frozen=True)
class Canal:
    canal: str
    leads: int
    contratos: int
    receitas_180d: np.ndarray


@dataclass(frozen=True)
class Estimativa:
    canal: str
    leads: int
    contratos: int
    contratos_observados: int
    conversao: float
    receita_media_bruta: float
    receita_media: float
    valor: float
    valor_ic: tuple[float, float]
    conversao_ic: tuple[float, float]


@dataclass(frozen=True)
class Ativacao:
    canal: str
    contratos: int
    ativado_ate: dict[int, float]


def carregar(con: duckdb.DuckDBPyConnection) -> list[Canal]:
    receitas = defaultdict(list)
    for canal, receita in banco.linhas(con, "receitas_180d"):
        receitas[canal].append(receita)
    return [
        Canal(canal, leads, contratos, np.array(receitas[canal]))
        for canal, leads, contratos in banco.linhas(con, "leads_por_canal")
    ]


def encolher_proporcoes(sucessos: np.ndarray, tentativas: np.ndarray) -> np.ndarray:
    taxa_geral = sucessos.sum() / tentativas.sum()
    variancia_do_acaso = np.mean(taxa_geral * (1 - taxa_geral) / tentativas)
    variancia_entre_grupos = np.var(sucessos / tentativas, ddof=1) - variancia_do_acaso
    if variancia_entre_grupos <= 0:
        return np.full(len(sucessos), taxa_geral)
    forca_prior = max(taxa_geral * (1 - taxa_geral) / variancia_entre_grupos - 1, 0.0)
    return (sucessos + forca_prior * taxa_geral) / (tentativas + forca_prior)


def encolher_medias(amostras: list[np.ndarray]) -> np.ndarray:
    com_dados = [amostra for amostra in amostras if len(amostra)]
    todas = np.concatenate(com_dados)
    media_geral, variancia_dentro = todas.mean(), todas.var(ddof=1)
    medias = np.array([amostra.mean() for amostra in com_dados])
    tamanhos = np.array([len(amostra) for amostra in com_dados])
    variancia_entre = (
        max(np.var(medias, ddof=1) - np.mean(variancia_dentro / tamanhos), 0.0)
        if len(com_dados) > 1
        else 0.0
    )

    def encolhida(amostra: np.ndarray) -> float:
        if not len(amostra) or variancia_entre == 0:
            return media_geral
        peso = variancia_entre / (variancia_entre + variancia_dentro / len(amostra))
        return peso * amostra.mean() + (1 - peso) * media_geral

    return np.array([encolhida(amostra) for amostra in amostras])


def receita_media_geral(canais: list[Canal]) -> float:
    return float(np.concatenate([canal.receitas_180d for canal in canais]).mean())


def _simular(
    leads: np.ndarray, contratos: np.ndarray, amostras: list[np.ndarray], simulacoes: int
) -> tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(SEMENTE)
    conversoes = np.empty((simulacoes, len(leads)))
    valores = np.empty((simulacoes, len(leads)))
    for i in range(simulacoes):
        sorteados = rng.binomial(leads.astype(int), contratos / leads).astype(float)
        conversoes[i] = encolher_proporcoes(sorteados, leads)
        reamostra = [
            rng.choice(amostra, size=len(amostra)) if len(amostra) else amostra
            for amostra in amostras
        ]
        valores[i] = conversoes[i] * encolher_medias(reamostra)
    return conversoes, valores


def estimar(canais: list[Canal], simulacoes: int = SIMULACOES) -> list[Estimativa]:
    leads = np.array([canal.leads for canal in canais], dtype=float)
    contratos = np.array([canal.contratos for canal in canais], dtype=float)
    amostras = [canal.receitas_180d for canal in canais]
    conversao, media = encolher_proporcoes(contratos, leads), encolher_medias(amostras)
    conversoes, valores = _simular(leads, contratos, amostras, simulacoes)
    valor_ic = np.percentile(valores, [2.5, 97.5], axis=0)
    conversao_ic = np.percentile(conversoes, [2.5, 97.5], axis=0)

    return [
        Estimativa(
            canal=canal.canal,
            leads=canal.leads,
            contratos=canal.contratos,
            contratos_observados=len(canal.receitas_180d),
            conversao=float(conversao[i]),
            receita_media_bruta=(
                float(canal.receitas_180d.mean()) if len(canal.receitas_180d) else 0.0
            ),
            receita_media=float(media[i]),
            valor=float(conversao[i] * media[i]),
            valor_ic=tuple(map(float, valor_ic[:, i])),
            conversao_ic=tuple(map(float, conversao_ic[:, i])),
        )
        for i, canal in enumerate(canais)
    ]


def curva_kaplan_meier(tempos: np.ndarray, eventos: np.ndarray) -> list[tuple[float, float]]:
    dias, indice = np.unique(tempos, return_inverse=True)
    vendas = np.bincount(indice, weights=eventos.astype(float))
    em_risco = len(tempos) - np.concatenate(([0], np.cumsum(np.bincount(indice))[:-1]))
    sobrevivencia = np.cumprod(1 - vendas / em_risco)
    return [(0.0, 1.0), *zip(dias.tolist(), sobrevivencia.tolist(), strict=True)]


def ativados_ate(tempos: np.ndarray, eventos: np.ndarray, pontos: tuple[int, ...]) -> dict:
    dias, sobrevivencia = map(np.array, zip(*curva_kaplan_meier(tempos, eventos), strict=True))
    posicao = np.searchsorted(dias, pontos, side="right") - 1
    return {
        ponto: float(1 - sobrevivencia[indice])
        for ponto, indice in zip(pontos, posicao, strict=True)
    }


def tempos_de_ativacao(con: duckdb.DuckDBPyConnection) -> TemposPorCanal:
    grupos = defaultdict(list)
    for canal, vendeu, dias in banco.linhas(con, "ativacao"):
        for grupo in (canal, "todos"):
            grupos[grupo].append((dias, vendeu))
    return {
        grupo: tuple(map(np.array, zip(*observacoes, strict=True)))
        for grupo, observacoes in grupos.items()
    }


def ativacao(tempos: TemposPorCanal) -> list[Ativacao]:
    grupos = sorted(tempos.items(), key=lambda item: -len(item[1][0]))
    return [
        Ativacao(
            canal,
            len(dias),
            ativados_ate(dias.astype(float), vendeu.astype(bool), PONTOS_ATIVACAO),
        )
        for canal, (dias, vendeu) in grupos
    ]
