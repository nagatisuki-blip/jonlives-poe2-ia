"""Teste do cliente FreeLLMAPI (sem rede externa, sem credencial).

Sobe um servidor HTTP local que imita o endpoint OpenAI do
FreeLLMAPI e verifica: (1) desligado sem env retorna None sem rede;
(2) ligado retorna o texto do stub; (3) analisar_rodada extrai o
JSON da resposta; (4) resposta fora do formato devolve None.
"""
import json
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import freellmapi

FALHAS = []


def check(nome, cond):
    print(("PASS " if cond else "FAIL ") + nome)
    if not cond:
        FALHAS.append(nome)


RESPOSTA = {"choices": [{"message": {"content":
    '{"ajuste": "waypoint.janela_s: 8 -> 30", "motivo": "o painel '
    'fechou por B antes de navegar", "risco": "baixo"}'}}]}


class Stub(BaseHTTPRequestHandler):
    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0))
        self.rfile.read(n)
        corpo = json.dumps(RESPOSTA).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def log_message(self, *a):
        pass


srv = HTTPServer(("127.0.0.1", 0), Stub)
porta = srv.server_address[1]
threading.Thread(target=srv.serve_forever, daemon=True).start()

# 1. desligado: sem env, nao toca na rede
os.environ.pop("FREELLMAPI_BASE_URL", None)
os.environ.pop("FREELLMAPI_KEY", None)
import importlib
importlib.reload(freellmapi)
check("desligado sem env retorna None", freellmapi.consultar("oi") is None)
check("desligado: ativado() False", freellmapi.ativado() is False)

# 2. ligado contra o stub local
os.environ["FREELLMAPI_BASE_URL"] = f"http://127.0.0.1:{porta}/v1"
os.environ["FREELLMAPI_KEY"] = "freellmapi-teste"
importlib.reload(freellmapi)
check("ligado: ativado() True", freellmapi.ativado() is True)
txt = freellmapi.consultar("qual ajuste?")
check("ligado: retorna texto do stub",
      txt is not None and "waypoint.janela_s" in txt)

# 3. analisar_rodada extrai o JSON
with open("/tmp/log-teste.txt", "w", encoding="utf-8") as f:
    f.write("08:21:55 tela escura 8 s -> despausando com B\n"
            "08:22:07 WAYPOINT: painel fechou\n")
res = freellmapi.analisar_rodada("/tmp/log-teste.txt")
check("analisar_rodada extrai JSON",
      isinstance(res, dict) and res.get("risco") == "baixo")

# 4. resposta fora do formato -> None
RESPOSTA["choices"][0]["message"]["content"] = "sem json aqui"
res2 = freellmapi.analisar_rodada("/tmp/log-teste.txt")
check("resposta sem JSON devolve None", res2 is None)

srv.shutdown()
print()
print("FALHAS: " + (", ".join(FALHAS) if FALHAS else "nenhuma"))
sys.exit(1 if FALHAS else 0)
