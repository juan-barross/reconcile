from pathlib import Path

import numpy as np

from reconcile import base, graficos
from reconcile.base import numero, pct
from reconcile.valor_por_lead import (
    JANELA,
    PONTOS_ATIVACAO,
    TemposPorCanal,
    ativacao,
    carregar,
    estimar,
    receita_media_geral,
    tempos_de_ativacao,
)

TAXAS = (0.05, 0.10, 0.15, 0.20)
MIN_CONTRATOS = 15
CABECALHO_VALOR = [
    "canal",
    "leads",
    "contratos",
    "conversão (IC 95%)",
    "vendas em 180 dias por lead (IC 95%)",
    "receita da Olist por lead, taxa de 10%",
]


def _r(valor: float) -> str:
    return base.reais(valor, casas=0)


def _intervalo(centro: str, ic: tuple[float, float], fmt) -> str:
    return f"{centro} ({fmt(ic[0])} a {fmt(ic[1])})"


def _separados(a, b) -> bool:
    return a.conversao_ic[1] < b.conversao_ic[0] or b.conversao_ic[1] < a.conversao_ic[0]


def _totais(estimativas: list) -> tuple[int, int]:
    return sum(e.leads for e in estimativas), sum(e.contratos for e in estimativas)


def _graficos(img: Path, estimativas: list, ativacoes: list, tempos: TemposPorCanal) -> None:
    total_leads, total_contratos = _totais(estimativas)
    graficos.conversao_por_canal(
        estimativas, total_contratos / total_leads, img / "conversao_por_canal.png"
    )
    maiores = [a.canal for a in ativacoes if a.canal != "todos"][:3]
    graficos.ativacao_por_canal(tempos, maiores, img / "ativacao_por_canal.png")


def _tabela_valor(por_valor: list) -> str:
    corpo = [
        [
            e.canal,
            numero(e.leads),
            e.contratos,
            _intervalo(pct(e.conversao), e.conversao_ic, pct),
            _intervalo(_r(e.valor), e.valor_ic, _r),
            _r(0.10 * e.valor),
        ]
        for e in por_valor
    ]
    return base.tabela(CABECALHO_VALOR, corpo, "lrrllr")


def _tabela_sensibilidade(por_valor: list) -> str:
    return base.tabela(
        ["canal", *(f"taxa {int(100 * t)}%" for t in TAXAS)],
        [[e.canal, *(_r(t * e.valor) for t in TAXAS)] for e in por_valor[:5]],
    )


def _tabela_ativacao(ativacoes: list) -> str:
    corpo = [
        [a.canal, a.contratos, *(pct(a.ativado_ate[d]) for d in PONTOS_ATIVACAO)]
        for a in ativacoes
        if a.contratos >= MIN_CONTRATOS
    ]
    return base.tabela(
        ["canal", "contratos", "vendeu em 30 dias", "em 90 dias", "em 180 dias"], corpo
    )


def _busca_contra_canais_fracos(canal: dict) -> dict:
    busca = [canal["paid_search"], canal["organic_search"]]
    fracos = [canal["social"], canal["email"]]
    separados = all(_separados(b, f) for b in busca for f in fracos)
    return {
        "vezes": f"{busca[0].conversao / fracos[0].conversao:.0f}",
        "conv_paga": pct(busca[0].conversao),
        "conv_organica": pct(busca[1].conversao),
        "conv_social": pct(fracos[0].conversao),
        "conv_email": pct(fracos[1].conversao),
        "sobre_ic": "com intervalos que não se cruzam com os de busca"
        if separados
        else "embora alguns intervalos se cruzem com os de busca",
    }


def _ativacao_geral(ativacoes: list, receita_por_contrato: float) -> dict:
    todos = next(a for a in ativacoes if a.canal == "todos")
    _, em_90, em_janela = (todos.ativado_ate[d] for d in PONTOS_ATIVACAO)
    return {
        "sem_venda": pct(1 - em_janela),
        "ativ_90": pct(em_90),
        "ativ_janela": pct(em_janela),
        "pontos": f"{100 * (em_janela - em_90):.0f}",
        "venda_por_ativado": _r(receita_por_contrato / max(em_janela, 1e-9)),
    }


def _sem_canal(canais: list, canal: dict, total_leads: int, total_contratos: int) -> dict:
    sem_canal = canal["unknown"]
    receitas = next(c.receitas_180d for c in canais if c.canal == "unknown")
    return {
        "leads_sem_canal": pct(sem_canal.leads / total_leads),
        "contratos_sem_canal": pct(sem_canal.contratos / total_contratos),
        "conv_sem_canal": pct(sem_canal.conversao),
        "media_bruta_sem_canal": _r(sem_canal.receita_media_bruta),
        "concentracao": pct(receitas.max() / receitas.sum() if receitas.sum() else 0),
        "mediana_sem_canal": _r(float(np.median(receitas)) if len(receitas) else 0),
    }


def gerar(db_path: Path, pasta: Path) -> Path:
    with base.ler(db_path) as con:
        canais, tempos = carregar(con), tempos_de_ativacao(con)
    estimativas = estimar(canais)
    ativacoes = ativacao(tempos)
    canal = {e.canal: e for e in estimativas}
    total_leads, total_contratos = _totais(estimativas)
    por_contrato = receita_media_geral(canais)
    por_valor = sorted(estimativas, key=lambda e: -e.valor)

    _graficos(pasta / "img", estimativas, ativacoes, tempos)
    return base.escrever(
        pasta / "growth_review.md",
        "growth_review",
        janela=JANELA,
        **_busca_contra_canais_fracos(canal),
        **_ativacao_geral(ativacoes, por_contrato),
        **_sem_canal(canais, canal, total_leads, total_contratos),
        total_leads=numero(total_leads),
        valor=_tabela_valor(por_valor),
        max_observados=max(e.contratos_observados for e in estimativas),
        receita_por_contrato=_r(por_contrato),
        sensibilidade=_tabela_sensibilidade(por_valor),
        ativacao=_tabela_ativacao(ativacoes),
        total_contratos=total_contratos,
        n_canais=len(estimativas),
    )
