"""Teste ao vivo das três fontes (precisa de internet). Mostra o formato real recebido."""
import json
import dados

print("1) Tesouro Transparente...")
p = dados.tesouro_do_dia()
print("   data base:", p["data_base"], "| títulos:", len(p["titulos"]))
print("   exemplo:", json.dumps(p["titulos"][0], ensure_ascii=False))

print("2) SGS (Selic meta, IPCA mensal, IPCA 12m)...")
for nome, serie in (("selic", 432), ("ipca mensal", 433), ("ipca 12m", 13522)):
    print("  ", nome, dados.serie_sgs(serie, 1))

print("3) Focus (IPCA)...")
r = dados.expectativas_focus("IPCA", 3)
print("   registros:", len(r))
print("   campos:", sorted(r[0].keys()) if r else "NENHUM")
print("   exemplo:", json.dumps(r[0], ensure_ascii=False) if r else "")
