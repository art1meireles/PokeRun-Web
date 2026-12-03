#Teste 100% feito com IA
#Testes da versão web: sprites, selo, jogoweb.py, API (api/jogo.py) e servidores.
#Roda sem navegador:  python teste_web.py

import importlib
import json
import os
import sys
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import experiencia
import oponentes
import salvamento
import servidor
import sprites
from api import jogo as servico
from jogoweb import Jogo

selo = servico  # selo e API ficam juntos em api/jogo.py

TESTES = []


def teste(funcao):
    TESTES.append(funcao)
    return funcao


# Código de uma jornada com itens (Pular e Eliminar Opções) e Shiny só no nível 95.
CODIGO_ITENS = "PKRN-C04-S95-0-PE-0150"
CODIGO_SEGUNDA_CHANCE = "PKRN-C04-S95-0-S-0150"


# Começa uma jornada pela API. Devolve a resposta (com "sessao").
def comecar(codigo=None):
    status, d = servico.novo({"codigo": codigo} if codigo else {})
    assert status == 200, d
    return d


# Responde pela API (como o navegador: só com o selo e a resposta).
def passo(d, resposta):
    status, novo = servico.responder({"sessao": d["sessao"], "resposta": resposta})
    assert status == 200, novo
    return novo


# Resposta que a API recusa (o selo continua valendo).
def recusa(d, resposta):
    status, corpo = servico.responder({"sessao": d["sessao"], "resposta": resposta})
    return status == 400 and "erro" in corpo


# O Jogo guardado dentro do selo (só os testes podem olhar: têm a chave).
def jogo_de(d):
    return Jogo.restaurar(selo.abrir(d["sessao"]))


def certa(d):
    return jogo_de(d).pergunta_atual.correta


def errada(d):
    j = jogo_de(d)
    return (j.pergunta_atual.correta + 1) % len(j.pergunta_atual.opcoes)


# Responde certo até `parar(d)` ficar verdadeiro ou a jornada acabar.
def jogar_ate(d, parar):
    for _ in range(20000):
        p = d["pedido"]
        if d["fim"] or parar(d):
            return d
        if p["tipo"] == "pergunta":
            d = passo(d, certa(d))
        elif p["tipo"] in ("oferta", "substituir"):
            d = passo(d, 0)
        elif p["tipo"] in ("entre", "segunda_chance"):
            d = passo(d, False)
        else:
            raise AssertionError(f"pedido inesperado: {p['tipo']}")
    raise AssertionError("jornada não terminou")


# ----------------------------------------------------------------------
# Sprites
# ----------------------------------------------------------------------
@teste
def sprites_nomes_viram_arquivos_validos_e_unicos():
    import re
    nomes = [p["nome"] for p in oponentes.carregar_pokemon()]
    ids = [sprites.identificador(n) for n in nomes]
    ruins = [i for i in ids if not re.fullmatch(r"[a-z0-9-]+", i)]
    assert not ruins, ruins
    assert len(set(ids)) == len(ids), "identificadores repetidos"


@teste
def sprites_nomes_especiais_e_enderecos():
    assert sprites.identificador("Nidoran♀") == "nidoran-f"
    assert sprites.identificador("Mr. Mime") == "mr-mime"
    assert sprites.identificador("Farfetch'd") == "farfetchd"
    normal = sprites.urls("Charmander")
    shiny = sprites.urls("Charmander", shiny=True)
    assert normal["frente"].endswith("/anim/normal/charmander.gif")
    assert normal["costas"].endswith("/anim/back-normal/charmander.gif")
    assert shiny["frente"].endswith("/anim/shiny/charmander.gif")
    assert shiny["costas"].endswith("/anim/back-shiny/charmander.gif")


# ----------------------------------------------------------------------
# Selo (estado cifrado que viaja com o navegador)
# ----------------------------------------------------------------------
@teste
def selo_ida_e_volta():
    dados = {"a": 1, "texto": "Pokémon", "lista": [1, 2, 3]}
    assert selo.abrir(selo.lacrar(dados)) == dados


