#Roda sem navegador:  python teste_web.py

import json
import random
import re
import sys
import threading
import urllib.error
import urllib.request

import experiencia
import itens as itens_mod
import oponentes
import salvamento
import servidor
import sprites
from jogoweb import Jogo, RespostaInvalida

TESTES = []


def teste(funcao):
    TESTES.append(funcao)
    return funcao


# Código de uma jornada com itens (Pular e Eliminar Opções) e Shiny só no nível 95.
CODIGO_ITENS = "PKRN-C04-S95-0-PE-0150"


def partir(codigo=None, semente=1):
    estado = salvamento.ler_codigo(codigo) if codigo else None
    ui = Jogo(random.Random(semente))
    return ui, ui.iniciar(estado)


# Responde certo até a primeira resposta que não seja uma pergunta; devolve a resposta.
def jogar_ate(ui, dados, parar):
    for _ in range(20000):
        p = dados["pedido"]
        if dados["fim"] or parar(dados):
            return dados
        if p["tipo"] == "pergunta":
            dados = ui.responder(ui.pergunta_atual.correta)
        elif p["tipo"] == "oferta":
            dados = ui.responder(0)
        elif p["tipo"] == "substituir":
            dados = ui.responder(0)
        elif p["tipo"] == "entre":
            dados = ui.responder(False)
        elif p["tipo"] == "segunda_chance":
            dados = ui.responder(False)
        else:
            raise AssertionError(f"pedido inesperado: {p['tipo']}")
    raise AssertionError("jornada não terminou")


def rejeita(ui, resposta):
    try:
        ui.responder(resposta)
    except RespostaInvalida:
        return True
    return False

# Sprites

@teste
def sprites_identificadores_validos_e_unicos():
    especies = oponentes.carregar_pokemon()
    ids = [sprites.identificador(p["nome"]) for p in especies]
    assert all(re.fullmatch(r"[a-z0-9-]+", i) for i in ids), [i for i in ids if not re.fullmatch(r"[a-z0-9-]+", i)]
    assert len(set(ids)) == len(ids), "identificadores repetidos"


@teste
def sprites_nomes_especiais():
    assert sprites.identificador("Nidoran♀") == "nidoran-f"
    assert sprites.identificador("Nidoran♂") == "nidoran-m"
    assert sprites.identificador("Mr. Mime") == "mr-mime"
    assert sprites.identificador("Farfetch'd") == "farfetchd"


@teste
def sprites_urls_frente_costas_e_shiny():
    normal = sprites.urls("Charmander")
    shiny = sprites.urls("Charmander", shiny=True)
    assert normal["frente"].endswith("/anim/normal/charmander.gif")
    assert normal["costas"].endswith("/anim/back-normal/charmander.gif")
    assert shiny["frente"].endswith("/anim/shiny/charmander.gif")
    assert shiny["costas"].endswith("/anim/back-shiny/charmander.gif")


# ----------------------------------------------------------------------
# Jogo (sem navegador)
# ----------------------------------------------------------------------
@teste
def web_primeiro_pedido_e_escolha_do_inicial():
    ui, d = partir()
    p = d["pedido"]
    assert p["tipo"] == "inicial" and len(p["opcoes"]) >= 3
    assert rejeita(ui, "Mewtwo") and rejeita(ui, None) and rejeita(ui, 1)
    d = ui.responder(p["opcoes"][0]["nome"])
    assert d["pedido"]["tipo"] == "pergunta"
    assert d["jogador"]["pokemon"] == p["opcoes"][0]["nome"]


@teste
def web_pergunta_nao_revela_o_gabarito():
    ui, d = partir()
    d = ui.responder(d["pedido"]["opcoes"][0]["nome"])
    texto = json.dumps(d, ensure_ascii=False)
    assert "correta" not in texto


@teste
def web_resposta_invalida_nao_consome_o_pedido():
    ui, d = partir()
    d = ui.responder(d["pedido"]["opcoes"][0]["nome"])
    n = len(d["pedido"]["opcoes"])
    for ruim in (n, -1, True, "0", 1.0, [0], None):
        assert rejeita(ui, ruim), ruim
    d = ui.responder(0)                       # o pedido continua de pé
    assert any(e["tipo"] == "resposta" for e in d["eventos"])


