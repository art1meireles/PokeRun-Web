#   python servidor.py                       # http://127.0.0.1:8000
#   python servidor.py --host 0.0.0.0        # aceita acessos de outras máquinas
#   PORT=10000 python servidor.py --host 0.0.0.0   # porta vinda do ambiente (hospedagem)

"""API (JSON):
    POST /api/novo       {"codigo": "PKRN-..." (opcional)}  -> {"sessao": ..., primeiro pedido}
    POST /api/responder  {"sessao": ..., "resposta": ...}   -> {próximo pedido}
O formato dos pedidos e eventos está em jogo_web.py. O resto são os
arquivos da pasta public/.
"""

import argparse
import json
import mimetypes
import os
import secrets
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import salvamento
from jogoweb import Jogo, RespostaInvalida

PASTA_WEB = Path(__file__).parent / "public"
MAX_SESSOES = 500
TEMPO_SESSAO = 1800          # segundos sem atividade até a sessão expirar
MAX_CORPO = 4096             # bytes aceitos no corpo de um POST


# Jornadas em andamento, guardadas pelo token que o navegador recebe.
class Sessoes:
    def __init__(self, maximo=MAX_SESSOES, tempo=TEMPO_SESSAO):
        self.maximo = maximo
        self.tempo = tempo
        self.jogos = {}

    # Apaga as sessões paradas há muito tempo.
    def limpar(self):
        agora = time.monotonic()
        for token in list(self.jogos):
            if agora - self.jogos[token].ultimo_uso > self.tempo:
                del self.jogos[token]

    # Guarda o jogo e devolve o token; None se o servidor estiver cheio.
    def criar(self, jogo):
        self.limpar()
        if len(self.jogos) >= self.maximo:
            return None
        token = secrets.token_urlsafe(16)
        self.jogos[token] = jogo
        return token

    def obter(self, token):
        return self.jogos.get(token)

    def remover(self, token):
        self.jogos.pop(token, None)

    def total(self):
        return len(self.jogos)


SESSOES = Sessoes()


class Manipulador(BaseHTTPRequestHandler):
    def log_message(self, formato, *args):
        pass

    def enviar(self, status, corpo, tipo):
        self.send_response(status)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(corpo)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(corpo)

    def enviar_json(self, status, dados):
        corpo = json.dumps(dados, ensure_ascii=False).encode("utf-8")
        self.enviar(status, corpo, "application/json; charset=utf-8")

    def erro(self, status, texto):
        self.enviar_json(status, {"erro": texto})

    # páginas e arquivos da pasta public
    def do_GET(self):
        caminho = self.path.split("?")[0]
        if caminho == "/api/saude":
            self.enviar_json(200, {"ok": True, "sessoes": SESSOES.total()})
            return
        if caminho == "/":
            caminho = "/index.html"

        arquivo = (PASTA_WEB / caminho.lstrip("/")).resolve()
        # só serve o que está dentro de web/
        if PASTA_WEB.resolve() not in arquivo.parents or not arquivo.is_file():
            self.erro(404, "não encontrado")
            return
        tipo = mimetypes.guess_type(arquivo.name)[0] or "application/octet-stream"
        if tipo.startswith("text/") or tipo.endswith("javascript"):
            tipo += "; charset=utf-8"
        self.enviar(200, arquivo.read_bytes(), tipo)

    # API 
    def do_POST(self):
        rota = self.path.split("?")[0]
        if rota != "/api/novo" and rota != "/api/responder":
            self.erro(404, "não encontrado")
            return

        try:
            tamanho = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self.erro(400, "requisição inválida")
            return
        if tamanho > MAX_CORPO:
            self.erro(413, "requisição grande demais")
            return
        try:
            corpo = json.loads(self.rfile.read(tamanho) or b"{}")
        except ValueError:
            self.erro(400, "JSON inválido")
            return
        if not isinstance(corpo, dict):
            self.erro(400, "JSON inválido")
            return

        if rota == "/api/novo":
            self.novo(corpo)
        else:
            self.responder(corpo)

    def novo(self, corpo):
        codigo = corpo.get("codigo")
        estado = None
        if codigo:
            if not isinstance(codigo, str):
                self.erro(400, "código inválido")
                return
            try:
                estado = salvamento.ler_codigo(codigo)
            except salvamento.CodigoInvalido as erro:
                self.erro(400, f"Código inválido: {erro}.")
                return

        jogo = Jogo()
        token = SESSOES.criar(jogo)
        if token is None:
            self.erro(503, "servidor cheio, tente de novo em instantes")
            return
        self.entregar(token, jogo.iniciar(estado))

    def responder(self, corpo):
        token = corpo.get("sessao")
        jogo = SESSOES.obter(token) if isinstance(token, str) else None
        if jogo is None:
            self.erro(404, "sessão não encontrada ou expirada")
            return
        try:
            resposta = jogo.responder(corpo.get("resposta"))
        except RespostaInvalida as erro:
            self.erro(400, str(erro))
            return
        self.entregar(token, resposta)

    # Envia a resposta. Jornada terminada sai da lista de sessões.
    def entregar(self, token, resposta):
        if resposta["fim"] is not None:
            SESSOES.remover(token)
        resposta["sessao"] = token
        self.enviar_json(200, resposta)


def criar_servidor(host, porta):
    servidor = ThreadingHTTPServer((host, porta), Manipulador)
    servidor.daemon_threads = True
    return servidor


def main():
    parser = argparse.ArgumentParser(description="Servidor web do Poke Run")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--porta", type=int, default=int(os.environ.get("PORT", 8000)))
    args = parser.parse_args()

    servidor = criar_servidor(args.host, args.porta)
    print(f"Poke Run em http://{args.host}:{args.porta}  (Ctrl+C para parar)")
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        print("\nServidor encerrado.")


if __name__ == "__main__":
    main()