@teste
def selo_recusa_texto_alterado_ou_lixo():
    s = selo.lacrar({"x": 1})
    trocado = s[:-3] + ("AAA" if not s.endswith("AAA") else "BBB")
    for ruim in (trocado, s[:20], "", "lixo", "%%%%", s + "A"):
        try:
            selo.abrir(ruim)
        except selo.SeloInvalido:
            continue
        raise AssertionError(f"aceitou selo ruim: {ruim!r}")


@teste
def selo_de_outra_chave_nao_abre():
    antes = os.environ.get("POKERUN_SEGREDO")
    try:
        os.environ["POKERUN_SEGREDO"] = "chave-um"
        s = selo.lacrar({"x": 1})
        assert selo.abrir(s) == {"x": 1}
        os.environ["POKERUN_SEGREDO"] = "chave-dois"
        try:
            selo.abrir(s)
        except selo.SeloInvalido:
            return
        raise AssertionError("abriu com a chave errada")
    finally:
        if antes is None:
            os.environ.pop("POKERUN_SEGREDO", None)
        else:
            os.environ["POKERUN_SEGREDO"] = antes


@teste
def selo_nao_deixa_ler_a_pergunta():
    import base64
    d = passo(comecar(), "Charmander")
    j = jogo_de(d)
    bruto = base64.urlsafe_b64decode(d["sessao"])
    for trecho in (j.pergunta_atual.texto, j.pergunta_atual.opcoes[j.pergunta_atual.correta], "Charmander"):
        assert trecho.encode("utf-8") not in bruto, "o selo está legível"


@teste
def sem_segredo_na_vercel_da_erro_claro():
    antes = {k: os.environ.get(k) for k in ("VERCEL", "POKERUN_SEGREDO")}
    try:
        os.environ["VERCEL"] = "1"
        os.environ.pop("POKERUN_SEGREDO", None)
        try:
            servico.novo({})
        except selo.SegredoAusente:
            return
        raise AssertionError("deveria exigir POKERUN_SEGREDO")
    finally:
        for k, v in antes.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


# ----------------------------------------------------------------------
# Jogo pela API
# ----------------------------------------------------------------------
@teste
def estado_do_jogo_vai_e_volta_sem_perder_nada():
    d = passo(comecar(CODIGO_ITENS), None)            # abre o menu de itens
    j1 = jogo_de(d)
    j2 = Jogo.restaurar(j1.dados())
    assert j2.dados() == j1.dados()
    assert j2.pergunta_atual.opcoes == j1.pergunta_atual.opcoes


@teste
def api_primeiro_pedido_e_escolha_do_inicial():
    d = comecar()
    p = d["pedido"]
    assert p["tipo"] == "inicial" and len(p["opcoes"]) >= 3
    for ruim in ("Mewtwo", None, 1, True):
        assert recusa(d, ruim), ruim
    d = passo(d, p["opcoes"][0]["nome"])
    assert d["pedido"]["tipo"] == "pergunta"
    assert d["jogador"]["pokemon"] == p["opcoes"][0]["nome"]


@teste
def api_pergunta_nao_revela_o_gabarito():
    d = passo(comecar(), "Charmander")
    assert "correta" not in json.dumps(d, ensure_ascii=False)


@teste
def api_resposta_invalida_nao_gasta_o_selo():
    d = passo(comecar(), "Charmander")
    n = len(d["pedido"]["opcoes"])
    for ruim in (n, -1, True, "0", 1.0, [0], None):
        assert recusa(d, ruim), ruim
    d2 = passo(d, 0)                                  # o mesmo selo ainda vale
    assert any(e["tipo"] == "resposta" for e in d2["eventos"])


