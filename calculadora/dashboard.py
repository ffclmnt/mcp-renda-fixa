"""Dashboard interativo local. Só biblioteca padrão; a matemática vem de calculos.py."""

import json
import os
import sys
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import calculos
import dados
import dashboard_logic

PORTA = int(os.environ.get("PORTA", "8080"))
PASTA_VNA = os.environ.get("PASTA_VNA", "/vna")
PASTA_ESTATICA = Path(__file__).parent / "static"
LIMITE_CORPO = 10_000

ARQUIVOS = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/estilo.css": ("estilo.css", "text/css; charset=utf-8"),
}
CABECALHOS_SEGURANCA = {
    "Content-Security-Policy": (
        "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
        "img-src 'self' data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
}


def hosts_permitidos() -> set:
    return {f"localhost:{PORTA}", f"127.0.0.1:{PORTA}", f"[::1]:{PORTA}"}


def montar_dados() -> dict:
    """Taxas do Tesouro e VNA; cada fonte pode falhar sem derrubar o dashboard."""
    hoje = dashboard_logic.hoje_brasil()
    saida = {"hoje": hoje.isoformat(), "tesouro": None, "erro_tesouro": None, "vna": None, "erro_vna": None}
    try:
        saida["tesouro"] = dados.tesouro_do_dia()
    except Exception as erro:  # rede fora do ar, formato mudou etc.
        saida["erro_tesouro"] = f"{type(erro).__name__}: {erro}"
    try:
        vna = dados.vna_mais_recente(PASTA_VNA)
        ref = vna["data_referencia"]
        saida["vna"] = {
            "data_referencia": ref.isoformat(),
            "dias_de_defasagem": (hoje - ref).days,
            "titulos": {n: i for n, i in vna["titulos"].items() if n in dados.TIPOS_DO_VNA},
        }
    except Exception as erro:
        saida["erro_vna"] = f"{type(erro).__name__}: {erro}"
    return saida


class Manipulador(BaseHTTPRequestHandler):
    server_version = "dashboard"
    sys_version = ""

    def log_message(self, formato, *args):
        sys.stderr.write("%s - %s\n" % (self.address_string(), formato % args))

    def _enviar(self, codigo: int, corpo: bytes, tipo: str):
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(corpo)))
        for chave, valor in CABECALHOS_SEGURANCA.items():
            self.send_header(chave, valor)
        self.end_headers()
        self.wfile.write(corpo)

    def _json(self, codigo: int, objeto):
        self._enviar(codigo, json.dumps(objeto, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def _host_ok(self) -> bool:
        if self.headers.get("Host", "") not in hosts_permitidos():
            return False
        origem = self.headers.get("Origin")
        if origem is not None:
            return origem in {f"http://{h}" for h in hosts_permitidos()}
        return True

    def do_GET(self):
        if not self._host_ok():
            return self._json(403, {"erro": "host não permitido"})
        caminho = self.path.split("?", 1)[0]
        if caminho in ARQUIVOS:
            nome, tipo = ARQUIVOS[caminho]
            return self._enviar(200, (PASTA_ESTATICA / nome).read_bytes(), tipo)
        if caminho == "/favicon.ico":
            return self._enviar(204, b"", "image/x-icon")
        if caminho == "/api/dados":
            return self._json(200, montar_dados())
        self._json(404, {"erro": "não encontrado"})

    def do_POST(self):
        if not self._host_ok():
            return self._json(403, {"erro": "host não permitido"})
        if self.path.split("?", 1)[0] != "/api/calcular":
            return self._json(404, {"erro": "não encontrado"})
        if not self.headers.get("Content-Type", "").startswith("application/json"):
            return self._json(415, {"erro": "envie JSON"})
        try:
            tamanho = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return self._json(400, {"erro": "tamanho inválido"})
        if not 0 < tamanho <= LIMITE_CORPO:
            return self._json(413, {"erro": "pedido grande demais ou vazio"})
        try:
            pedido = json.loads(self.rfile.read(tamanho))
            self._json(200, dashboard_logic.calcular(pedido))
        except (ValueError, json.JSONDecodeError) as erro:
            self._json(400, {"erro": str(erro)})
        except Exception:
            traceback.print_exc()
            self._json(500, {"erro": "erro interno no cálculo"})


if __name__ == "__main__":
    servidor = ThreadingHTTPServer(("0.0.0.0", PORTA), Manipulador)
    print(f"Dashboard em http://localhost:{PORTA}", flush=True)
    servidor.serve_forever()
