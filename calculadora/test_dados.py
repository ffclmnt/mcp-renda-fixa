from datetime import date

import pytest

import dados

CSV = (
    "Tipo Titulo;Data Vencimento;Data Base;Taxa Compra Manha;Taxa Venda Manha;"
    "PU Compra Manha;PU Venda Manha;PU Base Manha\n"
    "Tesouro Selic;01/03/2029;09/10/2026;0,05;0,06;20046,46;20031,46;20031,46\n"
    "Tesouro Prefixado;01/01/2031;05/10/2026;12,87;12,99;601,23;598,26;598,26\n"
    "Tesouro Prefixado;01/01/2031;09/10/2026;12,50;12,62;610,00;607,00;607,00\n"
    "Tesouro Prefixado com Juros Semestrais;01/01/2031;09/10/2026;14,11;14,23;906,43;902,73;902,73\n"
    "Tesouro IPCA+;15/05/2035;09/10/2026;;;;;\n"
    "Tesouro Educa+;15/12/2040;09/10/2026;7,10;7,20;1500,00;1490,00;1490,00\n"
    "linha;quebrada\n"
)


def test_interpreta_numeros_e_datas_brasileiros():
    linhas = dados.interpretar_csv_tesouro(CSV)
    selic = linhas[0]
    assert selic["data_base"] == date(2026, 10, 9)
    assert selic["pu_compra"] == pytest.approx(20046.46)
    assert selic["taxa_compra_pct"] == pytest.approx(0.05)


def test_milhar_com_ponto_e_decimal_com_virgula():
    assert dados._numero_br("1.234,56") == pytest.approx(1234.56)


def test_posicao_do_dia_usa_a_data_base_mais_recente_e_converte_taxa():
    p = dados.posicao_do_dia(dados.interpretar_csv_tesouro(CSV))
    assert p["data_base"] == "2026-10-09"
    ltn = next(t for t in p["titulos"] if t["tipo_calculadora"] == "LTN")
    assert ltn["taxa_compra_aa"] == pytest.approx(0.125)  # 12,50% -> 0.125
    assert ltn["pu_compra"] == pytest.approx(610.0)


def test_posicao_ignora_titulo_sem_taxa_e_marca_tipo_sem_calculo():
    p = dados.posicao_do_dia(dados.interpretar_csv_tesouro(CSV))
    assert all(t["tipo_titulo"] != "Tesouro IPCA+" for t in p["titulos"])
    educa = next(t for t in p["titulos"] if t["tipo_titulo"] == "Tesouro Educa+")
    assert educa["tipo_calculadora"] is None


def test_posicao_ate_uma_data_anterior():
    p = dados.posicao_do_dia(dados.interpretar_csv_tesouro(CSV), ate=date(2026, 10, 6))
    assert p["data_base"] == "2026-10-05"
    assert len(p["titulos"]) == 1


def test_posicao_sem_dados_e_recusada():
    with pytest.raises(ValueError):
        dados.posicao_do_dia(dados.interpretar_csv_tesouro(CSV), ate=date(2000, 1, 1))


def test_csv_com_colunas_erradas_e_recusado():
    with pytest.raises(ValueError):
        dados.interpretar_csv_tesouro("a;b;c\n1;2;3\n")


def test_interpretar_sgs():
    r = dados.interpretar_sgs('[{"data":"01/07/2026","valor":"0.07"}]')
    assert r == [{"data": "2026-07-01", "valor": 0.07}]


def test_interpretar_focus():
    assert dados.interpretar_focus('{"value":[{"Mediana":4.1}]}') == [{"Mediana": 4.1}]


def test_limites_das_consultas():
    with pytest.raises(ValueError):
        dados.serie_sgs(432, 21)
    with pytest.raises(ValueError):
        dados.expectativas_focus("IPCA", 0)


def test_serie_sgs_periodo_monta_a_url_e_valida_a_janela(monkeypatch):
    pedidos = []
    monkeypatch.setattr(dados, "_baixar", lambda url: pedidos.append(url) or '[{"data":"29/10/2026","valor":"14.00"}]')
    r = dados.serie_sgs_periodo(432, date(2026, 10, 17), date(2026, 12, 1))
    assert r == [{"data": "2026-10-29", "valor": 14.0}]
    assert "dataInicial=17/10/2026" in pedidos[0] and "dataFinal=01/12/2026" in pedidos[0]
    with pytest.raises(ValueError):
        dados.serie_sgs_periodo(432, date(2000, 1, 1), date(2026, 12, 1))
    with pytest.raises(ValueError):
        dados.serie_sgs_periodo(432, date(2026, 12, 2), date(2026, 12, 1))


