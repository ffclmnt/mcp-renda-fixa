"""Lógica do dashboard: valida a entrada e chama calculos.py (única fonte da matemática)."""

import math
from datetime import date, datetime, timedelta, timezone

import calculos

FAIXA_CHOQUE_PP = {"LFT": 0.5}
FAIXA_CHOQUE_PADRAO_PP = 3.0
PASSOS_CURVA = 12  # pontos de cada lado do centro


def hoje_brasil() -> date:
    return datetime.now(timezone(timedelta(hours=-3))).date()


def faixa_choque(tipo: str) -> float:
    return FAIXA_CHOQUE_PP.get(tipo, FAIXA_CHOQUE_PADRAO_PP)


def _numero(p: dict, chave: str, minimo: float, maximo: float, obrigatorio=True, padrao=None):
    valor = p.get(chave)
    if valor is None or valor == "":
        if obrigatorio:
            raise ValueError(f"campo obrigatório: {chave}")
        return padrao
    if isinstance(valor, bool) or not isinstance(valor, (int, float)):
        raise ValueError(f"{chave} deve ser um número")
    if not math.isfinite(valor) or not minimo <= valor <= maximo:
        raise ValueError(f"{chave} fora do intervalo permitido ({minimo} a {maximo})")
    return float(valor)


def _data(p: dict, chave: str, obrigatorio=True, padrao=None) -> date:
    texto = p.get(chave)
    if not texto:
        if obrigatorio:
            raise ValueError(f"campo obrigatório: {chave}")
        return padrao
    try:
        return date.fromisoformat(str(texto))
    except ValueError:
        raise ValueError(f"{chave} deve estar no formato AAAA-MM-DD")


def calcular(p: dict) -> dict:
    """p: tipo, data_vencimento, taxa_base_aa, choque_pp, quantidade e opcionais
    taxa_compra_aa, vna, data_liquidacao. Taxas em DECIMAL."""
    if not isinstance(p, dict):
        raise ValueError("pedido inválido")
    tipo = str(p.get("tipo", "")).strip().upper().replace(" ", "-")
    if tipo not in calculos.TIPOS_TITULO:
        raise ValueError(f"tipo deve ser um de {', '.join(calculos.TIPOS_TITULO)}")
    vencimento = _data(p, "data_vencimento")
    liquidacao = _data(p, "data_liquidacao", obrigatorio=False, padrao=hoje_brasil())
    taxa_base = _numero(p, "taxa_base_aa", -0.5, 1.0)
    faixa = faixa_choque(tipo)
    choque = _numero(p, "choque_pp", -faixa, faixa, obrigatorio=False, padrao=0.0)
    quantidade = _numero(p, "quantidade", 1e-6, 1e9, obrigatorio=False, padrao=1.0)
    taxa_compra = _numero(p, "taxa_compra_aa", -0.5, 1.0, obrigatorio=False)
    vna = _numero(p, "vna", 0.01, 1e9, obrigatorio=False)

    taxa_sim = taxa_base + choque / 100
    comuns = dict(tipo=tipo, data_liquidacao=liquidacao, data_vencimento=vencimento, vna=vna)

    resultado = calculos.valor_de_mercado(
        taxa_mercado_aa=taxa_sim, quantidade=quantidade, taxa_compra_aa=taxa_compra, **comuns
    )
    valor_base = calculos.preco_titulo(taxa_aa=taxa_base, **comuns) * quantidade
    cronograma = calculos.cronograma_pagamentos(
        tipo, liquidacao, vencimento, vna=vna, quantidade=quantidade
    )

    passo = faixa / PASSOS_CURVA
    pontos = []
    for i in range(-PASSOS_CURVA, PASSOS_CURVA + 1):
        taxa_i = taxa_base + (i * passo) / 100
        if taxa_i <= -1:
            continue
        pontos.append(
            {
                "taxa_aa": taxa_i,
                "valor_total": calculos.preco_titulo(taxa_aa=taxa_i, **comuns) * quantidade,
            }
        )

    return {
        "tipo": tipo,
        "data_liquidacao": liquidacao.isoformat(),
        "data_vencimento": vencimento.isoformat(),
        "taxa_base_aa": taxa_base,
        "taxa_simulada_aa": taxa_sim,
        "quantidade": quantidade,
        "faixa_choque_pp": faixa,
        "valor_total_base": valor_base,
        "resultado": resultado,
        "cronograma": cronograma,
        "curva": pontos,
    }
