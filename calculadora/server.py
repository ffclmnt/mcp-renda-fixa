from datetime import date, datetime, timedelta, timezone

from mcp.server.fastmcp import FastMCP

import calculos

mcp = FastMCP("calculadora-renda-fixa")


@mcp.tool()
def preco_unitario_prefixado(
    taxa_aa: float, dias_uteis: int, valor_face: float = 1000.0
) -> float:
    """Calcula o preço unitário (PU) de um título prefixado sem cupom, como o Tesouro Prefixado.

    taxa_aa: taxa efetiva ao ano em DECIMAL (12% = 0.12, não 12).
    dias_uteis: dias úteis até o vencimento (ano = 252 dias úteis).
    valor_face: valor pago no vencimento (padrão 1000).
    Retorna o valor presente do título em reais.
    """
    return round(calculos.calcular_pu(taxa_aa, dias_uteis, valor_face), 6)


@mcp.tool()
def marcacao_a_mercado(
    taxa_compra_aa: float,
    taxa_mercado_aa: float,
    dias_uteis_restantes: int,
    valor_face: float = 1000.0,
) -> dict:
    """Simula a marcação a mercado de um título prefixado sem cupom.

    Compara o preço na curva (taxa contratada na compra) com o preço de mercado
    (taxa de hoje), para os mesmos dias úteis restantes.
    As taxas entram em DECIMAL (12% = 0.12).
    Retorna pu_curva, pu_mercado, diferenca (R$ por título) e variacao_pct.
    Variação negativa = perda, porque a taxa de mercado subiu.
    É uma simulação para entender cenários, não uma recomendação de investimento.
    """
    resultado = calculos.marcacao_a_mercado(
        taxa_compra_aa, taxa_mercado_aa, dias_uteis_restantes, valor_face
    )
    return {chave: round(valor, 6) for chave, valor in resultado.items()}


@mcp.tool()
def dias_uteis_entre(data_inicio: str, data_fim: str) -> int:
    """Conta os dias úteis entre duas datas, com feriados nacionais (calendário ANBIMA).

    Datas no formato AAAA-MM-DD (exemplo: 2029-01-02).
    Convenção de renda fixa: o dia de data_inicio não conta, o de data_fim conta.
    Use o resultado como dias_uteis nas outras ferramentas.
    Não inclui feriados locais nem decretados de última hora.
    """
    try:
        inicio = date.fromisoformat(data_inicio)
        fim = date.fromisoformat(data_fim)
    except ValueError:
        raise ValueError("use o formato AAAA-MM-DD, por exemplo 2029-01-02")
    return calculos.dias_uteis_entre(inicio, fim)


def _hoje_brasil() -> date:
    """Data de hoje em Brasília (UTC-3, sem horário de verão)."""
    return datetime.now(timezone(timedelta(hours=-3))).date()


@mcp.tool()
def valor_de_mercado_hoje(
    tipo: str,
    data_vencimento: str,
    taxa_mercado_aa: float,
    vna: float | None = None,
    quantidade: float = 1.0,
    valor_face: float = 1000.0,
    data_liquidacao: str | None = None,
    taxa_compra_aa: float | None = None,
) -> dict:
    """Quanto um título do Tesouro vale hoje, pela taxa de mercado (marcação a mercado).

    tipo: LTN (Tesouro Prefixado), NTN-F (Prefixado com Juros Semestrais),
      NTN-B-PRINCIPAL (IPCA+), NTN-B (IPCA+ com Juros Semestrais) ou LFT (Selic).
    data_vencimento: AAAA-MM-DD.
    taxa_mercado_aa: taxa de mercado de hoje, ao ano, em DECIMAL (12% = 0.12). Nos IPCA+
      é a taxa real; na LFT é o ágio (+) ou deságio (-) sobre a Selic.
    vna: valor nominal atualizado de hoje. OBRIGATÓRIO para NTN-B, NTN-B-PRINCIPAL e LFT;
      ignorado em LTN e NTN-F.
    quantidade: quantos títulos a pessoa tem (aceita fração). Padrão 1.
    data_liquidacao: AAAA-MM-DD; se omitida, usa a data de hoje em Brasília.
    taxa_compra_aa: opcional. Se informada, compara com o valor na curva da compra e
      devolve ganho ou perda de marcação.
    Retorna pu_mercado (valor de 1 título), valor_total_mercado, dias úteis até o
    vencimento e duration. Simulação, não recomendação de investimento; sem os
    truncamentos oficiais da ANBIMA, pode diferir em centavos do Tesouro Direto.
    """
    try:
        liquidacao = date.fromisoformat(data_liquidacao) if data_liquidacao else _hoje_brasil()
        vencimento = date.fromisoformat(data_vencimento)
    except ValueError:
        raise ValueError("use o formato AAAA-MM-DD, por exemplo 2029-01-02")
    resultado = calculos.valor_de_mercado(
        tipo.strip().upper().replace(" ", "-"),
        liquidacao,
        vencimento,
        taxa_mercado_aa,
        vna,
        valor_face,
        quantidade,
        taxa_compra_aa,
    )
    resultado = {chave: round(valor, 6) for chave, valor in resultado.items()}
    resultado["data_liquidacao"] = liquidacao.isoformat()
    return resultado


