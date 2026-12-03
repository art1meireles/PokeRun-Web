"""Jogo para a versão web, passo a passo e sem guardar nada no servidor.

Cada resposta do navegador cria um `Jogo` a partir do estado que veio junto (ver
selo.py), avança até a próxima decisão e devolve o novo estado. O resultado é:

  {"eventos": [...], "pedido": {...} ou None, "fim": {...} ou None, "jogador": {...}}

  pedido  = o que o jogador precisa decidir agora (tipo: inicial, pergunta, itens,
            segunda_chance, oferta, substituir, entre)
  evento  = algo que aconteceu e deve ser mostrado (resposta, resultado, level_up...)

As regras são as mesmas de main.py e batalha.py, escritas aqui em sequência simples.
Tudo o que precisa sobreviver entre duas respostas está em `dados()` / `restaurar()`.
"""

import json
import random
from pathlib import Path

import cartas as cartas_mod
import experiencia
import itens as itens_mod
import oponentes
import salvamento
import shiny as shiny_mod
import sprites
from jogador import Jogador
from perguntas import ORDEM, MISTURA_NORMAL, MISTURA_SHINY, Pergunta

ACERTOS_PARA_VENCER = 3
ERROS_PARA_PERDER = 3
ITENS_POR_NIVEL = {25: "segunda_chance", 50: "segunda_chance", 75: "segunda_chance"}

_PERGUNTAS = None


# Resposta fora do que o pedido aceita (o jogo continua esperando).
class RespostaInvalida(ValueError):
    pass


# ----------------------------------------------------------------------
# Funções pequenas que montam dados para o navegador
# ----------------------------------------------------------------------
def dados_carta(cid):
    c = cartas_mod.CARTAS[cid]
    return {"id": cid, "nome": c["nome"], "descricao": c["descricao"]}


def dados_item(iid):
    i = itens_mod.ITENS[iid]
    return {"id": iid, "nome": i["nome"], "descricao": i["descricao"]}


def dados_jogador(jogador):
    nivel = jogador.nivel
    base = experiencia.xp_para_nivel(nivel)
    limite = None
    if nivel < experiencia.NIVEL_MAX:
        limite = experiencia.xp_para_nivel(nivel + 1) - base
    return {
        "pokemon": jogador.pokemon,
        "sprite": sprites.urls(jogador.pokemon)["costas"],
        "nivel": nivel,
        "xp": jogador.xp,
        "xp_parcial": jogador.xp - base,
        "xp_limite": limite,
        "cartas": [dados_carta(c) for c in jogador.cartas],
        "itens": [dados_item(i) for i in jogador.itens],
    }


def dados_oponente(oponente):
    return {
        "nome": oponente.nome,
        "tipos": list(oponente.tipos),
        "nivel": oponente.nivel,
        "shiny": oponente.shiny,
        "dificuldade": oponentes.NOMES_DIFICULDADE[oponente.dificuldade],
        "sprite": sprites.urls(oponente.nome, oponente.shiny)["frente"],
    }


# Número inteiro de verdade (True e False não valem).
def eh_inteiro(valor, minimo, maximo):
    return type(valor) is int and minimo <= valor <= maximo


# Perguntas de dados/perguntas.json (lidas uma vez).
def perguntas():
    global _PERGUNTAS
    if _PERGUNTAS is None:
        with open(Path(__file__).parent / "dados" / "perguntas.json", encoding="utf-8") as f:
            _PERGUNTAS = json.load(f)
    return _PERGUNTAS


# Monta a pergunta de índice `indice` da dificuldade. `ordem` diz em que ordem ficam as
# alternativas: ordem[k] = 0 é a resposta certa, 1 a 3 são as erradas.
def montar_pergunta(dificuldade, indice, ordem):
    item = perguntas()[dificuldade][indice]
    base = [item["resposta"]] + list(item["erradas"])
    opcoes = [base[k] for k in ordem]
    return Pergunta(texto=item["pergunta"], opcoes=opcoes, correta=ordem.index(0),
                    dificuldade=dificuldade, chave=(dificuldade, indice))


