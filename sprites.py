# nome do arquivo é o nome do Pokémon em minúsculas ("Charmander" -> "charmander").
# Os poucos nomes que não funcionam assim ficam em ESPECIAIS.

BASE = "https://img.pokemondb.net/sprites/black-white/anim"

# {nome} vira o nome do arquivo do Pokémon.
MODELOS = {
    "frente": BASE + "/normal/{nome}.gif",
    "costas": BASE + "/back-normal/{nome}.gif",
    "frente_shiny": BASE + "/shiny/{nome}.gif",
    "costas_shiny": BASE + "/back-shiny/{nome}.gif",
}

ESPECIAIS = {
    "Nidoran♀": "nidoran-f",
    "Nidoran♂": "nidoran-m",
    "Mr. Mime": "mr-mime",
    "Farfetch'd": "farfetchd",
}


# Nome do arquivo da imagem do Pokémon.
def identificador(nome):
    if nome in ESPECIAIS:
        return ESPECIAIS[nome]
    return nome.lower()


# Endereços de frente e de costas (versão shiny se `shiny`).
def urls(nome, shiny=False):
    arquivo = identificador(nome)
    if shiny:
        return {"frente": MODELOS["frente_shiny"].format(nome=arquivo),
                "costas": MODELOS["costas_shiny"].format(nome=arquivo)}
    return {"frente": MODELOS["frente"].format(nome=arquivo),
            "costas": MODELOS["costas"].format(nome=arquivo)}