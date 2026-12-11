from pathlib import Path

from reconcile import arquivos, banco, formato, pontes
from reconcile.formato import numero, reais, reais_com_sinal


def _fracao(parte: float, todo: float) -> str:
    return formato.pct(parte / todo, 0) if todo else formato.TRACO


def _ponte_receita(ponte: dict) -> str:
    corpo = [
        ["**vendas** (itens + frete, data da compra)", f"**{reais(ponte['vendas'])}**"],
        *([nome, reais_com_sinal(valor)] for nome, valor in pontes.componentes(ponte) if valor),
        ["**financeiro** (pagamentos, data de aprovação)", f"**{reais(ponte['financeiro'])}**"],
    ]
    return formato.tabela(["", "R$"], corpo)


def _resposta(respostas: dict, mes: str, area: str, pergunta: str, formatar=numero) -> str:
    return formatar(pontes.total(respostas, area, pergunta, mes))


def _pauta(respostas: dict, mes: str) -> str:
    perguntas = [("lojistas conquistados", numero), ("clientes novos", numero), ("receita", reais)]
    corpo = [
        [pergunta, *(_resposta(respostas, mes, area, pergunta, formatar) for area in pontes.AREAS)]
        for pergunta, formatar in perguntas
    ]
    return formato.tabela(["pergunta", "marketing", "vendas", "financeiro", "operação"], corpo)


def _lojistas_mes(ponte: dict, rotulo: str) -> str:
    corpo = [
        ["**marketing** (mês do primeiro contato)", f"**{numero(ponte['marketing'])}**"],
        [
            f"contato em {rotulo}, contrato fechado em outro mês",
            f"− {numero(ponte['contato_fechou_em_outro'])}",
        ],
        [
            f"contrato fechado em {rotulo}, contato em outro mês",
            f"+ {numero(ponte['fechou_contato_em_outro'])}",
        ],
        ["**vendas** (mês do fechamento)", f"**{numero(ponte['vendas'])}**"],
        [
            f"fechou em {rotulo} e nunca vendeu",
            f"− {numero(ponte['fechou_nunca_vendeu'])}",
        ],
        [
            f"fechou em {rotulo} e só vendeu num mês seguinte",
            f"− {numero(ponte['fechou_vendeu_depois'])}",
        ],
        [
            f"fechou antes e fez a primeira venda em {rotulo}",
            f"+ {numero(ponte['fechou_antes_vendeu_no_mes'])}",
        ],
        ["**operação** (mês da primeira venda)", f"**{numero(ponte['operacao'])}**"],
    ]
    return formato.tabela(["", "lojistas"], corpo)


def _lojistas_base(ponte: dict) -> str:
    corpo = [
        [
            "primeiro contato e fechamento em meses diferentes",
            f"{numero(ponte['fora_do_mes'])} de {numero(ponte['contratos'])} "
            f"({_fracao(ponte['fora_do_mes'], ponte['contratos'])})",
            "marketing contra vendas, mês a mês",
        ],
        [
            "contrato assinado, lojista nunca vendeu",
            f"{numero(ponte['nunca_venderam'])} "
            f"({_fracao(ponte['nunca_venderam'], ponte['contratos'])})",
            "vendas contra operação",
        ],
        [
            "... dos quais fecharam depois do último pedido da base",
            numero(ponte["fechados_depois_da_base"]),
            "operação não tinha como contar",
        ],
    ]
    return formato.tabela(["causa", "lojistas", "quem é afetado"], corpo, "lrl")


def _clientes(clientes: dict) -> str:
    corpo = [
        [
            "pedidos de quem já tinha comprado antes, contados como cliente novo",
            numero(clientes["contados_a_mais"]),
        ]
    ]
    return formato.tabela(["causa", "clientes"], corpo)