ARQUIVO_VNA = (
    "ANBIMA - Associa\xe7\xe3o Brasileira das Entidades dos Mercados Financeiro e de Capitais\r\n"
    "VNA ANDIMA\r\nFonte: ANBIMA\r\n"
    "Observa\xe7\xe3o: (F) \xcdndice Fechado , (P) Proje\xe7\xe3o do Comit\xea\r\n"
    "Data de Refer\xeancia :  30/11/2026\r\n\r\n"
    "Titulo;C\xf3digo Selic;VNA;\xcdndice;Ref;V\xe1lido a partir de\r\n"
    "NTN-B;760199;4.780,301295;0,34;P;27/11/2026\r\n"
    "NTN-C;770100;6.849,393519;1,24;F;27/11/2026\r\n"
    "LFT;210100;20.396,878073;13,65\r\n"
).encode("latin-1")


def test_vna_anbima_le_latin1_virgula_e_ponto_de_milhar():
    r = dados.interpretar_vna_anbima(ARQUIVO_VNA)
    assert r["data_referencia"] == date(2026, 11, 30)
    assert r["titulos"]["NTN-B"]["vna"] == pytest.approx(4780.301295)
    assert r["titulos"]["NTN-B"]["tipo_indice"] == "P"
    assert r["titulos"]["NTN-B"]["valido_a_partir"] == "2026-11-27"
    assert r["titulos"]["LFT"]["vna"] == pytest.approx(20396.878073)
    assert r["titulos"]["LFT"]["tipo_indice"] is None  # a linha da LFT tem menos colunas


def test_vna_anbima_arquivo_estranho_e_recusado():
    with pytest.raises(ValueError):
        dados.interpretar_vna_anbima(b"qualquer coisa\n")


def test_vna_mais_recente_escolhe_a_data_maior_e_ignora_lixo(tmp_path):
    (tmp_path / "VNA_301126.csv").write_bytes(ARQUIVO_VNA)
    (tmp_path / "VNA_261126.csv").write_bytes(ARQUIVO_VNA.replace(b"30/11/2026", b"26/11/2026").replace(b"4.780,301295", b"4.700,000000"))
    (tmp_path / "lixo.csv").write_bytes(b"x;y\n1;2\n")
    (tmp_path / "nota.txt").write_text("ignorar")
    r = dados.vna_mais_recente(str(tmp_path))
    assert r["data_referencia"] == date(2026, 11, 30)
    assert r["titulos"]["NTN-B"]["vna"] == pytest.approx(4780.301295)


def test_vna_pasta_inexistente_ou_vazia(tmp_path):
    with pytest.raises(ValueError):
        dados.vna_mais_recente(str(tmp_path / "nao_existe"))
    with pytest.raises(ValueError):
        dados.vna_mais_recente(str(tmp_path))


def test_filtro_do_servidor_aceita_nome_do_tesouro_e_tipo_da_calculadora(monkeypatch):
    import sys, types
    fake = types.ModuleType("mcp.server.fastmcp")

    class FastMCP:
        def __init__(self, nome): pass
        def tool(self): return lambda f: f
        def run(self): pass

    fake.FastMCP = FastMCP
    monkeypatch.setitem(sys.modules, "mcp.server.fastmcp", fake)
    sys.modules.pop("server_dados", None)
    import server_dados

    base = {"data_base": "2026-11-30", "titulos": [
        {"tipo_titulo": "Tesouro IPCA+", "tipo_calculadora": "NTN-B-PRINCIPAL"},
        {"tipo_titulo": "Tesouro IPCA+ com Juros Semestrais", "tipo_calculadora": "NTN-B"},
        {"tipo_titulo": "Tesouro Selic", "tipo_calculadora": "LFT"},
    ]}
    import copy
    monkeypatch.setattr(dados, "tesouro_do_dia", lambda ate=None: copy.deepcopy(base))
    assert len(server_dados.taxas_tesouro_do_dia(tipo_titulo="IPCA")["titulos"]) == 2
    assert len(server_dados.taxas_tesouro_do_dia(tipo_titulo="NTN-B")["titulos"]) == 1
    assert len(server_dados.taxas_tesouro_do_dia(tipo_titulo="LFT")["titulos"]) == 1
    assert len(server_dados.taxas_tesouro_do_dia(tipo_titulo="ntn-b-principal")["titulos"]) == 1