@teste
def api_evento_resposta_traz_o_gabarito():
    d = passo(comecar(), "Charmander")
    c = certa(d)
    d = passo(d, c)
    ev = [e for e in d["eventos"] if e["tipo"] == "resposta"][0]
    assert ev["acertou"] and ev["correta"] == c


@teste
def api_itens_pular_e_eliminar():
    d = comecar(CODIGO_ITENS)
    p = d["pedido"]
    assert p["tipo"] == "pergunta" and {i["id"] for i in p["itens_usaveis"]} == {"pular", "eliminar_opcoes"}
    d = passo(d, None)
    assert d["pedido"]["tipo"] == "itens"
    assert recusa(d, "segunda_chance")
    d = passo(d, "eliminar_opcoes")
    p = d["pedido"]
    assert p["tipo"] == "pergunta" and len(p["eliminadas"]) == 2
    assert p["itens_usaveis"] == []                   # 1 item por batalha
    assert any(e["tipo"] == "item_usado" for e in d["eventos"])
    assert recusa(d, p["eliminadas"][0])              # alternativa eliminada
    assert recusa(d, None)                            # sem itens, 0 não vale


@teste
def api_jornada_toda_chega_a_vitoria():
    d = passo(comecar(), "Charmander")
    d = jogar_ate(d, lambda x: False)
    assert d["fim"]["tipo"] == "vitoria" and d["sessao"] is None
    assert d["fim"]["jogador"]["nivel"] == experiencia.NIVEL_MAX


@teste
def api_oferta_a_cada_5_niveis():
    d = jogar_ate(comecar(CODIGO_ITENS), lambda x: x["pedido"] and x["pedido"]["tipo"] == "oferta")
    p = d["pedido"]
    assert p["tipo"] == "oferta" and p["nivel"] == 5 and not p["pode_manter"]
    assert any(e["tipo"] == "resultado" and e["vitoria"] for e in d["eventos"])
    assert recusa(d, None) and recusa(d, len(p["opcoes"]))
    passo(d, 0)


@teste
def api_salvar_gera_codigo_que_retoma():
    d = jogar_ate(comecar(CODIGO_ITENS), lambda x: x["pedido"] and x["pedido"]["tipo"] == "entre")
    codigo = d["pedido"]["codigo"]
    assert d["pedido"]["ficha"][0] == ["Pokémon", "Charmander"]
    d = passo(d, True)
    assert d["fim"]["tipo"] == "salvo" and d["fim"]["codigo"] == codigo and d["sessao"] is None
    estado = salvamento.ler_codigo(codigo)
    d2 = comecar(codigo)
    assert d2["pedido"]["tipo"] == "pergunta"
    assert d2["jogador"]["pokemon"] == estado.pokemon and d2["jogador"]["xp"] == estado.xp


@teste
def api_game_over_e_segunda_chance():
    d = passo(comecar(), "Charmander")
    for _ in range(10):
        if d["fim"]:
            break
        d = passo(d, errada(d))
    assert d["fim"] and d["fim"]["tipo"] == "game_over"
    assert any(e["tipo"] == "resultado" and not e["vitoria"] for e in d["eventos"])

    d = comecar(CODIGO_SEGUNDA_CHANCE)
    for _ in range(10):
        if d["pedido"] and d["pedido"]["tipo"] == "segunda_chance":
            break
        d = passo(d, errada(d))
    assert d["pedido"]["tipo"] == "segunda_chance"
    assert recusa(d, "sim") and recusa(d, 1)
    d = passo(d, True)
    assert d["fim"] is None and d["pedido"]["tipo"] in ("entre", "pergunta")
    assert any(e["tipo"] == "resultado" and e["segunda_chance_usada"] for e in d["eventos"])


@teste
def api_selo_falso_ou_velho_da_404():
    d = comecar()
    for ruim in ("lixo", d["sessao"][:-2] + "xx", None, 5, ""):
        status, _ = servico.responder({"sessao": ruim, "resposta": 0})
        assert status == 404, ruim