def _camada_unica(oficial: dict, rotulo: str) -> str:
    corpo = [
        ("lojistas contratados", numero(oficial["lojistas_contratados"]), "data do contrato"),
        (
            "lojistas ativados",
            numero(oficial["lojistas_ativados"]),
            "primeira venda válida, no mês dela",
        ),
        (
            "clientes novos",
            numero(oficial["clientes_novos"]),
            "pessoa (`customer_unique_id`), primeira compra válida",
        ),
        (
            "pedidos válidos",
            numero(oficial["pedidos_validos"]),
            "sem cancelados, indisponíveis ou pedidos sem item",
        ),
        ("receita bruta", reais(oficial["receita_bruta"]), "itens + frete, data da compra"),
        (
            "receita paga",
            reais(oficial["receita_paga"]),
            "pagamentos, data de aprovação (reserva: compra)",
        ),
        ("ticket médio", reais(oficial["ticket_medio"]), "receita bruta ÷ pedidos válidos"),
    ]
    return formato.tabela(["métrica", rotulo, "regra (ver contrato)"], corpo, "lrl")


def _campos_lojistas(
    respostas: dict, mes: str, rotulo: str, lojistas: dict, lojistas_do_mes: dict
) -> dict:
    return {
        "loj_marketing": _resposta(respostas, mes, "marketing", "lojistas conquistados"),
        "loj_vendas": _resposta(respostas, mes, "vendas", "lojistas conquistados"),
        "loj_operacao": _resposta(respostas, mes, "operacao", "lojistas conquistados"),
        "contratos": numero(lojistas["contratos"]),
        "venderam": numero(lojistas["venderam"]),
        "lojistas_mes": _lojistas_mes(lojistas_do_mes, rotulo),
        "lojistas_base": _lojistas_base(lojistas),
        "mediana": numero(lojistas["mediana_dias"]),
        "nunca_venderam": numero(lojistas["nunca_venderam"]),
    }


def _campos_clientes(respostas: dict, mes: str, clientes: dict) -> dict:
    return {
        "customer_ids": numero(clientes["customer_ids"]),
        "pessoas": numero(clientes["pessoas"]),
        "contados_a_mais": numero(clientes["contados_a_mais"]),
        "pessoas_que_voltaram": numero(clientes["pessoas_que_voltaram"]),
        "cli_marketing": _resposta(respostas, mes, "marketing", "clientes novos"),
        "cli_operacao": _resposta(respostas, mes, "operacao", "clientes novos"),
        "clientes": _clientes(clientes),
    }


def _campos_receita(receita: dict, receita_do_mes: dict) -> dict:
    return {
        "receita": _ponte_receita(receita),
        "pago_sem_item": reais(receita["pago_sem_item"]),
        "pago_a_mais": reais(receita["pago_a_mais"]),
        "pago_a_mais_pedidos": numero(receita["pago_a_mais_pedidos"]),
        "pago_a_mais_parcelados": numero(receita["pago_a_mais_parcelados"]),
        "cancelados_vendas": reais(receita["cancelados_vendas"]),
        "cancelados_financeiro": reais(receita["cancelados_financeiro"]),
        "receita_mes": _ponte_receita(receita_do_mes),
    }


def gerar(db_path: Path, saida: Path, mes: str) -> Path:
    with banco.ler(db_path) as con:
        respostas = pontes.respostas(con)
        lojistas = pontes.ponte_lojistas(con)
        lojistas_do_mes = pontes.ponte_lojistas_mes(con, mes)
        clientes = pontes.ponte_clientes(con)
        receita = pontes.ponte_receita(con)
        receita_do_mes = pontes.ponte_receita(con, mes)
        oficial = pontes.camada_unica(con, mes)
    rotulo = formato.mes_extenso(mes)
    return arquivos.escrever(
        saida,
        "a_reuniao",
        mes=rotulo,
        pauta=_pauta(respostas, mes),
        camada_unica=_camada_unica(oficial, rotulo),
        **_campos_lojistas(respostas, mes, rotulo, lojistas, lojistas_do_mes),
        **_campos_clientes(respostas, mes, clientes),
        **_campos_receita(receita, receita_do_mes),
    )
