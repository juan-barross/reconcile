from pathlib import Path

import numpy as np

from reconcile import arquivos, banco, formato, graficos
from reconcile.formato import numero, pct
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


def _reais_inteiros(valor: float) -> str:
    return formato.reais(valor, casas=0)


def _com_intervalo(centro: str, intervalo: tuple[float, float], formatar) -> str:
    inicio, fim = intervalo
    return f"{centro} ({formatar(inicio)} a {formatar(fim)})"


def _conversoes_nao_se_cruzam(um_canal, outro_canal) -> bool:
    fim_do_primeiro_antes = um_canal.conversao_ic[1] < outro_canal.conversao_ic[0]
    fim_do_segundo_antes = outro_canal.conversao_ic[1] < um_canal.conversao_ic[0]
    return fim_do_primeiro_antes or fim_do_segundo_antes


def _totais(estimativas: list) -> tuple[int, int]:
    leads = sum(estimativa.leads for estimativa in estimativas)
    contratos = sum(estimativa.contratos for estimativa in estimativas)
    return leads, contratos


def _graficos(img: Path, estimativas: list, ativacoes: list, tempos: TemposPorCanal) -> None:
    total_leads, total_contratos = _totais(estimativas)
    graficos.conversao_por_canal(
        estimativas, total_contratos / total_leads, img / "conversao_por_canal.png"
    )
    maiores = [ativacao.canal for ativacao in ativacoes if ativacao.canal != "todos"][:3]
    graficos.ativacao_por_canal(tempos, maiores, img / "ativacao_por_canal.png")


def _tabela_valor(por_valor: list) -> str:
    corpo = [
        [
            estimativa.canal,
            numero(estimativa.leads),
            estimativa.contratos,
            _com_intervalo(pct(estimativa.conversao), estimativa.conversao_ic, pct),
            _com_intervalo(_reais_inteiros(estimativa.valor), estimativa.valor_ic, _reais_inteiros),
            _reais_inteiros(0.10 * estimativa.valor),
        ]
        for estimativa in por_valor
    ]
    return formato.tabela(CABECALHO_VALOR, corpo, "lrrllr")


def _tabela_sensibilidade(por_valor: list) -> str:
    return formato.tabela(
        ["canal", *(f"taxa {int(100 * taxa)}%" for taxa in TAXAS)],
        [
            [estimativa.canal, *(_reais_inteiros(taxa * estimativa.valor) for taxa in TAXAS)]
            for estimativa in por_valor[:5]
        ],
    )


def _tabela_ativacao(ativacoes: list) -> str:
    corpo = [
        [
            ativacao.canal,
            ativacao.contratos,
            *(pct(ativacao.ativado_ate[dias]) for dias in PONTOS_ATIVACAO),
        ]
        for ativacao in ativacoes
        if ativacao.contratos >= MIN_CONTRATOS
    ]
    return formato.tabela(
        ["canal", "contratos", "vendeu em 30 dias", "em 90 dias", "em 180 dias"], corpo
    )


def _busca_contra_canais_fracos(por_canal: dict) -> dict:
    busca = [por_canal["paid_search"], por_canal["organic_search"]]
    fracos = [por_canal["social"], por_canal["email"]]
    separados = all(_conversoes_nao_se_cruzam(forte, fraco) for forte in busca for fraco in fracos)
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
    todos = next(ativacao for ativacao in ativacoes if ativacao.canal == "todos")
    _, em_90, em_janela = (todos.ativado_ate[dias] for dias in PONTOS_ATIVACAO)
    return {
        "sem_venda": pct(1 - em_janela),
        "ativ_90": pct(em_90),
        "ativ_janela": pct(em_janela),
        "pontos": f"{100 * (em_janela - em_90):.0f}",
        "venda_por_ativado": _reais_inteiros(receita_por_contrato / max(em_janela, 1e-9)),
    }


def _sem_canal(canais: list, por_canal: dict, total_leads: int, total_contratos: int) -> dict:
    sem_canal = por_canal["unknown"]
    receitas = next(canal.receitas_180d for canal in canais if canal.canal == "unknown")
    return {
        "leads_sem_canal": pct(sem_canal.leads / total_leads),
        "contratos_sem_canal": pct(sem_canal.contratos / total_contratos),
        "conv_sem_canal": pct(sem_canal.conversao),
        "media_bruta_sem_canal": _reais_inteiros(sem_canal.receita_media_bruta),
        "concentracao": pct(receitas.max() / receitas.sum() if receitas.sum() else 0),
        "mediana_sem_canal": _reais_inteiros(float(np.median(receitas)) if len(receitas) else 0),
    }


def gerar(db_path: Path, pasta: Path) -> Path:
    with banco.ler(db_path) as con:
        canais, tempos = carregar(con), tempos_de_ativacao(con)
    estimativas = estimar(canais)
    ativacoes = ativacao(tempos)
    por_canal = {estimativa.canal: estimativa for estimativa in estimativas}
    total_leads, total_contratos = _totais(estimativas)
    por_contrato = receita_media_geral(canais)
    por_valor = sorted(estimativas, key=lambda estimativa: -estimativa.valor)

    _graficos(pasta / "img", estimativas, ativacoes, tempos)
    return arquivos.escrever(
        pasta / "growth_review.md",
        "growth_review",
        janela=JANELA,
        **_busca_contra_canais_fracos(por_canal),
        **_ativacao_geral(ativacoes, por_contrato),
        **_sem_canal(canais, por_canal, total_leads, total_contratos),
        total_leads=numero(total_leads),
        valor=_tabela_valor(por_valor),
        max_observados=max(estimativa.contratos_observados for estimativa in estimativas),
        receita_por_contrato=_reais_inteiros(por_contrato),
        sensibilidade=_tabela_sensibilidade(por_valor),
        ativacao=_tabela_ativacao(ativacoes),
        total_contratos=total_contratos,
        n_canais=len(estimativas),
    )
