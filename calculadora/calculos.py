"""Cálculos de renda fixa. Funções puras: sem rede, sem arquivos, sem estado."""

import calendar
from datetime import date, timedelta
from functools import lru_cache

DIAS_UTEIS_ANO = 252
MAX_ANOS_INTERVALO = 50


def calcular_pu(taxa_aa: float, dias_uteis: int, valor_face: float = 1000.0) -> float:
    """Preço unitário (valor presente) de um título prefixado.

    taxa_aa: taxa efetiva ao ano, em decimal (12% = 0.12).
    dias_uteis: dias úteis até o vencimento.
    valor_face: valor pago no vencimento.
    """
    if taxa_aa <= -1:
        raise ValueError("taxa_aa deve ser maior que -1 (-100%)")
    if dias_uteis < 0:
        raise ValueError("dias_uteis não pode ser negativo")
    if valor_face <= 0:
        raise ValueError("valor_face deve ser positivo")

    return valor_face / (1 + taxa_aa) ** (dias_uteis / DIAS_UTEIS_ANO)


def marcacao_a_mercado(
    taxa_compra_aa: float,
    taxa_mercado_aa: float,
    dias_uteis_restantes: int,
    valor_face: float = 1000.0,
) -> dict:
    """Compara o preço na curva (taxa contratada) com o preço de mercado (taxa de hoje).

    Ambos usam os mesmos dias úteis restantes até o vencimento.
    Retorna o PU nas duas taxas, a diferença em reais por título e a variação em %.
    Variação negativa = perda de marcação (taxa de mercado subiu).
    """
    pu_curva = calcular_pu(taxa_compra_aa, dias_uteis_restantes, valor_face)
    pu_mercado = calcular_pu(taxa_mercado_aa, dias_uteis_restantes, valor_face)
    diferenca = pu_mercado - pu_curva

    return {
        "pu_curva": pu_curva,
        "pu_mercado": pu_mercado,
        "diferenca": diferenca,
        "variacao_pct": diferenca / pu_curva * 100,
    }