@teste
def api_codigo_invalido():
    status, d = servico.novo({"codigo": "PKRN-P42-S05-AGU-PS-0350"})
    assert status == 400 and "Código inválido" in d["erro"]
    assert servico.novo({"codigo": 123})[0] == 400


# ----------------------------------------------------------------------
# Servidores HTTP (porta efêmera)
# ----------------------------------------------------------------------
def requisitar(base, metodo, rota, corpo=None):
    dados = None if corpo is None else json.dumps(corpo).encode()
    req = urllib.request.Request(base + rota, data=dados, method=metodo,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, r.read(), r.headers
    except urllib.error.HTTPError as e:
        return e.code, e.read(), e.headers


def com_servidor(classe, funcao):
    srv = ThreadingHTTPServer(("127.0.0.1", 0), classe)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        funcao(f"http://127.0.0.1:{srv.server_address[1]}")
    finally:
        srv.shutdown()
        srv.server_close()


@teste
def servidor_local_estaticos_e_travessia():
    def corpo(base):
        s, b, h = requisitar(base, "GET", "/")
        assert s == 200 and b"<title>Poke Run</title>" in b and "text/html" in h["Content-Type"]
        for arq in ("app.js", "style.css", "fonts/pokemon_fire_red.woff2"):
            assert requisitar(base, "GET", "/" + arq)[0] == 200, arq
        for ruim in ("/../servidor.py", "/%2e%2e/servidor.py", "/nao-existe", "/public/../main.py"):
            assert requisitar(base, "GET", ruim)[0] == 404, ruim
    com_servidor(servidor.Manipulador, corpo)


@teste
def servidor_local_fluxo_e_erros():
    def corpo(base):
        s, b, _ = requisitar(base, "POST", "/api/jogo", {})
        d = json.loads(b)
        assert s == 200 and d["pedido"]["tipo"] == "inicial" and d["sessao"]
        s, b, _ = requisitar(base, "POST", "/api/jogo", {"sessao": d["sessao"], "resposta": "Nada"})
        assert s == 400
        s, b, _ = requisitar(base, "POST", "/api/jogo", {"sessao": d["sessao"], "resposta": "Pikachu"})
        d = json.loads(b)
        assert s == 200 and d["pedido"]["tipo"] == "pergunta" and "correta" not in b.decode()
        assert requisitar(base, "POST", "/api/jogo", {"sessao": "x", "resposta": 0})[0] == 404
        assert requisitar(base, "POST", "/api/outra", {})[0] == 404
        assert requisitar(base, "POST", "/api/jogo", {"x": "y" * 20000})[0] == 413
        assert requisitar(base, "POST", "/api/jogo", [1])[0] == 400
    com_servidor(servidor.Manipulador, corpo)


@teste
def funcoes_da_vercel_respondem_como_o_servidor_local():
    raiz = str(Path(__file__).parent)
    if raiz not in sys.path:
        sys.path.insert(0, raiz)
    api_jogo = importlib.import_module("api.jogo")

    def corpo(base):
        s, b, _ = requisitar(base, "POST", "/api/jogo", {})
        d = json.loads(b)
        assert s == 200 and d["pedido"]["tipo"] == "inicial"
        s2, b2, _ = requisitar(base, "POST", "/api/jogo", {"sessao": d["sessao"], "resposta": "Eevee"})
        d2 = json.loads(b2)
        assert s2 == 200 and d2["pedido"]["tipo"] == "pergunta"
    com_servidor(api_jogo.handler, corpo)


def main():
    falhas = 0
    for t in TESTES:
        try:
            t()
            print(f"  ok   {t.__name__}")
        except Exception as erro:
            falhas += 1
            print(f"  FALHOU {t.__name__}: {type(erro).__name__}: {erro}")
    print(f"\n{len(TESTES) - falhas}/{len(TESTES)} testes passaram")
    sys.exit(1 if falhas else 0)


if __name__ == "__main__":
    main()