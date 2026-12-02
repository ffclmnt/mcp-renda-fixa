"""Acesso a dados públicos: Tesouro Transparente e Banco Central.

Separado em duas partes: funções que só interpretam texto (testáveis sem rede)
e funções que baixam o texto (usam a biblioteca padrão, com limite de tamanho).
"""

import csv
import io
import json
import os
import time
import urllib.parse
import urllib.request
from datetime import date, datetime

URL_TESOURO_CSV = (
    "https://www.tesourotransparente.gov.br/ckan/dataset/"
    "df56aa42-484a-4a59-8184-7676580c81e3/resource/"
    "796d2059-14e9-44e3-80c9-2d9e30b405c1/download/precotaxatesourodireto.csv"
)
URL_SGS = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.{serie}/dados/ultimos/{n}?formato=json"
URL_SGS_PERIODO = (
    "https://api.bcb.gov.br/dados/serie/bcdata.sgs.{serie}/dados"
    "?formato=json&dataInicial={inicio}&dataFinal={fim}"
)
URL_FOCUS = "https://olinda.bcb.gov.br/olinda/servico/Expectativas/versao/v1/odata/"

SERIE_SELIC_META = 432
SERIE_IPCA_MENSAL = 433
SERIE_IPCA_12M = 13522

LIMITE_BYTES = 150 * 1024 * 1024
TIMEOUT_SEGUNDOS = 60
VALIDADE_CACHE_SEGUNDOS = 3600

# nome no Tesouro Transparente -> tipo usado em calculos.py (None = sem cálculo ainda)
TIPO_CALCULADORA = {
    "Tesouro Prefixado": "LTN",
    "Tesouro Prefixado com Juros Semestrais": "NTN-F",
    "Tesouro IPCA+": "NTN-B-PRINCIPAL",
    "Tesouro IPCA+ com Juros Semestrais": "NTN-B",
    "Tesouro Selic": "LFT",
}


# ---------------------------------------------------------------------------
# Interpretação de texto (sem rede)
# ---------------------------------------------------------------------------

def _numero_br(texto: str):
    texto = (texto or "").strip()
    if not texto:
        return None
    return float(texto.replace(".", "").replace(",", "."))


def _data_br(texto: str) -> date:
    return datetime.strptime(texto.strip(), "%d/%m/%Y").date()


def interpretar_csv_tesouro(texto: str) -> list:
    """Lê o CSV do Tesouro Transparente (separador ';', decimal ',', data dd/mm/aaaa)."""
    leitor = csv.DictReader(io.StringIO(texto.lstrip("﻿")), delimiter=";")
    esperadas = {"Tipo Titulo", "Data Vencimento", "Data Base", "Taxa Compra Manha", "PU Compra Manha"}
    if not leitor.fieldnames or not esperadas.issubset(set(leitor.fieldnames)):
        raise ValueError("CSV do Tesouro com colunas diferentes do esperado")
    linhas = []
    for linha in leitor:
        try:
            linhas.append(
                {
                    "tipo_titulo": linha["Tipo Titulo"].strip(),
                    "vencimento": _data_br(linha["Data Vencimento"]),
                    "data_base": _data_br(linha["Data Base"]),
                    "taxa_compra_pct": _numero_br(linha["Taxa Compra Manha"]),
                    "taxa_venda_pct": _numero_br(linha.get("Taxa Venda Manha", "")),
                    "pu_compra": _numero_br(linha["PU Compra Manha"]),
                    "pu_venda": _numero_br(linha.get("PU Venda Manha", "")),
                    "pu_base": _numero_br(linha.get("PU Base Manha", "")),
                }
            )
        except (ValueError, KeyError, TypeError):
            continue  # linha malformada: ignora
    return linhas


def posicao_do_dia(linhas: list, ate: date | None = None) -> dict:
    """Linhas da data base mais recente (ou a mais recente até `ate`), uma por título."""
    candidatas = [l for l in linhas if ate is None or l["data_base"] <= ate]
    if not candidatas:
        raise ValueError("nenhuma data base disponível para o pedido")
    data_base = max(l["data_base"] for l in candidatas)
    titulos = []
    for l in sorted(
        (l for l in candidatas if l["data_base"] == data_base),
        key=lambda l: (l["tipo_titulo"], l["vencimento"]),
    ):
        if l["taxa_compra_pct"] is None or l["pu_compra"] is None:
            continue
        titulos.append(
            {
                "tipo_titulo": l["tipo_titulo"],
                "tipo_calculadora": TIPO_CALCULADORA.get(l["tipo_titulo"]),
                "vencimento": l["vencimento"].isoformat(),
                "taxa_compra_aa": round(l["taxa_compra_pct"] / 100, 6),
                "taxa_venda_aa": None if l["taxa_venda_pct"] is None else round(l["taxa_venda_pct"] / 100, 6),
                "pu_compra": l["pu_compra"],
                "pu_venda": l["pu_venda"],
            }
        )
    return {"data_base": data_base.isoformat(), "titulos": titulos}


def interpretar_sgs(texto: str) -> list:
    """Resposta do SGS: lista de {"data": "dd/mm/aaaa", "valor": "0.58"}."""
    itens = json.loads(texto)
    return [{"data": _data_br(i["data"]).isoformat(), "valor": float(i["valor"])} for i in itens]


def interpretar_focus(texto: str) -> list:
    """Resposta OData do Focus: {"value": [ ... ]}."""
    return json.loads(texto)["value"]


# ---------------------------------------------------------------------------
# Download (com rede)
# ---------------------------------------------------------------------------