# Sorteia as opções de uma oferta: pares ("carta" ou "item", id).
def sortear_oferta(jogador, rng):
    cartas_disp = [c for c in cartas_mod.CARTAS if c not in jogador.cartas]
    itens_disp = itens_mod.disponiveis(jogador.itens)
    opcoes = []
    for _ in range(cartas_mod.OPCOES_POR_SORTEIO):
        quer_item = rng.randrange(100) < itens_mod.CHANCE_ITEM_NA_OFERTA
        if itens_disp and (quer_item or not cartas_disp):
            escolhido = rng.choice(itens_disp)
            itens_disp.remove(escolhido)
            opcoes.append(("item", escolhido))
        elif cartas_disp:
            escolhido = rng.choice(cartas_disp)
            cartas_disp.remove(escolhido)
            opcoes.append(("carta", escolhido))
    return opcoes


# ----------------------------------------------------------------------
# A jornada
# ----------------------------------------------------------------------
class Jogo:
    def __init__(self, rng=None):
        self.rng = rng or random.Random()

        self.etapa = None            # onde estamos: o tipo do pedido atual
        self.pedido = None           # o que o cliente vê
        self.eventos = []
        self.fim = None
        self.codigo = None           # código de salvamento da última pausa entre batalhas
        self.iniciais = [p for p in oponentes.carregar_pokemon() if p.get("inicial")]

        self.jogador = None
        self.controle_shiny = None

        # batalha atual
        self.oponente = None
        self.oponente_dados = None
        self.pergunta_atual = None
        self.ordem_atual = None      # ordem das alternativas da pergunta atual (ver montar_pergunta)
        self.eliminadas = set()
        self.acertos = 0
        self.erros = 0
        self.item_usado = None
        self.nivel_antes = 1
        self.usadas = {}             # perguntas já sorteadas: dificuldade -> máscara de bits

        # recompensas por subir de nível
        self.niveis = []             # níveis conquistados que ainda falta tratar
        self.nivel_oferta = None
        self.oferta = []
        self.carta_nova = None

    # ------------------------------------------------------------------
    # Estado que viaja com o navegador
    # ------------------------------------------------------------------
    # Tudo o que é preciso guardar, só com listas, números e textos.
    def dados(self):
        d = {
            "etapa": self.etapa,
            "codigo": self.codigo,
            "acertos": self.acertos,
            "erros": self.erros,
            "item_usado": self.item_usado,
            "nivel_antes": self.nivel_antes,
            "eliminadas": sorted(self.eliminadas),
            "usadas": {dif: format(mascara, "x") for dif, mascara in self.usadas.items()},
            "niveis": list(self.niveis),
            "nivel_oferta": self.nivel_oferta,
            "oferta": [list(par) for par in self.oferta],
            "carta_nova": self.carta_nova,
            "jogador": None,
            "shiny": None,
            "oponente": None,
            "pergunta": None,
        }
        if self.jogador:
            d["jogador"] = {"pokemon": self.jogador.pokemon, "xp": self.jogador.xp,
                            "cartas": list(self.jogador.cartas), "itens": list(self.jogador.itens)}
        if self.controle_shiny:
            d["shiny"] = {"nivel": self.controle_shiny.nivel_garantido,
                          "ocorreu": self.controle_shiny.garantido_ocorreu}
        if self.oponente:
            d["oponente"] = {"nome": self.oponente.nome, "tipos": list(self.oponente.tipos),
                             "nivel": self.oponente.nivel, "shiny": self.oponente.shiny}
        if self.pergunta_atual:
            d["pergunta"] = {"dificuldade": self.pergunta_atual.dificuldade,
                             "indice": self.pergunta_atual.chave[1], "ordem": self.ordem_atual}
        return d

    # Refaz um Jogo a partir de `dados()`.
    @classmethod
    def restaurar(cls, d, rng=None):
        jogo = cls(rng)
        jogo.etapa = d["etapa"]
        jogo.codigo = d["codigo"]
        jogo.acertos = d["acertos"]
        jogo.erros = d["erros"]
        jogo.item_usado = d["item_usado"]
        jogo.nivel_antes = d["nivel_antes"]
        jogo.eliminadas = set(d["eliminadas"])
        jogo.usadas = {dif: int(texto, 16) for dif, texto in d["usadas"].items()}
        jogo.niveis = list(d["niveis"])
        jogo.nivel_oferta = d["nivel_oferta"]
        jogo.oferta = [tuple(par) for par in d["oferta"]]
        jogo.carta_nova = d["carta_nova"]

        if d["jogador"]:
            j = d["jogador"]
            jogo.jogador = Jogador(j["pokemon"], j["xp"], list(j["cartas"]), list(j["itens"]))
        if d["shiny"]:
            jogo.controle_shiny = shiny_mod.ControleShiny(jogo.rng, d["shiny"]["nivel"], d["shiny"]["ocorreu"])
        if d["oponente"]:
            o = d["oponente"]
            jogo.oponente = oponentes.Oponente(o["nome"], list(o["tipos"]), o["nivel"], o["shiny"])
            jogo.oponente_dados = dados_oponente(jogo.oponente)
        if d["pergunta"]:
            p = d["pergunta"]
            jogo.ordem_atual = list(p["ordem"])
            jogo.pergunta_atual = montar_pergunta(p["dificuldade"], p["indice"], jogo.ordem_atual)
        return jogo

    # --- começar ---
    # `estado` vem de salvamento.ler_codigo (jornada salva) ou é None (jornada nova).
    def iniciar(self, estado=None):
        if estado is None:
            self.controle_shiny = shiny_mod.ControleShiny(self.rng)
            self.pedir_inicial()
        else:
            self.jogador = Jogador(estado.pokemon, estado.xp, list(estado.cartas), list(estado.itens))
            self.controle_shiny = shiny_mod.ControleShiny(self.rng, estado.shiny_nivel, estado.shiny_ocorreu)
            self.nova_batalha()
        return self.saida()

    # --- receber uma resposta do jogador ---
    def responder(self, resposta):
        if self.etapa is None:
            raise RespostaInvalida("não há nada esperando resposta agora")

        if self.etapa == "inicial":
            self.responder_inicial(resposta)
        elif self.etapa == "pergunta":
            self.responder_pergunta(resposta)
        elif self.etapa == "itens":
            self.responder_itens(resposta)
        elif self.etapa == "segunda_chance":
            self.responder_segunda_chance(resposta)
        elif self.etapa == "oferta":
            self.responder_oferta(resposta)
        elif self.etapa == "substituir":
            self.responder_substituir(resposta)
        elif self.etapa == "entre":
            self.responder_entre(resposta)
        return self.saida()

    # Monta a resposta para o cliente e esvazia os eventos.
    def saida(self):
        resposta = {
            "eventos": self.eventos,
            "pedido": self.pedido,
            "fim": self.fim,
            "jogador": dados_jogador(self.jogador) if self.jogador else None,
        }
        self.eventos = []
        return resposta

    def evento(self, tipo, **dados):
        self.eventos.append({"tipo": tipo, **dados})

    # Dados da cena de batalha, que vão junto de vários pedidos.
    def cena(self):
        return {
            "oponente": self.oponente_dados,
            "jogador": dados_jogador(self.jogador),
            "acertos": self.acertos,
            "erros": self.erros,
        }

    # ------------------------------------------------------------------
    # Escolha do inicial
    # ------------------------------------------------------------------
    def pedir_inicial(self):
        opcoes = []
        for p in self.iniciais:
            opcoes.append({"nome": p["nome"], "tipos": list(p["tipos"]),
                           "sprite": sprites.urls(p["nome"])["frente"]})
        self.etapa = "inicial"
        self.pedido = {"tipo": "inicial", "opcoes": opcoes}

    def responder_inicial(self, resposta):
        nomes = [p["nome"] for p in self.iniciais]
        if resposta not in nomes:
            raise RespostaInvalida("escolha um dos Pokémon da lista")
        self.jogador = Jogador(resposta)
        self.nova_batalha()

    # ------------------------------------------------------------------
    # Batalha
    # ------------------------------------------------------------------
    def nova_batalha(self):
        self.oponente = oponentes.sortear_oponente(self.jogador.nivel, self.rng)
        if self.controle_shiny.deve_aparecer(self.jogador.nivel, self.rng):
            self.oponente.shiny = True
            self.evento("shiny", nome=self.oponente.nome)
        self.oponente_dados = dados_oponente(self.oponente)
        self.nivel_antes = self.jogador.nivel
        self.acertos = 0
        self.erros = 0
        self.item_usado = None
        self.sortear_pergunta()
        self.pedir_pergunta()

    # Dificuldade da pergunta: a do oponente, com uma mistura de mais fáceis e mais difíceis.
    def sortear_dificuldade(self):
        if self.oponente.shiny:
            mistura = MISTURA_SHINY
        else:
            mistura = MISTURA_NORMAL
        i = ORDEM.index(self.oponente.dificuldade)
        indices = [min(max(i + d, 0), len(ORDEM) - 1) for d in mistura]
        escolhida = self.rng.choices(indices, weights=list(mistura.values()), k=1)[0]
        return ORDEM[escolhida]

    # Sorteia uma pergunta nova, sem repetir até esgotar o banco da dificuldade.
    def sortear_pergunta(self):
        dificuldade = self.sortear_dificuldade()
        total = len(perguntas()[dificuldade])
        mascara = self.usadas.get(dificuldade, 0)
        restantes = [i for i in range(total) if not (mascara >> i) & 1]
        if not restantes:
            mascara = 0
            restantes = list(range(total))
        indice = self.rng.choice(restantes)
        self.usadas[dificuldade] = mascara | (1 << indice)

        self.ordem_atual = [0, 1, 2, 3]
        self.rng.shuffle(self.ordem_atual)
        self.pergunta_atual = montar_pergunta(dificuldade, indice, self.ordem_atual)
        self.eliminadas = set()

    # Itens que o jogador pode usar agora (só 1 por batalha).
    def itens_usaveis(self):
        if self.item_usado:
            return []
        return itens_mod.usaveis_em_batalha(self.jogador.itens)

    def pedir_pergunta(self):
        p = self.pergunta_atual
        self.etapa = "pergunta"
        self.pedido = {
            "tipo": "pergunta",
            "texto": p.texto,
            "opcoes": list(p.opcoes),
            "eliminadas": sorted(self.eliminadas),
            "itens_usaveis": [dados_item(i) for i in self.itens_usaveis()],
            "batalha": self.cena(),
        }

    def responder_pergunta(self, resposta):
        p = self.pergunta_atual

        # null = abrir o menu de itens
        if resposta is None:
            if not self.itens_usaveis():
                raise RespostaInvalida("você não tem itens para usar")
            self.etapa = "itens"
            self.pedido = {"tipo": "itens", "batalha": self.cena(),
                           "itens": [dados_item(i) for i in self.itens_usaveis()]}
            return

        if not eh_inteiro(resposta, 0, len(p.opcoes) - 1):
            raise RespostaInvalida("alternativa inválida")
        if resposta in self.eliminadas:
            raise RespostaInvalida("essa alternativa foi eliminada")

        acertou = resposta == p.correta
        if acertou:
            self.acertos += 1
        else:
            self.erros += 1
        self.evento("resposta", acertou=acertou, correta=p.correta, texto_correta=p.opcoes[p.correta])
        self.proximo_passo_da_batalha()

    def responder_itens(self, resposta):
        usaveis = self.itens_usaveis()
        if resposta is None:                      # voltou sem usar nada
            self.pedir_pergunta()
            return
        if resposta not in usaveis:
            raise RespostaInvalida("item indisponível")

        self.jogador.usar_item(resposta)
        self.item_usado = resposta
        self.evento("item_usado", item=dados_item(resposta))
        efeito = itens_mod.ITENS[resposta]["efeito"]

        if efeito["tipo"] == "pular":
            self.sortear_pergunta()
            self.pedir_pergunta()
        elif efeito["tipo"] == "acerto_garantido":
            self.acertos += 1
            self.proximo_passo_da_batalha()
        elif efeito["tipo"] == "eliminar_opcoes":
            self.eliminadas = self.sortear_eliminadas(efeito["quantidade"])
            self.pedir_pergunta()

    # Índices de alternativas erradas a esconder (item Eliminar Opções).
    def sortear_eliminadas(self, quantidade):
        p = self.pergunta_atual
        erradas = [i for i in range(len(p.opcoes)) if i != p.correta]
        return set(self.rng.sample(erradas, min(quantidade, len(erradas))))

    # Depois de uma resposta: a batalha acabou ou vem outra pergunta?
    def proximo_passo_da_batalha(self):
        if self.acertos >= ACERTOS_PARA_VENCER:
            self.concluir_batalha(False)
        elif self.erros >= ERROS_PARA_PERDER:
            # Perdeu. Com Segunda Chance (e sem ser Shiny) o jogador decide se usa.
            if not self.oponente.shiny and self.jogador.tem_item("segunda_chance"):
                self.etapa = "segunda_chance"
                self.pedido = {"tipo": "segunda_chance", "batalha": self.cena()}
            else:
                self.concluir_batalha(False)
        else:
            self.sortear_pergunta()
            self.pedir_pergunta()

    def responder_segunda_chance(self, resposta):
        if type(resposta) is not bool:
            raise RespostaInvalida("responda sim ou não")
        if resposta:
            self.jogador.usar_item("segunda_chance")
        self.concluir_batalha(resposta)

    # ------------------------------------------------------------------
    # Fim da batalha: XP, recompensas e o que vem depois
    # ------------------------------------------------------------------
    def concluir_batalha(self, segunda_chance_usada):
        vitoria = self.acertos >= ACERTOS_PARA_VENCER
        xp = 0
        if vitoria:
            base = experiencia.xp_base(self.oponente.nivel)
            bonus = cartas_mod.bonus_xp_pct(self.jogador.cartas, self.oponente)
            xp = experiencia.aplicar_bonus(base, bonus)

        xp_mostrado = 0 if self.oponente.shiny else xp
        self.evento("resultado", vitoria=vitoria, acertos=self.acertos, erros=self.erros,
                    segunda_chance_usada=segunda_chance_usada, xp_ganho=xp_mostrado,
                    nivel_antes=self.nivel_antes, oponente=self.oponente_dados)

        if vitoria and self.oponente.shiny:
            self.recompensa_shiny(xp)               # pode dar níveis
        elif vitoria:
            self.niveis = self.jogador.ganhar_xp(xp)
        elif not self.oponente.shiny and not segunda_chance_usada:
            self.terminar("game_over")              # perder sem Segunda Chance acaba a jornada
            return
        self.tratar_niveis()

    # Vencer um Shiny dá uma carta, um item ou XP (sorteado entre o que for possível).
    def recompensa_shiny(self, xp_batalha):
        j = self.jogador
        cartas_disp = [c for c in cartas_mod.CARTAS if c not in j.cartas]
        pode_carta = len(j.cartas) < cartas_mod.MAX_CARTAS and len(cartas_disp) > 0
        itens_disp = itens_mod.disponiveis(j.itens)

        tipos = ["xp"]
        if pode_carta:
            tipos.append("carta")
        if itens_disp:
            tipos.append("item")

        if tipos == ["xp"]:
            tipo = "xp"
            mult = shiny_mod.MULT_XP_UNICA_OPCAO
        else:
            tipo = self.rng.choice(tipos)
            mult = shiny_mod.MULT_XP

        if tipo == "carta":
            ident = self.rng.choice(cartas_disp)
            j.cartas.append(ident)
            self.evento("recompensa_shiny", recompensa="carta", **dados_carta(ident))
        elif tipo == "item":
            ident = self.rng.choice(itens_disp)
            j.dar_item(ident)
            self.evento("recompensa_shiny", recompensa="item", **dados_item(ident))
        else:
            xp = xp_batalha * mult
            self.evento("recompensa_shiny", recompensa="xp", xp=xp)
            self.niveis = j.ganhar_xp(xp)

    # Trata os níveis conquistados, um por vez. Para numa oferta e continua depois dela.
    def tratar_niveis(self):
        while len(self.niveis) > 0:
            nivel = self.niveis.pop(0)
            self.nivel_oferta = nivel
            self.evento("level_up", nivel=nivel)

            if nivel in ITENS_POR_NIVEL:
                if self.jogador.dar_item(ITENS_POR_NIVEL[nivel]):
                    self.evento("item_ganho", item=dados_item(ITENS_POR_NIVEL[nivel]))
                else:
                    self.evento("mensagem", texto="Você já possui esse item; o do nível não foi concedido.")

            if nivel % 5 == 0 and nivel < experiencia.NIVEL_MAX:
                self.oferta = sortear_oferta(self.jogador, self.rng)
                if len(self.oferta) > 0:
                    self.pedir_oferta()
                    return                          # espera a escolha do jogador
        self.depois_da_batalha()

    def depois_da_batalha(self):
        if self.jogador.nivel >= experiencia.NIVEL_MAX:
            self.terminar("vitoria")
            return
        codigo = salvamento.gerar_codigo(self.jogador, self.controle_shiny)
        self.codigo = codigo
        self.etapa = "entre"
        self.pedido = {
            "tipo": "entre",
            "codigo": codigo,
            "ficha": [list(par) for par in salvamento.ficha(salvamento.ler_codigo(codigo))],
            "jogador": dados_jogador(self.jogador),
        }

    # ------------------------------------------------------------------
    # Oferta de nível
    # ------------------------------------------------------------------
    def pedir_oferta(self):
        opcoes = []
        for tipo, ident in self.oferta:
            if tipo == "carta":
                dados = dados_carta(ident)
            else:
                dados = dados_item(ident)
            opcoes.append({"tipo": tipo, **dados})
        self.etapa = "oferta"
        self.pedido = {
            "tipo": "oferta",
            "nivel": self.nivel_oferta,
            "opcoes": opcoes,
            "pode_manter": self.cartas_cheias(),
            "max_cartas": cartas_mod.MAX_CARTAS,
            "jogador": dados_jogador(self.jogador),
        }

    def cartas_cheias(self):
        return len(self.jogador.cartas) >= cartas_mod.MAX_CARTAS

    def responder_oferta(self, resposta):
        # null (manter as cartas) só vale com as cartas cheias
        if resposta is None:
            if not self.cartas_cheias():
                raise RespostaInvalida("escolha uma das opções")
            self.tratar_niveis()
            return
        if not eh_inteiro(resposta, 0, len(self.oferta) - 1):
            raise RespostaInvalida("opção inválida")

        tipo, ident = self.oferta[resposta]
        if tipo == "item":
            self.jogador.dar_item(ident)
            self.evento("item_ganho", item=dados_item(ident))
        elif not self.cartas_cheias():
            self.jogador.cartas.append(ident)
        else:
            # cartas cheias: o jogador escolhe qual sai
            self.carta_nova = ident
            self.etapa = "substituir"
            self.pedido = {"tipo": "substituir",
                           "cartas": [dados_carta(c) for c in self.jogador.cartas]}
            return
        self.tratar_niveis()

    def responder_substituir(self, resposta):
        if not eh_inteiro(resposta, 0, len(self.jogador.cartas) - 1):
            raise RespostaInvalida("carta inválida")
        self.jogador.cartas[resposta] = self.carta_nova
        self.tratar_niveis()

    # ------------------------------------------------------------------
    # Entre batalhas e fim
    # ------------------------------------------------------------------
    def responder_entre(self, resposta):
        if type(resposta) is not bool:
            raise RespostaInvalida("responda continuar ou salvar")
        if resposta:
            self.terminar("salvo")
        else:
            self.nova_batalha()

    def terminar(self, tipo):
        self.etapa = None
        self.pedido = None
        self.fim = {
            "tipo": tipo,
            "jogador": dados_jogador(self.jogador),
            "oponente": self.oponente_dados,
            "codigo": self.codigo if tipo == "salvo" else None,
        }