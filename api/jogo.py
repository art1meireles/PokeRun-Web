"""Função da Vercel: POST /api/jogo. Também usada pelo servidor local (servidor.py).

Uma rota só:
  sem "sessao"   {"codigo": "PKRN-..." (opcional)}  -> começa a jornada
  com "sessao"   {"sessao": ..., "resposta": ...}   -> próximo pedido

Na Vercel o servidor não guarda nada entre uma requisição e outra. Então o estado da
jornada viaja com o navegador, dentro de "sessao" (o "selo"): um texto
  - cifrado: o jogador não consegue ler o que há dentro (por exemplo, a alternativa certa);
  - autenticado: se alguém alterar o texto, ele é recusado.
A chave vem da variável de ambiente POKERUN_SEGREDO (na Vercel: Settings > Environment
Variables). Localmente, sem a variável, usa-se uma chave sorteada a cada execução.
A cada resposta o navegador recebe uma "sessao" nova e deve usá-la na chamada seguinte.
"""

import base64
import hashlib
import hmac
import json
import os
import secrets
import sys
import zlib
from http.server import BaseHTTPRequestHandler
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import salvamento
from jogoweb import Jogo, RespostaInvalida

# selo

TAMANHO_NONCE = 16
TAMANHO_ETIQUETA = 32

_CHAVE_LOCAL = secrets.token_hex(32)


# Selo ilegível, alterado ou feito com outra chave.
class SeloInvalido(Exception):
    pass


# Falta configurar o segredo no servidor.
class SegredoAusente(Exception):
    pass


def _chaves():
    segredo = os.environ.get("POKERUN_SEGREDO")
    if not segredo:
        if os.environ.get("VERCEL"):
            raise SegredoAusente("defina POKERUN_SEGREDO nas variáveis de ambiente da Vercel")
        segredo = _CHAVE_LOCAL
    base = hashlib.sha256(segredo.encode("utf-8")).digest()
    # uma chave para cifrar e outra para autenticar
    chave_cifra = hmac.new(base, b"cifra", hashlib.sha256).digest()
    chave_etiqueta = hmac.new(base, b"etiqueta", hashlib.sha256).digest()
    return chave_cifra, chave_etiqueta


# Gera uma sequência de bytes imprevisível (sem a chave) do tamanho pedido.
def _fluxo(chave, nonce, tamanho):
    saida = b""
    contador = 0
    while len(saida) < tamanho:
        saida += hmac.new(chave, nonce + contador.to_bytes(8, "big"), hashlib.sha256).digest()
        contador += 1
    return saida[:tamanho]


def _xor(dados, fluxo):
    return bytes(a ^ b for a, b in zip(dados, fluxo))


# Transforma um dicionário em texto seguro para enviar ao navegador.
def lacrar(dados: dict) -> str:
    chave_cifra, chave_etiqueta = _chaves()
    bruto = zlib.compress(json.dumps(dados, separators=(",", ":")).encode("utf-8"))
    nonce = secrets.token_bytes(TAMANHO_NONCE)
    cifrado = _xor(bruto, _fluxo(chave_cifra, nonce, len(bruto)))
    etiqueta = hmac.new(chave_etiqueta, nonce + cifrado, hashlib.sha256).digest()
    return base64.urlsafe_b64encode(nonce + cifrado + etiqueta).decode("ascii")


# Desfaz o `lacrar`; levanta SeloInvalido se o texto não for confiável.
def abrir(selo: str) -> dict:
    chave_cifra, chave_etiqueta = _chaves()
    try:
        tudo = base64.urlsafe_b64decode(selo.encode("ascii"))
    except (ValueError, UnicodeEncodeError, AttributeError):
        raise SeloInvalido("selo ilegível")
    if len(tudo) <= TAMANHO_NONCE + TAMANHO_ETIQUETA:
        raise SeloInvalido("selo curto demais")

    nonce = tudo[:TAMANHO_NONCE]
    cifrado = tudo[TAMANHO_NONCE:-TAMANHO_ETIQUETA]
    etiqueta = tudo[-TAMANHO_ETIQUETA:]
    esperada = hmac.new(chave_etiqueta, nonce + cifrado, hashlib.sha256).digest()
    if not hmac.compare_digest(etiqueta, esperada):
        raise SeloInvalido("selo alterado")

    try:
        bruto = _xor(cifrado, _fluxo(chave_cifra, nonce, len(cifrado)))
        return json.loads(zlib.decompress(bruto).decode("utf-8"))
    except (zlib.error, ValueError):
        raise SeloInvalido("selo corrompido")


# API

MAX_CORPO = 16384            # bytes aceitos no corpo de um POST


def _com_sessao(jogo, resposta):
    # jornada terminada não precisa de estado
    if resposta["fim"] is None:
        resposta["sessao"] = lacrar(jogo.dados())
    else:
        resposta["sessao"] = None
    return 200, resposta


def novo(corpo):
    codigo = corpo.get("codigo")
    estado = None
    if codigo:
        if not isinstance(codigo, str):
            return 400, {"erro": "código inválido"}
        try:
            estado = salvamento.ler_codigo(codigo)
        except salvamento.CodigoInvalido as erro:
            return 400, {"erro": f"Código inválido: {erro}."}

    jogo = Jogo()
    return _com_sessao(jogo, jogo.iniciar(estado))


def responder(corpo):
    sessao = corpo.get("sessao")
    if not isinstance(sessao, str):
        return 404, {"erro": "sessão não encontrada ou expirada"}
    try:
        jogo = Jogo.restaurar(abrir(sessao))
    except SeloInvalido:
        return 404, {"erro": "sessão não encontrada ou expirada"}

    try:
        resposta = jogo.responder(corpo.get("resposta"))
    except RespostaInvalida as erro:
        return 400, {"erro": str(erro)}
    return _com_sessao(jogo, resposta)


def jogar(corpo):
    if "sessao" in corpo:
        return responder(corpo)
    return novo(corpo)


# Lê o corpo do POST, chama `funcao` e escreve a resposta JSON em `manipulador`
# (um BaseHTTPRequestHandler).
def atender(manipulador, funcao):
    try:
        tamanho = int(manipulador.headers.get("Content-Length", "0"))
    except ValueError:
        return enviar(manipulador, 400, {"erro": "requisição inválida"})
    if tamanho > MAX_CORPO:
        return enviar(manipulador, 413, {"erro": "requisição grande demais"})
    try:
        corpo = json.loads(manipulador.rfile.read(tamanho) or b"{}")
    except ValueError:
        return enviar(manipulador, 400, {"erro": "JSON inválido"})
    if not isinstance(corpo, dict):
        return enviar(manipulador, 400, {"erro": "JSON inválido"})

    try:
        status, dados = funcao(corpo)
    except SegredoAusente as erro:
        status, dados = 500, {"erro": f"Servidor sem configuração: {erro}."}
    except Exception as erro:
        # mostra a causa em vez de derrubar a função (ajuda a achar problemas na Vercel)
        status, dados = 500, {"erro": f"Erro no servidor: {type(erro).__name__}: {erro}"}
    enviar(manipulador, status, dados)


def enviar(manipulador, status, dados):
    corpo = json.dumps(dados, ensure_ascii=False).encode("utf-8")
    manipulador.send_response(status)
    manipulador.send_header("Content-Type", "application/json; charset=utf-8")
    manipulador.send_header("Content-Length", str(len(corpo)))
    manipulador.send_header("Cache-Control", "no-store")
    manipulador.end_headers()
    manipulador.wfile.write(corpo)


# Vercel

class handler(BaseHTTPRequestHandler):
    def do_POST(self):
        atender(self, jogar)