import os
from datetime import date, datetime, timedelta, timezone

from mcp.server.fastmcp import FastMCP

import dados

mcp = FastMCP("dados-renda-fixa")

PASTA_VNA = os.environ.get("PASTA_VNA", "/vna")

INDICADORES_FOCUS = ("IPCA", "Selic", "PIB Total", "Câmbio", "IGP-M")


@mcp.tool()
def taxas_tesouro_do_dia(data_maxima: str | None = None, tipo_titulo: str | None = None) -> dict:
    """Taxas e preços dos títulos do Tesouro Direto na data base mais recente.

    Fonte: Tesouro Transparente (taxas e preços de referência, série diária).
    data_maxima: AAAA-MM-DD opcional; devolve a última data base até esse dia.
    tipo_titulo: filtro opcional. Aceita parte do nome ("IPCA", "Selic", "Prefixado") ou o tipo
      da calculadora exato ("LTN", "NTN-F", "NTN-B", "NTN-B-PRINCIPAL", "LFT").
    Cada título traz taxa_compra_aa e taxa_venda_aa em DECIMAL (12% = 0.12), pu_compra,
    pu_venda e tipo_calculadora (LTN, NTN-F, NTN-B-PRINCIPAL, NTN-B ou LFT), que é o
    tipo para usar na calculadora. Na Selic, a taxa é o ágio/deságio sobre a Selic.
    São valores de referência (podem não ser as taxas de balcão do momento) e este
    conjunto de dados NÃO traz o VNA, necessário para IPCA+ e Selic.
    """
    try:
        ate = date.fromisoformat(data_maxima) if data_maxima else None
    except ValueError:
        raise ValueError("use o formato AAAA-MM-DD, por exemplo 2026-12-01")
    resultado = dados.tesouro_do_dia(ate)
    if tipo_titulo:
        termo = tipo_titulo.strip().lower()
        resultado["titulos"] = [
            t
            for t in resultado["titulos"]
            if termo in t["tipo_titulo"].lower() or termo == (t["tipo_calculadora"] or "").lower()
        ]
    resultado["fonte"] = "Tesouro Transparente (preços e taxas de referência do Tesouro Direto)"
    return resultado


def _hoje_brasil() -> date:
    return datetime.now(timezone(timedelta(hours=-3))).date()


def _vigente(serie: int, hoje: date, janela_dias: int) -> dict:
    """Último registro com data até hoje, pedindo ao Banco Central só uma janela até hoje.

    A série da Selic meta é diária e já vem preenchida até a próxima reunião do Copom,
    então pedir "os últimos N" devolveria datas futuras. Por isso a janela termina hoje.
    """
    registros = dados.serie_sgs_periodo(serie, hoje - timedelta(days=janela_dias), hoje)
    registros = [r for r in registros if date.fromisoformat(r["data"]) <= hoje]
    if not registros:
        raise ValueError(f"série {serie} sem registro nos últimos {janela_dias} dias")
    return registros[-1]


@mcp.tool()
def indicadores_bcb() -> dict:
    """Últimos valores de Selic meta, IPCA mensal e IPCA acumulado em 12 meses (SGS do Banco Central).

    Valores em PERCENTUAL (14.5 = 14,5%). Cada item traz a data e o valor vigente até hoje.
    A data do IPCA é o mês de referência (dia 1).
    """
    hoje = _hoje_brasil()
    return {
        "selic_meta_aa_pct": _vigente(dados.SERIE_SELIC_META, hoje, 45),
        "ipca_mensal_pct": _vigente(dados.SERIE_IPCA_MENSAL, hoje, 150),
        "ipca_12_meses_pct": _vigente(dados.SERIE_IPCA_12M, hoje, 150),
        "fonte": "Banco Central do Brasil, SGS (séries 432, 433 e 13522)",
    }


@mcp.tool()
def vna_anbima() -> dict:
    """VNA (valor nominal atualizado) da NTN-B e da LFT, lido do arquivo CSV da ANBIMA.

    O arquivo é baixado por você em anbima.com.br/informacoes/vna e salvo na pasta de VNA.
    Devolve a data de referência do arquivo mais recente e, para cada título, o vna em
    reais, o índice, se é projeção (P) ou fechado (F), e o tipo_calculadora a usar:
    o VNA da NTN-B vale para NTN-B e NTN-B-PRINCIPAL; o da LFT, para LFT.
    O VNA da NTN-B é uma projeção que muda a cada dia: confira dias_de_defasagem e use
    o arquivo do dia. Se o arquivo for antigo, o valor calculado será impreciso.
    """
    lido = dados.vna_mais_recente(PASTA_VNA)
    ref = date.fromisoformat(lido["data_referencia"].isoformat())
    resultado = {}
    for nome, item in lido["titulos"].items():
        resultado[nome] = dict(item, tipo_calculadora=list(dados.TIPOS_DO_VNA.get(nome, ())))
    return {
        "data_referencia": ref.isoformat(),
        "dias_de_defasagem": (_hoje_brasil() - ref).days,
        "titulos": resultado,
        "fonte": "ANBIMA, Valor Nominal Atualizado (arquivo CSV)",
    }


@mcp.tool()
def expectativas_focus(indicador: str = "IPCA", quantidade: int = 8) -> dict:
    """Expectativas anuais do Boletim Focus (mediana do mercado), as mais recentes primeiro.

    indicador: IPCA, Selic, PIB Total, Câmbio ou IGP-M.
    quantidade: quantos registros devolver (1 a 100).
    Cada registro traz Data (da pesquisa), DataReferencia (o ano esperado), Mediana,
    Media, Minimo, Maximo. Valores de IPCA e Selic em percentual.
    É expectativa de mercado, não previsão garantida: use como premissa de cenário.
    """
    if indicador not in INDICADORES_FOCUS:
        raise ValueError(f"indicador deve ser um de {', '.join(INDICADORES_FOCUS)}")
    registros = dados.expectativas_focus(indicador, quantidade)
    return {
        "indicador": indicador,
        "registros": registros,
        "fonte": "Banco Central do Brasil, Expectativas de Mercado (Focus)",
    }


if __name__ == "__main__":
    mcp.run()
