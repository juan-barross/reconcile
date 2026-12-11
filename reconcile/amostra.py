import csv
from datetime import datetime, timedelta
from pathlib import Path

from reconcile.caminhos import FONTES

PLANTADAS = {
    "customer_id a mais que pessoas (customer_unique_id)": 4,
    "pedidos sem nenhum item": 2,
    "pedidos sem pagamento": 1,
    "contratos cujo lojista nunca vendeu": 2,
    "envio à transportadora antes da compra": 1,
    "linhas de avaliação que repetem um review_id": 1,
    "leads sem origem (nula)": 1,
    "leads com origem 'unknown'": 1,
    "pedidos pagos a mais que itens + frete (> R$ 1)": 3,
    "pagamentos com valor zero": 1,
    "produtos sem categoria": 1,
}

_COLUNAS = {
    "customers": "customer_id customer_unique_id customer_zip_code_prefix customer_city "
    "customer_state",
    "geolocation": "geolocation_zip_code_prefix geolocation_lat geolocation_lng "
    "geolocation_city geolocation_state",
    "orders": "order_id customer_id order_status order_purchase_timestamp order_approved_at "
    "order_delivered_carrier_date order_delivered_customer_date order_estimated_delivery_date",
    "order_items": "order_id order_item_id product_id seller_id shipping_limit_date price "
    "freight_value",
    "order_payments": "order_id payment_sequential payment_type payment_installments payment_value",
    "order_reviews": "review_id order_id review_score review_comment_title "
    "review_comment_message review_creation_date review_answer_timestamp",
    "products": "product_id product_category_name product_name_lenght "
    "product_description_lenght product_photos_qty product_weight_g product_length_cm "
    "product_height_cm product_width_cm",
    "sellers": "seller_id seller_zip_code_prefix seller_city seller_state",
    "product_category_translation": "product_category_name product_category_name_english",
    "marketing_qualified_leads": "mql_id first_contact_date landing_page_id origin",
    "closed_deals": "mql_id seller_id sdr_id sr_id won_date business_segment lead_type "
    "lead_behaviour_profile has_company has_gtin average_stock business_type "
    "declared_product_catalog_size declared_monthly_revenue",
}
CABECALHOS = {tabela: colunas.split() for tabela, colunas in _COLUNAS.items()}

INICIO_FUNIL = datetime(2017, 11, 1)
INICIO_VENDAS = datetime(2018, 1, 1, 10)
N_PEDIDOS = 30

PEDIDO_ENVIO_ANTES_DA_COMPRA = 3
PEDIDO_SEM_PAGAMENTO = 7
PEDIDOS_COM_JUROS = (5, 10, 15)
PEDIDO_COM_VOUCHER_ZERADO = 12
PEDIDOS_CANCELADOS_COM_ITENS = (27, 28)
PEDIDOS_SEM_ITENS = {29: "unavailable", 30: "canceled"}
CLIENTES_QUE_VOLTAM = range(21, 25)
PEDIDOS_COM_REVIEW_REPETIDO = (1, 2)
REVIEW_REPETIDO = "r01"
PEDIDOS_COM_DOIS_ITENS_A_CADA = 4
PRECO_E_FRETE_SEM_PAGAMENTO = (15, 5)
PRECO_BASE = 200
FRETE_PADRAO = 10
N_PRODUTOS = 5
N_LOJISTAS = 4
N_NOTAS = 5

DIAS_ENTRE_PEDIDOS = 5
HORAS_ATE_APROVACAO = 2
DIAS_ATE_ENVIO = 1
DIAS_ATE_ENTREGA = 6
DIAS_ATE_ESTIMATIVA = 15
DIAS_ATE_LIMITE_DE_ENVIO = 3
DIAS_ATE_AVALIACAO = 7
DIAS_ATE_RESPOSTA = 8

ORIGENS_DOS_LEADS = [
    "organic_search",
    "paid_search",
    "social",
    "organic_search",
    "email",
    "paid_search",
    "",
    "unknown",
    "referral",
    "direct_traffic",
]
PERFIL_DO_LOJISTA = ["health_beauty", "online_medium", "cat", "", "", "", "reseller", "", "0.0"]
CONTRATOS_FECHADOS = [(1, "s1", 10), (2, "s2", 12), (3, "s5", 30), (4, "s6", 40)]

FORMATO_DATA_HORA = "%Y-%m-%d %H:%M:%S"


def _data_hora(momento: datetime | None) -> str:
    return momento.strftime(FORMATO_DATA_HORA) if momento else ""


def _dia(momento: datetime) -> str:
    return momento.strftime("%Y-%m-%d 00:00:00")


def _catalogo(tabelas: dict) -> None:
    tabelas["product_category_translation"] += [
        ["beleza_saude", "health_beauty"],
        ["esporte_lazer", "sports_leisure"],
        ["informatica_acessorios", "computers_accessories"],
    ]
    categorias = ["beleza_saude", "esporte_lazer", "informatica_acessorios", "beleza_saude", ""]
    for i, categoria in enumerate(categorias, 1):
        tabelas["products"].append([f"p{i}", categoria, "40", "300", "2", "500", "20", "10", "15"])
    for i in range(1, N_LOJISTAS + 1):
        tabelas["sellers"].append([f"s{i}", f"0{i}000", "sao paulo", "SP"])
        tabelas["geolocation"].append([f"0{i}000", "-23.5", "-46.6", "sao paulo", "SP"])