@teste
def web_evento_resposta_traz_o_gabarito():
    ui, d = partir()
    d = ui.responder(d["pedido"]["opcoes"][0]["nome"])
    certa = ui.pergunta_atual.correta
    d = ui.responder(certa)
    ev = [e for e in d["eventos"] if e["tipo"] == "resposta"][0]
    assert ev["acertou"] and ev["correta"] == certa


@teste
def web_itens_pular_e_eliminar():
    ui, d = partir(CODIGO_ITENS)
    p = d["pedido"]
    assert p["tipo"] == "pergunta" and {i["id"] for i in p["itens_usaveis"]} == {"pular", "eliminar_opcoes"}
    d = ui.responder(None)
    assert d["pedido"]["tipo"] == "itens"
    assert rejeita(ui, "segunda_chance")
    d = ui.responder("eliminar_opcoes")
    p = d["pedido"]
    assert p["tipo"] == "pergunta" and len(p["eliminadas"]) == 2
    assert p["itens_usaveis"] == []           # 1 item por batalha
    assert any(e["tipo"] == "item_usado" for e in d["eventos"])
    assert rejeita(ui, p["eliminadas"][0])    # alternativa eliminada
    assert rejeita(ui, None)                  # sem itens, 0 não vale


@teste
def web_jornada_toda_chega_a_vitoria():
    ui, d = partir(None, 3)
    d = ui.responder(d["pedido"]["opcoes"][0]["nome"])
    d = jogar_ate(ui, d, lambda x: False)
    assert d["fim"]["tipo"] == "vitoria"
    assert d["jogador"]["nivel"] == experiencia.NIVEL_MAX
    assert d["fim"]["jogador"]["nivel"] == experiencia.NIVEL_MAX


@teste
def web_oferta_aparece_a_cada_5_niveis():
    ui, d = partir(CODIGO_ITENS, 5)
    d = jogar_ate(ui, d, lambda x: x["pedido"] and x["pedido"]["tipo"] == "oferta")
    p = d["pedido"]
    assert p["tipo"] == "oferta" and p["nivel"] == 5 and not p["pode_manter"]
    assert any(e["tipo"] == "resultado" and e["vitoria"] for e in d["eventos"])
    assert rejeita(ui, None) and rejeita(ui, len(p["opcoes"]))
    d = ui.responder(0)


@teste
def web_salvar_gera_codigo_que_retoma():
    ui, d = partir(CODIGO_ITENS, 7)
    d = jogar_ate(ui, d, lambda x: x["pedido"] and x["pedido"]["tipo"] == "entre")
    p = d["pedido"]
    codigo = p["codigo"]
    assert p["ficha"][0] == ["Pokémon", "Charmander"]
    d = ui.responder(True)
    assert d["fim"]["tipo"] == "salvo" and d["fim"]["codigo"] == codigo
    # retomar: mesmo Pokémon, nível e XP
    estado = salvamento.ler_codigo(codigo)
    ui2, d2 = partir(codigo, 8)
    assert d2["pedido"]["tipo"] == "pergunta"
    assert d2["jogador"]["pokemon"] == estado.pokemon and d2["jogador"]["xp"] == estado.xp


@teste
def web_game_over_e_segunda_chance():
    # Quem erra tudo sem Segunda Chance cai em game_over.
    ui, d = partir(None, 2)
    d = ui.responder(d["pedido"]["opcoes"][0]["nome"])
    for _ in range(10):
        if d["fim"]:
            break
        errada = (ui.pergunta_atual.correta + 1) % len(ui.pergunta_atual.opcoes)
        d = ui.responder(errada)
    assert d["fim"] and d["fim"]["tipo"] == "game_over"
    assert any(e["tipo"] == "resultado" and not e["vitoria"] for e in d["eventos"])
    # Com Segunda Chance (código com o item "S") o jogo oferece antes de acabar.
    ui, d = partir("PKRN-C04-S95-0-S-0150", 2)
    for _ in range(10):
        if d["pedido"] and d["pedido"]["tipo"] == "segunda_chance":
            break
        errada = (ui.pergunta_atual.correta + 1) % len(ui.pergunta_atual.opcoes)
        d = ui.responder(errada)
    assert d["pedido"]["tipo"] == "segunda_chance"
    assert rejeita(ui, "sim") and rejeita(ui, 1)
    d = ui.responder(True)
    assert d["fim"] is None and d["pedido"]["tipo"] in ("entre", "pergunta")
    assert any(e["tipo"] == "resultado" and e["segunda_chance_usada"] for e in d["eventos"])