@mcp.tool()
def cronograma_pagamentos(
    tipo: str,
    data_vencimento: str,
    vna: float | None = None,
    quantidade: float = 1.0,
    valor_face: float = 1000.0,
    data_liquidacao: str | None = None,
) -> dict:
    """Lista os pagamentos futuros de um título do Tesouro: data, tipo e valor.

    tipo: LTN, NTN-F, NTN-B-PRINCIPAL, NTN-B ou LFT.
    data_vencimento: AAAA-MM-DD.
    vna: obrigatório para NTN-B, NTN-B-PRINCIPAL e LFT (valor nominal atualizado de hoje).
    quantidade: quantos títulos a pessoa tem (aceita fração). Padrão 1.
    data_liquidacao: AAAA-MM-DD; se omitida, usa a data de hoje em Brasília.
    LTN e NTN-F: valores exatos, definidos na compra. NTN-B e LFT: valores em reais
    dependem do IPCA ou da Selic futuros, então aparecem com o VNA de hoje, sem a
    correção que ainda vai ocorrer (o campo observacao avisa). Valores brutos, antes
    de imposto de renda e taxa de custódia. Não é recomendação de investimento.
    """
    try:
        liquidacao = date.fromisoformat(data_liquidacao) if data_liquidacao else _hoje_brasil()
        vencimento = date.fromisoformat(data_vencimento)
    except ValueError:
        raise ValueError("use o formato AAAA-MM-DD, por exemplo 2029-01-02")
    resultado = calculos.cronograma_pagamentos(
        tipo.strip().upper().replace(" ", "-"),
        liquidacao,
        vencimento,
        vna,
        valor_face,
        quantidade,
    )
    resultado["pagamentos"] = [
        {chave: (round(valor, 6) if isinstance(valor, float) else valor) for chave, valor in p.items()}
        for p in resultado["pagamentos"]
    ]
    resultado["total_por_titulo"] = round(resultado["total_por_titulo"], 6)
    resultado["total_geral"] = round(resultado["total_geral"], 6)
    resultado["data_liquidacao"] = liquidacao.isoformat()
    return resultado


@mcp.tool()
def marcacao_a_mercado_titulo(
    tipo: str,
    data_liquidacao: str,
    data_vencimento: str,
    taxa_compra_aa: float,
    taxa_mercado_aa: float,
    vna: float | None = None,
    valor_face: float = 1000.0,
) -> dict:
    """Marcação a mercado de qualquer título do Tesouro, com cupons quando houver.

    tipo: LTN (Tesouro Prefixado), NTN-F (Prefixado com Juros Semestrais),
      NTN-B-PRINCIPAL (IPCA+), NTN-B (IPCA+ com Juros Semestrais) ou LFT (Selic).
    data_liquidacao: dia da simulação (hoje), AAAA-MM-DD.
    data_vencimento: vencimento do título, AAAA-MM-DD.
    taxa_compra_aa e taxa_mercado_aa: taxas efetivas ao ano em DECIMAL (12% = 0.12).
      Nos títulos IPCA+ é a taxa real (acima da inflação). Na LFT é o ágio (+) ou
      deságio (-) sobre a Selic, em decimal (0.10% = 0.001).
    vna: valor nominal atualizado na data. OBRIGATÓRIO para NTN-B, NTN-B-PRINCIPAL
      e LFT (vem do Tesouro Transparente ou da ANBIMA); ignorado em LTN e NTN-F.
    valor_face: valor de face da LTN e da NTN-F (padrão 1000).
    Retorna pu_curva, pu_mercado, diferenca (R$ por título), variacao_pct, a duration
    de Macaulay e a modificada, e variacao_estimada_duration_pct (estimativa só pela
    duration, para comparar com a variação exata).
    Simulação para entender cenários, não é recomendação de investimento. Não aplica
    os truncamentos oficiais da ANBIMA, então pode diferir em centavos do Tesouro Direto.
    """
    try:
        liquidacao = date.fromisoformat(data_liquidacao)
        vencimento = date.fromisoformat(data_vencimento)
    except ValueError:
        raise ValueError("use o formato AAAA-MM-DD, por exemplo 2029-01-02")
    resultado = calculos.marcacao_a_mercado_titulo(
        tipo.strip().upper().replace(" ", "-"),
        liquidacao,
        vencimento,
        taxa_compra_aa,
        taxa_mercado_aa,
        vna,
        valor_face,
    )
    return {chave: round(valor, 6) for chave, valor in resultado.items()}


if __name__ == "__main__":
    mcp.run()