def _funil(tabelas: dict) -> None:
    for i, origem in enumerate(ORIGENS_DOS_LEADS, 1):
        contato = (INICIO_FUNIL + timedelta(days=7 * i)).date().isoformat()
        tabelas["marketing_qualified_leads"].append([f"m{i:02d}", contato, f"lp{i % 3}", origem])

    for numero_do_lead, seller, dias in CONTRATOS_FECHADOS:
        fechado = INICIO_FUNIL + timedelta(days=7 * numero_do_lead + dias, hours=14)
        tabelas["closed_deals"].append(
            [
                f"m{numero_do_lead:02d}",
                seller,
                "sdr1",
                "sr1",
                _data_hora(fechado),
                *PERFIL_DO_LOJISTA,
            ]
        )


def _clientes(tabelas: dict) -> None:
    for i in range(1, N_PEDIDOS + 1):
        pessoa = i - 20 if i in CLIENTES_QUE_VOLTAM else i
        tabelas["customers"].append([f"c{i:02d}", f"u{pessoa:02d}", "01000", "sao paulo", "SP"])


def _pagamentos(pedido: str, i: int, total: float) -> list[list[str]]:
    if i in PEDIDOS_SEM_ITENS:
        return [[pedido, "1", "credit_card", "1", "80.00"]]
    if i == PEDIDO_SEM_PAGAMENTO:
        return []
    if i in PEDIDOS_COM_JUROS:
        return [[pedido, "1", "credit_card", "6", f"{total * 1.02:.2f}"]]
    if i == PEDIDO_COM_VOUCHER_ZERADO:
        return [
            [pedido, "1", "credit_card", "1", f"{total:.2f}"],
            [pedido, "2", "voucher", "1", "0.00"],
        ]
    return [[pedido, "1", "boleto", "1", f"{total:.2f}"]]


def _codigo(i: int) -> str:
    return f"o{i:02d}"


def _compra(i: int) -> datetime:
    return INICIO_VENDAS + timedelta(days=DIAS_ENTRE_PEDIDOS * i)


def _status(i: int) -> str:
    if i in PEDIDOS_CANCELADOS_COM_ITENS:
        return "canceled"
    return PEDIDOS_SEM_ITENS.get(i, "delivered")


def _pedido(i: int) -> list[str]:
    compra, status = _compra(i), _status(i)
    envio = compra + timedelta(days=DIAS_ATE_ENVIO)
    if i == PEDIDO_ENVIO_ANTES_DA_COMPRA:
        envio = compra - timedelta(days=DIAS_ATE_ENVIO)
    entrega = compra + timedelta(days=DIAS_ATE_ENTREGA)
    if status != "delivered":
        envio = entrega = None
    aprovacao = compra + timedelta(hours=HORAS_ATE_APROVACAO)
    estimada = _dia(compra + timedelta(days=DIAS_ATE_ESTIMATIVA))
    datas = map(_data_hora, [compra, aprovacao, envio, entrega])
    return [_codigo(i), f"c{i:02d}", status, *datas, estimada]


def _preco_e_frete(i: int) -> tuple[int, int]:
    if i == PEDIDO_SEM_PAGAMENTO:
        return PRECO_E_FRETE_SEM_PAGAMENTO
    return PRECO_BASE + i, FRETE_PADRAO


def _quantidade_de_itens(i: int) -> int:
    if i in PEDIDOS_SEM_ITENS:
        return 0
    return 2 if i % PEDIDOS_COM_DOIS_ITENS_A_CADA == 0 else 1


def _itens(i: int, pedido: str, compra: datetime) -> tuple[list[list[str]], float]:
    preco, frete = _preco_e_frete(i)
    limite = _data_hora(compra + timedelta(days=DIAS_ATE_LIMITE_DE_ENVIO))
    itens = range(1, _quantidade_de_itens(i) + 1)
    linhas = [
        [
            pedido,
            str(item),
            f"p{(i + item) % N_PRODUTOS + 1}",
            f"s{(i + item) % N_LOJISTAS + 1}",
            limite,
            f"{preco:.2f}",
            f"{frete:.2f}",
        ]
        for item in itens
    ]
    return linhas, len(linhas) * (preco + frete)


def _avaliacao(i: int, pedido: str, compra: datetime) -> list[str]:
    review = REVIEW_REPETIDO if i in PEDIDOS_COM_REVIEW_REPETIDO else f"r{i:02d}"
    criada = _dia(compra + timedelta(days=DIAS_ATE_AVALIACAO))
    respondida = _data_hora(compra + timedelta(days=DIAS_ATE_RESPOSTA))
    return [review, pedido, str(i % N_NOTAS + 1), "", "", criada, respondida]


def _pedidos(tabelas: dict) -> None:
    for i in range(1, N_PEDIDOS + 1):
        pedido, compra = _codigo(i), _compra(i)
        itens, total = _itens(i, pedido, compra)
        tabelas["orders"].append(_pedido(i))
        tabelas["order_items"] += itens
        tabelas["order_payments"] += _pagamentos(pedido, i, total)
        if _status(i) == "delivered":
            tabelas["order_reviews"].append(_avaliacao(i, pedido, compra))


def gerar() -> dict[str, list[list[str]]]:
    tabelas: dict[str, list[list[str]]] = {nome: [] for nome in CABECALHOS}
    for parte in (_catalogo, _funil, _clientes, _pedidos):
        parte(tabelas)
    return tabelas


def escrever(destino: Path) -> list[Path]:
    destino.mkdir(parents=True, exist_ok=True)
    tabelas = gerar()
    for fonte in FONTES:
        with (destino / fonte.arquivo).open("w", newline="", encoding="utf-8") as f:
            csv.writer(f).writerows([CABECALHOS[fonte.tabela], *tabelas[fonte.tabela]])
    return [destino / fonte.arquivo for fonte in FONTES]
