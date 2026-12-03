"""
    python servidor.py                  # http://127.0.0.1:8000
    python servidor.py --porta 3000

Na Vercel quem responde são os arquivos da pasta api/ e as páginas da pasta public/.
Aqui, um único servidor faz as duas coisas, com o mesmo código (api/jogo.py).
"""

import argparse
import mimetypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from api import jogo

PASTA_PUBLIC = Path(__file__).parent / "public"
ROTA = "/api/jogo"


class Manipulador(BaseHTTPRequestHandler):
    def log_message(self, formato, *args):
        pass

    def do_GET(self):
        caminho = self.path.split("?")[0]
        if caminho == "/":
            caminho = "/index.html"

        arquivo = (PASTA_PUBLIC / caminho.lstrip("/")).resolve()
        # só serve o que está dentro de public/
        if PASTA_PUBLIC.resolve() not in arquivo.parents or not arquivo.is_file():
            jogo.enviar(self, 404, {"erro": "não encontrado"})
            return

        tipo = mimetypes.guess_type(arquivo.name)[0] or "application/octet-stream"
        if tipo.startswith("text/") or tipo.endswith("javascript"):
            tipo += "; charset=utf-8"
        corpo = arquivo.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(corpo)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(corpo)

    def do_POST(self):
        if self.path.split("?")[0] != ROTA:
            jogo.enviar(self, 404, {"erro": "não encontrado"})
            return
        jogo.atender(self, jogo.jogar)


def criar_servidor(host, porta):
    servidor = ThreadingHTTPServer((host, porta), Manipulador)
    servidor.daemon_threads = True
    return servidor


def main():
    parser = argparse.ArgumentParser(description="Servidor local do Poke Run")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--porta", type=int, default=8000)
    args = parser.parse_args()

    servidor = criar_servidor(args.host, args.porta)
    print(f"Poke Run em http://{args.host}:{args.porta}  (Ctrl+C para parar)")
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        print("\nServidor encerrado.")


if __name__ == "__main__":
    main()