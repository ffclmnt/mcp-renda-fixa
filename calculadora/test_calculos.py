import pytest
from calculos import calcular_pu


def test_pu_um_ano():
    assert calcular_pu(0.12, 252) == pytest.approx(892.857143, abs=1e-6)


def test_pu_meio_ano():
    assert calcular_pu(0.12, 126) == pytest.approx(944.911183, abs=1e-6)


def test_pu_no_vencimento_e_o_valor_de_face():
    assert calcular_pu(0.12, 0) == pytest.approx(1000.0)


def test_dias_uteis_negativo_e_recusado():
    with pytest.raises(ValueError):
        calcular_pu(0.12, -1)


def test_taxa_invalida_e_recusada():
    with pytest.raises(ValueError):
        calcular_pu(-1.0, 252)


def test_valor_face_invalido_e_recusado():
    with pytest.raises(ValueError):
        calcular_pu(0.12, 252, valor_face=0)


from calculos import marcacao_a_mercado


def test_mtm_taxa_sobe_titulo_perde_valor():
    r = marcacao_a_mercado(0.12, 0.13, 252)
    assert r["pu_curva"] == pytest.approx(892.857143, abs=1e-6)
    assert r["pu_mercado"] == pytest.approx(884.955752, abs=1e-6)
    assert r["diferenca"] < 0
    assert r["variacao_pct"] == pytest.approx(-0.884956, abs=1e-5)


def test_mtm_taxa_cai_titulo_ganha_valor():
    r = marcacao_a_mercado(0.12, 0.11, 252)
    assert r["diferenca"] > 0
    assert r["pu_mercado"] == pytest.approx(900.900901, abs=1e-6)


def test_mtm_mesma_taxa_nao_muda_nada():
    r = marcacao_a_mercado(0.12, 0.12, 504)
    assert r["diferenca"] == pytest.approx(0.0)
    assert r["variacao_pct"] == pytest.approx(0.0)


def test_mtm_prazo_maior_sofre_mais():
    curto = marcacao_a_mercado(0.12, 0.13, 252)
    longo = marcacao_a_mercado(0.12, 0.13, 1260)
    assert abs(longo["variacao_pct"]) > abs(curto["variacao_pct"])


from datetime import date
from calculos import _pascoa, feriados_nacionais, eh_dia_util, dias_uteis_entre


def test_pascoa_anos_conhecidos():
    assert _pascoa(2024) == date(2024, 3, 31)
    assert _pascoa(2025) == date(2025, 4, 20)
    assert _pascoa(2026) == date(2026, 4, 5)


def test_feriados_moveis_2026():
    f = feriados_nacionais(2026)
    assert date(2026, 2, 16) in f   # Carnaval (segunda)
    assert date(2026, 2, 17) in f   # Carnaval (terça)
    assert date(2026, 4, 3) in f    # Sexta-feira Santa
    assert date(2026, 6, 4) in f    # Corpus Christi


def test_consciencia_negra_so_a_partir_de_2024():
    assert date(2023, 11, 20) not in feriados_nacionais(2023)
    assert date(2024, 11, 20) in feriados_nacionais(2024)


def test_fim_de_semana_e_feriado_nao_sao_dia_util():
    assert not eh_dia_util(date(2026, 12, 26))  # sábado
    assert not eh_dia_util(date(2026, 12, 25))  # Natal (sexta)
    assert eh_dia_util(date(2026, 12, 24))      # quinta


def test_dias_uteis_dezembro_2026():
    assert dias_uteis_entre(date(2026, 12, 1), date(2026, 12, 31)) == 21


def test_dias_uteis_ano_completo():
    assert dias_uteis_entre(date(2025, 1, 1), date(2025, 12, 31)) == 252
    assert dias_uteis_entre(date(2026, 1, 1), date(2026, 12, 31)) == 249


def test_dia_da_compra_nao_conta_e_o_do_vencimento_conta():
    # 2026-12-04 é sexta; de sexta para a segunda seguinte conta só a segunda
    assert dias_uteis_entre(date(2026, 12, 4), date(2026, 12, 7)) == 1
    assert dias_uteis_entre(date(2026, 12, 4), date(2026, 12, 4)) == 0


def test_data_fim_anterior_e_recusada():
    with pytest.raises(ValueError):
        dias_uteis_entre(date(2026, 12, 2), date(2026, 12, 1))


def test_intervalo_gigante_e_recusado():
    with pytest.raises(ValueError):
        dias_uteis_entre(date(1900, 1, 1), date(2026, 1, 1))


from calculos import (
    preco_titulo,
    duration_titulo,
    marcacao_a_mercado_titulo,
    _cupom_semestral,
    _fluxos_unitarios,
)


