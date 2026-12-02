import json
import threading
import urllib.error
import urllib.request
from datetime import date
from http.server import ThreadingHTTPServer

import pytest

import dashboard
import dashboard_logic as dl

BASE = {
    "tipo": "LTN",
    "data_vencimento": "2029-01-01",
    "taxa_base_aa": 0.13,
    "quantidade": 5,
    "data_liquidacao": "2026-12-01",
}


def test_calcular_ltn_bate_com_valores_de_referencia():
    r = dl.calcular(dict(BASE, taxa_compra_aa=0.12))
    assert r["resultado"]["pu_mercado"] == pytest.approx(776.716309, abs=1e-5)
    assert r["resultado"]["valor_total_mercado"] == pytest.approx(5 * 776.716309, abs=1e-4)
    assert r["resultado"]["ganho_perda_marcacao"] == pytest.approx(5 * (776.716309 - 791.122418), abs=1e-3)
    assert r["valor_total_base"] == pytest.approx(r["resultado"]["valor_total_mercado"])


def test_choque_positivo_reduz_o_valor_e_a_curva_e_decrescente():
    r0 = dl.calcular(BASE)
    r1 = dl.calcular(dict(BASE, choque_pp=1.0))
    assert r1["resultado"]["valor_total_mercado"] < r0["resultado"]["valor_total_mercado"]
    assert r1["taxa_simulada_aa"] == pytest.approx(0.14)
    assert r1["valor_total_base"] == pytest.approx(r0["valor_total_base"])
    v = [p["valor_total"] for p in r0["curva"]]
    assert v == sorted(v, reverse=True) and len(v) == 25


def test_ntnb_exige_vna_e_lft_tem_faixa_menor():
    with pytest.raises(ValueError):
        dl.calcular(dict(BASE, tipo="NTN-B", data_vencimento="2035-05-15"))
    r = dl.calcular(dict(BASE, tipo="NTN-B", data_vencimento="2035-05-15", vna=4780.301295, taxa_base_aa=0.0753))
    assert r["resultado"]["pu_mercado"] == pytest.approx(4367.9, abs=1.0)
    assert dl.faixa_choque("LFT") == 0.5
    with pytest.raises(ValueError):
        dl.calcular(dict(BASE, tipo="LFT", data_vencimento="2029-03-01", vna=20000, taxa_base_aa=0.0005, choque_pp=2))


@pytest.mark.parametrize(
    "mudanca",
    [
        {"tipo": "CRA"},
        {"data_vencimento": "2029-13-01"},
        {"data_vencimento": ""},
        {"taxa_base_aa": "abc"},
        {"taxa_base_aa": 5},
        {"taxa_base_aa": float("nan")},
        {"taxa_base_aa": True},
        {"quantidade": 0},
        {"quantidade": -3},
        {"choque_pp": 10},
        {"data_vencimento": "2026-11-01"},
    ],
)
def test_entradas_invalidas_sao_recusadas(mudanca):
    with pytest.raises(ValueError):
        dl.calcular(dict(BASE, **mudanca))


def test_pedido_que_nao_e_objeto_e_recusado():
    with pytest.raises(ValueError):
        dl.calcular([1, 2])


@pytest.fixture(scope="module")
def servidor():
    dashboard.PORTA = 18080
    s = ThreadingHTTPServer(("127.0.0.1", 18080), dashboard.Manipulador)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield "http://127.0.0.1:18080"
    s.shutdown()


def _pedido(url, corpo=None, cabecalhos=None, metodo=None):
    req = urllib.request.Request(url, data=corpo, headers=cabecalhos or {}, method=metodo)
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, r.read(), dict(r.headers)
    except urllib.error.HTTPError as e:
        return e.code, e.read(), dict(e.headers)


def test_paginas_estaticas_e_cabecalhos_de_seguranca(servidor):
    for caminho in ("/", "/app.js", "/estilo.css"):
        codigo, corpo, h = _pedido(servidor + caminho)
        assert codigo == 200 and corpo
    assert "frame-ancestors 'none'" in h["Content-Security-Policy"]
    assert h["X-Content-Type-Options"] == "nosniff"


def test_post_calcular_funciona_e_erro_vira_400(servidor):
    j = {"Content-Type": "application/json"}
    codigo, corpo, _ = _pedido(servidor + "/api/calcular", json.dumps(BASE).encode(), j)
    assert codigo == 200 and json.loads(corpo)["resultado"]["pu_mercado"] > 0
    codigo, corpo, _ = _pedido(servidor + "/api/calcular", json.dumps(dict(BASE, tipo="X")).encode(), j)
    assert codigo == 400 and "tipo" in json.loads(corpo)["erro"]
    codigo, _, _ = _pedido(servidor + "/api/calcular", b"{nao e json", j)
    assert codigo == 400


def test_recusa_host_estranho_origem_estranha_e_corpo_gigante(servidor):
    codigo, _, _ = _pedido(servidor + "/", cabecalhos={"Host": "evil.example.com"})
    assert codigo == 403
    j = {"Content-Type": "application/json"}
    codigo, _, _ = _pedido(servidor + "/api/calcular", b"{}", dict(j, Origin="http://evil.example.com"))
    assert codigo == 403
    codigo, _, _ = _pedido(servidor + "/api/calcular", b"x" * 20000, j)
    assert codigo == 413
    codigo, _, _ = _pedido(servidor + "/api/calcular", b"{}", {"Content-Type": "text/plain"})
    assert codigo == 415
    codigo, _, _ = _pedido(servidor + "/../dashboard.py")
    assert codigo == 404


def test_api_dados_nao_cai_se_as_fontes_falharem(servidor, monkeypatch):
    def falha(*a, **k):
        raise OSError("sem rede")
    monkeypatch.setattr(dashboard.dados, "tesouro_do_dia", falha)
    monkeypatch.setattr(dashboard, "PASTA_VNA", "/nao/existe")
    codigo, corpo, _ = _pedido(servidor + "/api/dados")
    d = json.loads(corpo)
    assert codigo == 200 and d["tesouro"] is None and "sem rede" in d["erro_tesouro"] and d["erro_vna"]