def _pascoa(ano: int) -> date:
    """Domingo de Páscoa (algoritmo gregoriano anônimo)."""
    a = ano % 19
    b, c = divmod(ano, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    mes, dia = divmod(h + l - 7 * m + 114, 31)
    return date(ano, mes, dia + 1)


@lru_cache(maxsize=None)
def feriados_nacionais(ano: int) -> frozenset[date]:
    """Feriados nacionais que não têm pregão, conforme o calendário ANBIMA.

    Inclui Carnaval (segunda e terça), Sexta-feira Santa e Corpus Christi.
    A Consciência Negra (20/11) entra a partir de 2024, quando virou feriado nacional.
    Feriados locais e decretados de última hora não estão incluídos.
    """
    pascoa = _pascoa(ano)
    feriados = {
        date(ano, 1, 1),                      # Confraternização Universal
        pascoa - timedelta(days=48),          # Carnaval (segunda)
        pascoa - timedelta(days=47),          # Carnaval (terça)
        pascoa - timedelta(days=2),           # Sexta-feira Santa
        date(ano, 4, 21),                     # Tiradentes
        date(ano, 5, 1),                      # Dia do Trabalho
        pascoa + timedelta(days=60),          # Corpus Christi
        date(ano, 9, 7),                      # Independência
        date(ano, 10, 12),                    # Nossa Senhora Aparecida
        date(ano, 11, 2),                     # Finados
        date(ano, 11, 15),                    # Proclamação da República
        date(ano, 12, 25),                    # Natal
    }
    if ano >= 2024:
        feriados.add(date(ano, 11, 20))       # Consciência Negra
    return frozenset(feriados)


def eh_dia_util(dia: date) -> bool:
    """Segunda a sexta que não seja feriado nacional."""
    return dia.weekday() < 5 and dia not in feriados_nacionais(dia.year)


def dias_uteis_entre(data_inicio: date, data_fim: date) -> int:
    """Conta os dias úteis depois de data_inicio, até data_fim inclusive.

    É a convenção usada em renda fixa: o dia da compra não conta, o do vencimento conta.
    """
    if data_fim < data_inicio:
        raise ValueError("data_fim não pode ser anterior a data_inicio")
    if (data_fim - data_inicio).days > MAX_ANOS_INTERVALO * 366:
        raise ValueError(f"intervalo máximo de {MAX_ANOS_INTERVALO} anos")

    total = 0
    dia = data_inicio + timedelta(days=1)
    while dia <= data_fim:
        if eh_dia_util(dia):
            total += 1
        dia += timedelta(days=1)
    return total


# ---------------------------------------------------------------------------
# Títulos do Tesouro por fluxo de caixa
# ---------------------------------------------------------------------------

TIPOS_TITULO = ("LTN", "NTN-F", "NTN-B-PRINCIPAL", "NTN-B", "LFT")
CUPOM_ANUAL = {"NTN-F": 0.10, "NTN-B": 0.06}
TIPOS_COM_VNA = ("NTN-B-PRINCIPAL", "NTN-B", "LFT")


def _cupom_semestral(cupom_anual: float) -> float:
    """Cupom semestral equivalente a um cupom anual (juros compostos)."""
    return (1 + cupom_anual) ** 0.5 - 1


def _meses_antes(dia: date, meses: int) -> date:
    indice = dia.year * 12 + (dia.month - 1) - meses
    ano, mes0 = divmod(indice, 12)
    mes = mes0 + 1
    return date(ano, mes, min(dia.day, calendar.monthrange(ano, mes)[1]))


def _proximo_dia_util(dia: date) -> date:
    while not eh_dia_util(dia):
        dia += timedelta(days=1)
    return dia


def _fluxos_unitarios(tipo: str, data_liquidacao: date, data_vencimento: date) -> list:
    """Pagamentos futuros por unidade da base: lista de (data de pagamento, fração).

    Sem cupom (LTN, NTN-B Principal, LFT): um pagamento de 1,0 no vencimento.
    Com cupom (NTN-F, NTN-B): cupom semestral em cada data, contada de trás para a
    frente a partir do vencimento; no vencimento paga cupom + principal.
    Pagamento em dia não útil vai para o próximo dia útil.
    """
    if tipo not in CUPOM_ANUAL:
        return [(_proximo_dia_util(data_vencimento), 1.0)]

    cupom = _cupom_semestral(CUPOM_ANUAL[tipo])
    datas = []
    n = 0
    while True:
        data = _meses_antes(data_vencimento, 6 * n)
        if data <= data_liquidacao:
            break
        datas.append(data)
        n += 1
    datas.reverse()
    fluxos = [(_proximo_dia_util(d), cupom) for d in datas]
    ultima_data, ultimo_valor = fluxos[-1]
    fluxos[-1] = (ultima_data, ultimo_valor + 1.0)
    return fluxos


def _dias_uteis_por_data(data_liquidacao: date, datas: list) -> list:
    """Dias úteis de data_liquidacao (exclusive) até cada data, numa única passada."""
    alvo = max(datas)
    contagem = {}
    total = 0
    dia = data_liquidacao + timedelta(days=1)
    while dia <= alvo:
        if eh_dia_util(dia):
            total += 1
        contagem[dia] = total
        dia += timedelta(days=1)
    return [contagem[d] for d in datas]


def _validar_titulo(tipo, data_liquidacao, data_vencimento, vna, valor_face):
    if tipo not in TIPOS_TITULO:
        raise ValueError(f"tipo deve ser um de {', '.join(TIPOS_TITULO)}")
    if data_vencimento <= data_liquidacao:
        raise ValueError("data_vencimento deve ser posterior a data_liquidacao")
    if (data_vencimento - data_liquidacao).days > MAX_ANOS_INTERVALO * 366:
        raise ValueError(f"prazo máximo de {MAX_ANOS_INTERVALO} anos")
    if tipo in TIPOS_COM_VNA:
        if vna is None or vna <= 0:
            raise ValueError(f"{tipo} exige vna positivo (valor nominal atualizado)")
    elif valor_face <= 0:
        raise ValueError("valor_face deve ser positivo")


def _base(tipo: str, vna, valor_face: float) -> float:
    return vna if tipo in TIPOS_COM_VNA else valor_face


def preco_titulo(
    tipo: str,
    data_liquidacao: date,
    data_vencimento: date,
    taxa_aa: float,
    vna: float | None = None,
    valor_face: float = 1000.0,
) -> float:
    """Preço (PU) de um título do Tesouro: soma dos pagamentos futuros descontados.

    Cada pagamento é descontado por (1 + taxa) ** (dias úteis / 252).
    Para a LFT, taxa_aa é o ágio (+) ou deságio (-) anual sobre a Selic.
    Sem truncamentos oficiais da ANBIMA: pode diferir em centavos do Tesouro Direto.
    """
    _validar_titulo(tipo, data_liquidacao, data_vencimento, vna, valor_face)
    if taxa_aa <= -1:
        raise ValueError("taxa_aa deve ser maior que -1 (-100%)")

    fluxos = _fluxos_unitarios(tipo, data_liquidacao, data_vencimento)
    dus = _dias_uteis_por_data(data_liquidacao, [d for d, _ in fluxos])
    base = _base(tipo, vna, valor_face)
    return sum(
        base * fracao / (1 + taxa_aa) ** (du / DIAS_UTEIS_ANO)
        for (_, fracao), du in zip(fluxos, dus)
    )


def duration_titulo(
    tipo: str,
    data_liquidacao: date,
    data_vencimento: date,
    taxa_aa: float,
    vna: float | None = None,
    valor_face: float = 1000.0,
) -> dict:
    """Duration de Macaulay (anos de 252 dias úteis) e duration modificada."""
    _validar_titulo(tipo, data_liquidacao, data_vencimento, vna, valor_face)
    if taxa_aa <= -1:
        raise ValueError("taxa_aa deve ser maior que -1 (-100%)")

    fluxos = _fluxos_unitarios(tipo, data_liquidacao, data_vencimento)
    dus = _dias_uteis_por_data(data_liquidacao, [d for d, _ in fluxos])
    valores_presentes = [
        fracao / (1 + taxa_aa) ** (du / DIAS_UTEIS_ANO)
        for (_, fracao), du in zip(fluxos, dus)
    ]
    total = sum(valores_presentes)
    macaulay = sum(vp * du / DIAS_UTEIS_ANO for vp, du in zip(valores_presentes, dus)) / total
    return {"macaulay_anos": macaulay, "modificada": macaulay / (1 + taxa_aa)}


def marcacao_a_mercado_titulo(
    tipo: str,
    data_liquidacao: date,
    data_vencimento: date,
    taxa_compra_aa: float,
    taxa_mercado_aa: float,
    vna: float | None = None,
    valor_face: float = 1000.0,
) -> dict:
    """Marcação a mercado de qualquer título do Tesouro (LTN, NTN-F, NTN-B, NTN-B Principal, LFT).

    Preço na curva (taxa contratada) contra preço de mercado (taxa de hoje), com os mesmos
    pagamentos futuros. Devolve também a duration e a variação estimada só pela duration,
    para comparar com a variação exata.
    """
    pu_curva = preco_titulo(tipo, data_liquidacao, data_vencimento, taxa_compra_aa, vna, valor_face)
    pu_mercado = preco_titulo(tipo, data_liquidacao, data_vencimento, taxa_mercado_aa, vna, valor_face)
    duration = duration_titulo(tipo, data_liquidacao, data_vencimento, taxa_compra_aa, vna, valor_face)
    diferenca = pu_mercado - pu_curva

    return {
        "pu_curva": pu_curva,
        "pu_mercado": pu_mercado,
        "diferenca": diferenca,
        "variacao_pct": diferenca / pu_curva * 100,
        "duration_macaulay_anos": duration["macaulay_anos"],
        "duration_modificada": duration["modificada"],
        "variacao_estimada_duration_pct": -duration["modificada"] * (taxa_mercado_aa - taxa_compra_aa) * 100,
    }


def valor_de_mercado(
    tipo: str,
    data_liquidacao: date,
    data_vencimento: date,
    taxa_mercado_aa: float,
    vna: float | None = None,
    valor_face: float = 1000.0,
    quantidade: float = 1.0,
    taxa_compra_aa: float | None = None,
) -> dict:
    """Quanto o título vale na data de liquidação, pela taxa de mercado.

    quantidade: quantos títulos você tem (aceita fração, como no Tesouro Direto).
    taxa_compra_aa: opcional; se informada, compara com o valor na curva da compra.
    """
    if quantidade <= 0:
        raise ValueError("quantidade deve ser positiva")

    pu = preco_titulo(tipo, data_liquidacao, data_vencimento, taxa_mercado_aa, vna, valor_face)
    duration = duration_titulo(tipo, data_liquidacao, data_vencimento, taxa_mercado_aa, vna, valor_face)
    resultado = {
        "pu_mercado": pu,
        "valor_total_mercado": pu * quantidade,
        "dias_uteis_ate_vencimento": dias_uteis_entre(data_liquidacao, _proximo_dia_util(data_vencimento)),
        "duration_macaulay_anos": duration["macaulay_anos"],
        "duration_modificada": duration["modificada"],
    }
    if taxa_compra_aa is not None:
        pu_curva = preco_titulo(tipo, data_liquidacao, data_vencimento, taxa_compra_aa, vna, valor_face)
        resultado["pu_curva"] = pu_curva
        resultado["valor_total_curva"] = pu_curva * quantidade
        resultado["ganho_perda_marcacao"] = (pu - pu_curva) * quantidade
        resultado["variacao_pct"] = (pu - pu_curva) / pu_curva * 100
    return resultado


def cronograma_pagamentos(
    tipo: str,
    data_liquidacao: date,
    data_vencimento: date,
    vna: float | None = None,
    valor_face: float = 1000.0,
    quantidade: float = 1.0,
) -> dict:
    """Pagamentos futuros do título: data, tipo (cupom ou vencimento) e valor.

    LTN e NTN-F: valores exatos em reais, definidos na compra.
    NTN-B, NTN-B Principal e LFT: o valor em reais depende do IPCA ou da Selic futuros;
    aqui aparece calculado com o VNA informado (de hoje), sem a correção que ainda vai ocorrer.
    Valores brutos: sem imposto de renda nem taxa de custódia.
    """
    _validar_titulo(tipo, data_liquidacao, data_vencimento, vna, valor_face)
    if quantidade <= 0:
        raise ValueError("quantidade deve ser positiva")

    fluxos = _fluxos_unitarios(tipo, data_liquidacao, data_vencimento)
    base = _base(tipo, vna, valor_face)
    pagamentos = []
    for indice, (data, fracao) in enumerate(fluxos):
        ultimo = indice == len(fluxos) - 1
        por_titulo = base * fracao
        pagamentos.append(
            {
                "data_pagamento": data.isoformat(),
                "tipo": "vencimento" if ultimo else "cupom",
                "valor_por_titulo": por_titulo,
                "valor_total": por_titulo * quantidade,
            }
        )

    if tipo in TIPOS_COM_VNA:
        observacao = (
            "Valores em reais calculados com o VNA informado, sem a correção futura "
            "pelo IPCA ou pela Selic: o valor real recebido tende a ser maior. "
            "Valores brutos, antes de imposto de renda e taxa de custódia."
        )
    else:
        observacao = (
            "Valores definidos na compra (taxa prefixada). "
            "Brutos, antes de imposto de renda e taxa de custódia."
        )
    return {
        "pagamentos": pagamentos,
        "total_por_titulo": sum(p["valor_por_titulo"] for p in pagamentos),
        "total_geral": sum(p["valor_total"] for p in pagamentos),
        "observacao": observacao,
    }