def test_cupons_semestrais_oficiais():
    assert _cupom_semestral(0.10) * 1000 == pytest.approx(48.808848, abs=1e-6)  # NTN-F
    assert _cupom_semestral(0.06) * 100 == pytest.approx(2.956301, abs=1e-6)    # NTN-B


def test_fluxos_ntnf_datas_e_ajuste_para_dia_util():
    fluxos = _fluxos_unitarios("NTN-F", date(2026, 12, 1), date(2029, 1, 1))
    datas = [d for d, _ in fluxos]
    assert datas == [
        date(2027, 1, 4), date(2027, 7, 1), date(2028, 1, 3),
        date(2028, 7, 3), date(2029, 1, 2),
    ]
    assert fluxos[-1][1] == pytest.approx(1.0 + _cupom_semestral(0.10))


def test_fluxos_ntnb_ajusta_domingo_para_segunda():
    fluxos = _fluxos_unitarios("NTN-B", date(2026, 12, 1), date(2028, 8, 15))
    assert [d for d, _ in fluxos][1] == date(2027, 8, 16)  # 15/08/2027 é domingo


def test_ltn_por_fluxo_igual_ao_calcular_pu():
    liq, venc = date(2026, 12, 1), date(2029, 1, 1)
    du = dias_uteis_entre(liq, date(2029, 1, 2))  # 01/01 é feriado
    assert preco_titulo("LTN", liq, venc, 0.12) == pytest.approx(calcular_pu(0.12, du))


def test_lft_taxa_zero_vale_o_vna():
    assert preco_titulo("LFT", date(2026, 12, 1), date(2029, 3, 1), 0.0, vna=18000.0) == pytest.approx(18000.0)


def test_ntnf_perto_do_par_quando_taxa_igual_ao_cupom():
    pu = preco_titulo("NTN-F", date(2026, 7, 1), date(2033, 1, 1), 0.10)
    assert pu == pytest.approx(1000.0, rel=0.005)


def test_ntnb_perto_do_par_quando_taxa_igual_ao_cupom():
    pu = preco_titulo("NTN-B", date(2026, 5, 18), date(2030, 5, 15), 0.06, vna=4000.0)
    assert pu == pytest.approx(4000.0, rel=0.005)


def test_ntnb_principal_escala_com_o_vna():
    a = preco_titulo("NTN-B-PRINCIPAL", date(2026, 12, 1), date(2029, 5, 15), 0.07, vna=4000.0)
    b = preco_titulo("NTN-B-PRINCIPAL", date(2026, 12, 1), date(2029, 5, 15), 0.07, vna=8000.0)
    assert b == pytest.approx(2 * a)


def test_duration_sem_cupom_e_o_prazo_em_anos():
    liq, venc = date(2026, 12, 1), date(2029, 1, 1)
    du = dias_uteis_entre(liq, date(2029, 1, 2))
    d = duration_titulo("LTN", liq, venc, 0.12)
    assert d["macaulay_anos"] == pytest.approx(du / 252)
    assert d["modificada"] == pytest.approx(du / 252 / 1.12)


def test_duration_com_cupom_e_menor_que_o_prazo():
    d = duration_titulo("NTN-F", date(2026, 12, 1), date(2033, 1, 1), 0.12)
    prazo = dias_uteis_entre(date(2026, 12, 1), date(2033, 1, 2)) / 252
    assert 0 < d["macaulay_anos"] < prazo


@pytest.mark.parametrize(
    "tipo,venc,vna,compra,mercado",
    [
        ("LTN", date(2029, 1, 1), None, 0.12, 0.13),
        ("NTN-F", date(2033, 1, 1), None, 0.12, 0.13),
        ("NTN-B-PRINCIPAL", date(2029, 5, 15), 4800.0, 0.07, 0.08),
        ("NTN-B", date(2035, 5, 15), 4800.0, 0.07, 0.08),
        ("LFT", date(2029, 3, 1), 18000.0, 0.0003, 0.0010),
    ],
)
def test_mtm_taxa_sobe_preco_cai_e_duration_aproxima(tipo, venc, vna, compra, mercado):
    r = marcacao_a_mercado_titulo(tipo, date(2026, 12, 1), venc, compra, mercado, vna)
    assert r["diferenca"] < 0
    # a duration estima a variação exata com erro pequeno para 1 ponto de choque
    assert r["variacao_estimada_duration_pct"] == pytest.approx(r["variacao_pct"], abs=0.25)


def test_mtm_titulo_valores_de_referencia():
    r = marcacao_a_mercado_titulo("LTN", date(2026, 12, 1), date(2029, 1, 1), 0.12, 0.13)
    assert r["pu_curva"] == pytest.approx(791.122418, abs=1e-5)
    assert r["pu_mercado"] == pytest.approx(776.716309, abs=1e-5)
    r = marcacao_a_mercado_titulo("NTN-F", date(2026, 12, 1), date(2033, 1, 1), 0.12, 0.13)
    assert r["pu_curva"] == pytest.approx(961.953138, abs=1e-5)