# ----------------------------------------------------------------------
# Servidor HTTP (porta efêmera)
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


def com_servidor(funcao):
    srv = servidor.criar_servidor("127.0.0.1", 0)
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        funcao(base)
    finally:
        srv.shutdown()
        srv.server_close()


@teste
def servidor_estaticos_e_travessia():
    def corpo(base):
        s, b, h = requisitar(base, "GET", "/")
        assert s == 200 and b"<title>Poke Run</title>" in b and "text/html" in h["Content-Type"]
        for arq in ("app.js", "style.css"):
            assert requisitar(base, "GET", "/" + arq)[0] == 200
        for ruim in ("/../servidor.py", "/%2e%2e/servidor.py", "/nao-existe", "/web/../main.py"):
            assert requisitar(base, "GET", ruim)[0] == 404, ruim
        assert json.loads(requisitar(base, "GET", "/api/saude")[1])["ok"]
    com_servidor(corpo)


@teste
def servidor_codigo_invalido_e_sessao_inexistente():
    def corpo(base):
        s, b, _ = requisitar(base, "POST", "/api/novo", {"codigo": "PKRN-P42-S05-AGU-PS-0350"})
        assert s == 400 and "Código inválido" in json.loads(b)["erro"]
        assert requisitar(base, "POST", "/api/novo", {"codigo": 123})[0] == 400
        assert requisitar(base, "POST", "/api/responder", {"sessao": "x", "resposta": 0})[0] == 404
        assert requisitar(base, "POST", "/api/outra", {})[0] == 404
        s, _, _ = requisitar(base, "POST", "/api/novo", {"x": "y" * 5000})
        assert s == 413
    com_servidor(corpo)


@teste
def servidor_fluxo_completo():
    def corpo(base):
        s, b, _ = requisitar(base, "POST", "/api/novo", {})
        d = json.loads(b)
        assert s == 200 and d["pedido"]["tipo"] == "inicial" and d["sessao"]
        sessao = d["sessao"]
        s, b, _ = requisitar(base, "POST", "/api/responder", {"sessao": sessao, "resposta": "Nada"})
        assert s == 400
        nome = d["pedido"]["opcoes"][0]["nome"]
        s, b, _ = requisitar(base, "POST", "/api/responder", {"sessao": sessao, "resposta": nome})
        d = json.loads(b)
        assert s == 200 and d["pedido"]["tipo"] == "pergunta"
        assert "correta" not in b.decode()
        # sessão com código e fim (game over) removida da lista
        ui = servidor.SESSOES.obter(sessao)
        for _ in range(10):
            errada = (ui.pergunta_atual.correta + 1) % len(ui.pergunta_atual.opcoes)
            s, b, _ = requisitar(base, "POST", "/api/responder", {"sessao": sessao, "resposta": errada})
            d = json.loads(b)
            if d["fim"]:
                break
        assert d["fim"]["tipo"] == "game_over"
        assert requisitar(base, "POST", "/api/responder", {"sessao": sessao, "resposta": 0})[0] == 404
    com_servidor(corpo)


@teste
def servidor_limite_de_sessoes():
    sessoes = servidor.Sessoes(maximo=2)
    uis = [Jogo() for _ in range(3)]
    assert sessoes.criar(uis[0]) and sessoes.criar(uis[1])
    assert sessoes.criar(uis[2]) is None


@teste
def servidor_sessao_parada_expira():
    sessoes = servidor.Sessoes(maximo=5, tempo=0)
    token = sessoes.criar(Jogo())
    threading.Event().wait(0.01)
    sessoes.criar(Jogo())                     # criar dispara a limpeza
    assert sessoes.obter(token) is None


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