def _baixar(url: str) -> str:
    pedido = urllib.request.Request(url, headers={"User-Agent": "mcp-renda-fixa/1.0"})
    with urllib.request.urlopen(pedido, timeout=TIMEOUT_SEGUNDOS) as resposta:
        dados = resposta.read(LIMITE_BYTES + 1)
    if len(dados) > LIMITE_BYTES:
        raise ValueError("resposta maior que o limite de segurança")
    return dados.decode("utf-8-sig", errors="replace")


_cache: dict = {}


def _baixar_com_cache(url: str) -> str:
    agora = time.monotonic()
    guardado = _cache.get(url)
    if guardado and agora - guardado[0] < VALIDADE_CACHE_SEGUNDOS:
        return guardado[1]
    texto = _baixar(url)
    _cache[url] = (agora, texto)
    return texto


def tesouro_do_dia(ate: date | None = None) -> dict:
    return posicao_do_dia(interpretar_csv_tesouro(_baixar_com_cache(URL_TESOURO_CSV)), ate)


def serie_sgs(serie: int, n: int = 1) -> list:
    if not 1 <= n <= 20:
        raise ValueError("n deve estar entre 1 e 20 (limite do Banco Central)")
    return interpretar_sgs(_baixar(URL_SGS.format(serie=int(serie), n=n)))


def serie_sgs_periodo(serie: int, inicio: date, fim: date) -> list:
    """Valores de uma série entre duas datas (o SGS limita a janela a 10 anos)."""
    if fim < inicio:
        raise ValueError("fim não pode ser anterior a inicio")
    if (fim - inicio).days > 3650:
        raise ValueError("janela máxima de 10 anos (limite do Banco Central)")
    url = URL_SGS_PERIODO.format(
        serie=int(serie), inicio=inicio.strftime("%d/%m/%Y"), fim=fim.strftime("%d/%m/%Y")
    )
    return interpretar_sgs(_baixar(url))


def expectativas_focus(indicador: str, n: int = 8) -> list:
    """Expectativas anuais do Boletim Focus (mais recentes primeiro)."""
    if not 1 <= n <= 100:
        raise ValueError("n deve estar entre 1 e 100")
    filtro = f"Indicador eq '{indicador}' and baseCalculo eq 0"
    consulta = urllib.parse.urlencode(
        {"$top": n, "$format": "json", "$filter": filtro, "$orderby": "Data desc"},
        quote_via=urllib.parse.quote,
    )
    return interpretar_focus(_baixar(URL_FOCUS + "ExpectativasMercadoAnuais?" + consulta))


# ---------------------------------------------------------------------------
# VNA (arquivo CSV baixado do site da ANBIMA)
# ---------------------------------------------------------------------------

LIMITE_ARQUIVO_VNA = 1024 * 1024
TIPOS_DO_VNA = {
    "NTN-B": ("NTN-B", "NTN-B-PRINCIPAL"),
    "LFT": ("LFT",),
}


def interpretar_vna_anbima(dados_brutos: bytes) -> dict:
    """Lê o CSV de VNA da ANBIMA (latin-1, separador ';', decimal ',').

    Devolve a data de referência e, por título (NTN-B, NTN-C, LFT), o VNA, o índice
    (IPCA/IGP-M em %, ou Selic ao ano para a LFT) e se é projeção (P) ou fechado (F).
    """
    texto = dados_brutos.decode("latin-1")
    data_ref = None
    inicio_tabela = None
    linhas = texto.splitlines()
    for i, linha in enumerate(linhas):
        if "ncia" in linha and ":" in linha and data_ref is None and linha.strip().startswith("Data"):
            data_ref = _data_br(linha.split(":", 1)[1])
        if linha.startswith("Titulo;"):
            inicio_tabela = i + 1
            break
    if data_ref is None or inicio_tabela is None:
        raise ValueError("arquivo de VNA da ANBIMA em formato diferente do esperado")

    titulos = {}
    for linha in linhas[inicio_tabela:]:
        campos = linha.strip().split(";")
        if len(campos) < 4 or not campos[0]:
            continue
        nome = campos[0].strip()
        try:
            item = {
                "vna": _numero_br(campos[2]),
                "indice_pct": _numero_br(campos[3]),
                "tipo_indice": (campos[4].strip() if len(campos) > 4 else "") or None,
                "valido_a_partir": _data_br(campos[5]).isoformat() if len(campos) > 5 and campos[5].strip() else None,
            }
        except ValueError:
            continue
        if item["vna"] is None or item["vna"] <= 0:
            continue
        titulos[nome] = item
    if not titulos:
        raise ValueError("nenhum VNA encontrado no arquivo")
    return {"data_referencia": data_ref, "titulos": titulos}


def vna_mais_recente(pasta: str) -> dict:
    """Lê os arquivos .csv da pasta e devolve o de data de referência mais recente."""
    if not os.path.isdir(pasta):
        raise ValueError(f"pasta de VNA não encontrada: {pasta}")
    melhor = None
    for nome in sorted(os.listdir(pasta)):
        if not nome.lower().endswith(".csv"):
            continue
        caminho = os.path.join(pasta, nome)
        if os.path.getsize(caminho) > LIMITE_ARQUIVO_VNA:
            continue
        try:
            with open(caminho, "rb") as f:
                lido = interpretar_vna_anbima(f.read())
        except ValueError:
            continue
        # mescla arquivos da mesma data (ex.: um só da LFT e outro da NTN-B)
        if melhor is None or lido["data_referencia"] > melhor["data_referencia"]:
            melhor = lido
        elif lido["data_referencia"] == melhor["data_referencia"]:
            melhor["titulos"].update(lido["titulos"])
    if melhor is None:
        raise ValueError("nenhum arquivo de VNA válido na pasta")
    return melhor