def test_titulo_erros_de_entrada():
    liq = date(2026, 12, 1)
    with pytest.raises(ValueError):
        preco_titulo("CRA", liq, date(2029, 1, 1), 0.12)
    with pytest.raises(ValueError):
        preco_titulo("LTN", liq, liq, 0.12)
    with pytest.raises(ValueError):
        preco_titulo("NTN-B", liq, date(2030, 5, 15), 0.06)  # falta o vna
    with pytest.raises(ValueError):
        preco_titulo("LTN", liq, date(2029, 1, 1), -1.0)


from calculos import valor_de_mercado


def test_valor_de_mercado_ltn_e_quantidade():
    liq, venc = date(2026, 12, 1), date(2029, 1, 1)
    um = valor_de_mercado("LTN", liq, venc, 0.13)
    cinco = valor_de_mercado("LTN", liq, venc, 0.13, quantidade=5)
    assert um["pu_mercado"] == pytest.approx(776.716309, abs=1e-5)
    assert cinco["valor_total_mercado"] == pytest.approx(5 * um["pu_mercado"])
    assert "pu_curva" not in um


def test_valor_de_mercado_com_taxa_de_compra_compara_com_a_curva():
    r = valor_de_mercado("LTN", date(2026, 12, 1), date(2029, 1, 1), 0.13, quantidade=2, taxa_compra_aa=0.12)
    assert r["pu_curva"] == pytest.approx(791.122418, abs=1e-5)
    assert r["ganho_perda_marcacao"] == pytest.approx(2 * (r["pu_mercado"] - r["pu_curva"]))
    assert r["ganho_perda_marcacao"] < 0


def test_valor_de_mercado_quantidade_invalida():
    with pytest.raises(ValueError):
        valor_de_mercado("LTN", date(2026, 12, 1), date(2029, 1, 1), 0.13, quantidade=0)


from calculos import cronograma_pagamentos


def test_cronograma_ltn_um_pagamento_de_mil():
    r = cronograma_pagamentos("LTN", date(2026, 12, 1), date(2029, 1, 1))
    assert len(r["pagamentos"]) == 1
    assert r["pagamentos"][0]["tipo"] == "vencimento"
    assert r["pagamentos"][0]["data_pagamento"] == "2029-01-02"
    assert r["total_por_titulo"] == pytest.approx(1000.0)


def test_cronograma_ntnf_cupons_e_total():
    r = cronograma_pagamentos("NTN-F", date(2026, 12, 1), date(2029, 1, 1), quantidade=2)
    pagamentos = r["pagamentos"]
    assert [p["data_pagamento"] for p in pagamentos] == [
        "2027-01-04", "2027-07-01", "2028-01-03", "2028-07-03", "2029-01-02",
    ]
    assert [p["tipo"] for p in pagamentos] == ["cupom"] * 4 + ["vencimento"]
    assert pagamentos[0]["valor_por_titulo"] == pytest.approx(48.808848, abs=1e-6)
    assert pagamentos[-1]["valor_por_titulo"] == pytest.approx(1048.808848, abs=1e-6)
    assert r["total_por_titulo"] == pytest.approx(4 * 48.808848 + 1048.808848, abs=1e-5)
    assert r["total_geral"] == pytest.approx(2 * r["total_por_titulo"])


def test_cronograma_ntnb_usa_o_vna_e_avisa_da_correcao():
    r = cronograma_pagamentos("NTN-B", date(2026, 12, 1), date(2028, 8, 15), vna=4800.0)
    assert r["pagamentos"][0]["valor_por_titulo"] == pytest.approx(4800.0 * 0.02956301, abs=1e-3)
    assert "VNA" in r["observacao"]


def test_cronograma_lft_um_pagamento_do_vna():
    r = cronograma_pagamentos("LFT", date(2026, 12, 1), date(2029, 3, 1), vna=18000.0)
    assert len(r["pagamentos"]) == 1
    assert r["total_por_titulo"] == pytest.approx(18000.0)


def test_cronograma_erros():
    with pytest.raises(ValueError):
        cronograma_pagamentos("NTN-B", date(2026, 12, 1), date(2030, 5, 15))  # sem vna
    with pytest.raises(ValueError):
        cronograma_pagamentos("LTN", date(2026, 12, 1), date(2029, 1, 1), quantidade=0)


def test_valor_de_mercado_dias_uteis_contam_ate_o_pagamento():
    # 01/01/2029 e feriado: o pagamento cai em 02/01, e o preco usa esse prazo
    r = valor_de_mercado("LTN", date(2026, 12, 1), date(2029, 1, 1), 0.13)
    assert r["dias_uteis_ate_vencimento"] == dias_uteis_entre(date(2026, 12, 1), date(2029, 1, 2)) == 521
