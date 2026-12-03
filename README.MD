# PokeRun Web

O **PokeRun Web** é uma ramificação (*fork*) do [PokeRun](https://github.com/art1meireles/PokeRun), o jogo de terminal em Python que mistura **quiz de Pokémon** com mecânicas de **roguelike**. Você escolhe um Pokémon inicial e enfrenta oponentes respondendo perguntas. Cada vitória rende XP, e a meta é chegar ao **nível 100**. Uma derrota (sem proteção) encerra a jornada.

Este projeto mantém as regras do PokeRun, mas é jogado **apenas no navegador**: páginas estáticas mais uma API em Python, pronta para a **Vercel**. Não há versão de terminal aqui; para ela, veja o repositório do PokeRun.

> Estado atual: jogo funcional no navegador, sem dependências externas.

---

## Sumário

- [Requisitos](#requisitos)
- [Como executar](#como-executar)
- [Como jogar](#como-jogar)
- [Como o jogo funciona](#como-o-jogo-funciona)
  - [Batalhas](#batalhas)
  - [Experiência e níveis](#experiência-e-níveis)
  - [Oponentes e dificuldade](#oponentes-e-dificuldade)
  - [Cartas](#cartas)
  - [Itens](#itens)
  - [Pokémon Shiny](#pokémon-shiny)
  - [Salvamento por código](#salvamento-por-código)
- [Hospedagem na Vercel](#hospedagem-na-vercel)
- [Como a versão web funciona](#como-a-versão-web-funciona)
- [Estrutura do projeto](#estrutura-do-projeto)
- [Dados do jogo](#dados-do-jogo)
- [Testes e simulação](#testes-e-simulação)
- [Como contribuir com conteúdo](#como-contribuir-com-conteúdo)

---

## Requisitos

- **Python 3.8 ou superior**
- Nenhuma biblioteca externa: o projeto usa apenas a biblioteca padrão.

## Como executar

Para testar no seu computador:

```bash
git clone <endereço do repositório do PokeRun Web>
cd PokeRunWeb
python servidor.py
```

Depois abra `http://127.0.0.1:8000` no navegador. (Em alguns sistemas o comando é `python3 servidor.py`.)

Para publicar na internet, veja [Hospedagem na Vercel](#hospedagem-na-vercel).

## Como jogar

1. Na tela inicial, clique em **Nova jornada** ou cole um código salvo e clique em **Continuar**.
2. Numa nova jornada, escolha seu Pokémon inicial: Charmander, Squirtle, Bulbasaur, Pikachu ou Eevee.
3. Um oponente é sorteado e a batalha começa. Responda às perguntas clicando na alternativa ou apertando as teclas **1 a 4**.
4. Durante uma pergunta, clique em **Itens** (ou aperte **0**) para abrir o menu de itens, quando você tiver algum utilizável.
5. Ao fim de cada batalha, aperte **Enter** para seguir ou **S** para salvar e sair (o jogo mostra seu código de salvamento).
6. Ao subir de nível, você pode receber cartas e itens (veja abaixo).
7. Chegue ao **nível 100** para vencer. Perder uma batalha normal causa **Game Over**, a menos que você use uma Segunda Chance.

## Como o jogo funciona

### Batalhas

- Cada batalha é uma sequência de perguntas de múltipla escolha (4 alternativas).
- Você **vence com 3 acertos** e **perde com 3 erros**.
- Vencer rende XP; perder encerra a jornada (exceto com Segunda Chance, ou contra um Shiny).
- As perguntas não se repetem dentro de uma dificuldade até o banco daquela faixa esgotar; depois o ciclo recomeça.

### Experiência e níveis

| Regra | Fórmula |
|---|---|
| XP total necessário para o nível *n* | `20 × n × (n − 1)` |
| XP base de uma batalha | `50 + 25 × nível do oponente` |
| XP final | `XP base × (1 + bônus das cartas)`, arredondado para baixo |

O nível máximo é **100**. Uma vitória pode fazer você subir vários níveis de uma vez.

### Oponentes e dificuldade

O oponente é um Pokémon sorteado de `dados/pokemon.json`, com um nível sorteado em duas etapas: primeiro uma **faixa** (com pesos), depois um nível dentro dela. As faixas dependem do seu nível atual, então o desafio acompanha o seu progresso.

Exemplo (jogador nos níveis 1–10): 25% de chance de oponente nível 1–5, 60% nível 6–10 e 15% nível 11–15.

O nível do oponente define a dificuldade base das perguntas:

| Nível do oponente | Dificuldade |
|---|---|
| até 10 | Iniciante |
| 11–25 | Fácil |
| 26–50 | Intermediário |
| 51–75 | Difícil |
| 76–100 | Expert |

Cada pergunta da batalha varia a dificuldade em torno da base: **40%** uma faixa abaixo, **50%** na própria faixa e **10%** uma faixa acima. Nas pontas (Iniciante e Expert) o deslocamento que sairia da escala fica na faixa da ponta.

### Cartas

Cartas são bônus passivos de XP. Você pode carregar **até 3** ao mesmo tempo, e os bônus se **acumulam**.

- **Ofertas:** a cada múltiplo de 5 níveis (exceto o 100) você recebe 3 opções. Cada opção é uma carta, com 10% de chance de ser um item.
- Se já tiver 3 cartas, escolher uma nova **substitui** uma das atuais; você também pode manter tudo como está.
- O jogo tem 24 cartas, entre elas:
  - **Especialistas por tipo** (18 tipos, como Água, Fogo e Planta): +10% de XP contra Pokémon daquele tipo.
  - **XP Extra:** +10% de XP em qualquer batalha.
  - **Estudioso:** +7% de XP em qualquer batalha.
  - **Conhecimento:** +5% de XP em qualquer batalha.
  - **Veterano:** +10% de XP contra oponentes de nível 26 ou mais.
  - **Mestre da Pokédex:** +15% de XP contra oponentes de nível 51 ou mais.
  - **Caçador de Elite:** +20% de XP contra oponentes de nível 76 ou mais.

### Itens

Você pode ter no máximo **1 de cada item**, e usar **no máximo 1 item por batalha**.

| Item | Efeito |
|---|---|
| Pular Pergunta | Troca a pergunta atual por outra, sem contar acerto nem erro. |
| Acerto Garantido | Conta um acerto imediatamente, sem precisar responder. |
| Eliminar Opções | Elimina duas alternativas erradas da pergunta atual. |
| Segunda Chance | Ao perder uma batalha, evita o Game Over (sem ganhar XP). É oferecida automaticamente após a derrota e não vale contra Shiny, que nunca causa Game Over. |

A Segunda Chance também é concedida como item de marco nos níveis **25, 50 e 75** (se você já tiver uma, não ganha outra).

### Pokémon Shiny

- Em cada jornada há **um encontro Shiny garantido**, num nível sorteado entre 10 e 95.
- Depois do garantido, cada batalha tem **1 chance em 128** de ter um Shiny.
- As perguntas contra um Shiny são mais difíceis (60% na faixa do oponente, 20% uma faixa acima, 20% duas faixas acima).
- **Perder para um Shiny nunca causa Game Over**: ele só escapa.
- Ao vencer, você recebe uma **recompensa sorteada** entre carta, item ou XP (5× o XP da batalha). Se carta e item não puderem ser concedidos, o XP vem em dobro (10×).

### Salvamento por código

Entre as batalhas você pode salvar e continuar depois, **em qualquer computador**, com um código de texto, sem arquivos de save. Exemplo:

```
PKRN-P42-S67-AGUFOGXPE-PS-0350
```

| Trecho | Significado |
|---|---|
| `PKRN` | Prefixo fixo |
| `P42` | Pokémon inicial (`P` = Pikachu) e nível (42) |
| `S67` | O Shiny garantido ainda vai aparecer no nível 67 (`SXX` = já apareceu) |
| `AGUFOGXPE` | Cartas, 3 letras cada (Água, Fogo, XP Extra); `0` = nenhuma |
| `PS` | Itens, 1 letra cada (Pular, Segunda Chance); `0` = nenhum |
| `0350` | XP parcial dentro do nível atual |

Letras dos iniciais: `C` Charmander, `S` Squirtle, `B` Bulbasaur, `P` Pikachu, `E` Eevee. Letras dos itens: `P` Pular, `A` Acerto Garantido, `E` Eliminar Opções, `S` Segunda Chance.

Para salvar, aperte **S** entre duas batalhas. Para retomar, escolha **Continuar com código** no menu e cole o código. O leitor ignora maiúsculas/minúsculas, aceita espaços no lugar de traços e recusa códigos inválidos explicando o motivo.

Só o **progresso** é guardado. Os sorteios depois de continuar são novos.

## Hospedagem na Vercel

O site é formado por páginas estáticas (`public/`) e uma função em Python (`api/jogo.py`). Como a Vercel não mantém um processo ligado, o servidor **não guarda nada** entre uma resposta e outra.

1. Suba o projeto para o GitHub e importe o repositório na Vercel (preset **Other**; não precisa de Build Command).
2. Em **Settings → Environment Variables**, crie `POKERUN_SEGREDO` com um texto longo e aleatório (por exemplo, 40 caracteres) e faça um novo deploy. Sem isso, a API responde com erro de configuração.
3. Pronto: a Vercel serve `public/` na raiz do site e `api/jogo.py` em `/api/jogo`.

Guarde o segredo com cuidado: ele protege o estado da jornada. Se você trocar o segredo, as jornadas em andamento deixam de funcionar (os códigos de salvamento continuam valendo).

Para testar localmente sem a Vercel, use `python servidor.py`. Ele faz o mesmo papel das funções de `api/`, com o mesmo código (`api/jogo.py`).

## Como a versão web funciona

- O jogo roda em `jogoweb.py`: a cada resposta, o servidor reconstrói a jornada a partir do estado enviado pelo navegador, avança até a próxima decisão e devolve o novo estado. Quando o jogo precisa de uma escolha, vira um **pedido** (`inicial`, `pergunta`, `itens`, `segunda_chance`, `oferta`, `substituir`, `entre`); o que acontece sem exigir escolha vira **evento** (`resposta`, `resultado`, `level_up`, `item_ganho`...).
- O estado viaja dentro do campo `sessao`: um texto **cifrado e autenticado** (em `api/jogo.py`, só biblioteca padrão). O jogador não consegue ler a alternativa certa nem alterar o estado. A alternativa certa só é enviada depois que a pergunta é respondida.
- A API tem uma única rota JSON, `POST /api/jogo`: sem `sessao` no corpo começa a jornada (`{"codigo": "PKRN-..."}` é opcional); com `sessao` responde (`{"sessao": ..., "resposta": ...}`). Cada resposta traz `eventos`, `pedido`, `fim`, `jogador` e uma `sessao` nova, que deve ser usada na chamada seguinte.
- Como não há nada guardado no servidor, quem guardar uma `sessao` antiga pode reenviá-la e tentar outra resposta à mesma pergunta. O código de salvamento já permite recomeçar de um ponto, então isso não foi tratado como falha. Para impedir, seria preciso um banco de dados.

**Sprites.** `sprites.py` concentra os endereços (por padrão, as animações do site pokemondb.net, versão Black/White). O arquivo de cada Pokémon é o nome em minúsculas; os poucos que fogem disso (`Nidoran♀`, `Nidoran♂`, `Mr. Mime`, `Farfetch'd`) estão em `ESPECIAIS`. Para usar arquivos próprios, troque os endereços em `MODELOS`. Se uma imagem não carregar, a tela mostra uma caixa com o nome do Pokémon.

## Estrutura do projeto

```
PokeRunWeb/
├── api/
│   └── jogo.py       # Função da Vercel: API (POST /api/jogo) + selo do estado
├── public/
│   ├── index.html    # Página única
│   ├── style.css     # Layout para celular e computador
│   ├── app.js        # Telas e atalhos do jogo
│   └── fonts/        # Fonte do jogo
├── jogoweb.py       # A jornada da versão web, passo a passo
├── sprites.py       # Endereços das sprites dos Pokémon
├── servidor.py      # Servidor local para testar (python servidor.py)
├── main.py          # Laço da jornada (usado só pelos testes e pela simulação)
├── batalha.py       # Regras de uma batalha (acertos, erros, itens)
├── jogador.py       # Estado do jogador (Pokémon, XP, cartas, itens)
├── experiencia.py   # Fórmulas de XP e nível
├── oponentes.py     # Sorteio de oponentes, faixas de nível e dificuldades
├── perguntas.py     # Banco de perguntas, sorteio e mistura de dificuldades
├── cartas.py        # Cartas e cálculo de bônus de XP
├── itens.py         # Itens e quais podem ser usados em batalha
├── shiny.py         # Lógica dos encontros Shiny
├── salvamento.py    # Geração e leitura do código de salvamento
├── codigos.py       # Tabelas de letras usadas no código de salvamento
├── teste.py         # Testes das regras e simulação de balanceamento
├── teste_web.py     # Testes da versão web (selo, API e servidores)
└── dados/
    ├── pokemon.json    # Pokémon (iniciais e oponentes) e seus tipos
    ├── perguntas.json  # Perguntas por dificuldade
    ├── cartas.json     # Cartas e seus efeitos
    └── itens.json      # Itens e seus efeitos
```

O jogo no navegador roda em `jogoweb.py`. `main.py` e `batalha.py` guardam as mesmas regras em forma de laço, conversando com um objeto `ui`; o `teste.py` usa um robô no lugar do jogador para validar as regras e simular jornadas. Ao mudar uma regra, atualize os dois lugares.

## Dados do jogo

O conteúdo fica em arquivos JSON na pasta `dados/`, então dá para ampliar o jogo sem mexer no código:

- **`perguntas.json`:** objeto com uma lista por dificuldade (`iniciante`, `facil`, `intermediario`, `dificil`, `expert`). Cada pergunta tem `pergunta`, `resposta` e uma lista `erradas` com 3 alternativas. Hoje são mais de 2.500 perguntas.
- **`pokemon.json`:** lista de Pokémon com `nome` e `tipos`. Os marcados com `"inicial": true` aparecem na escolha inicial.
- **`cartas.json`** e **`itens.json`:** `id`, `nome`, `descricao` e `efeito`.

## Testes e simulação

O arquivo `teste.py` (feito com auxílio de IA) valida os dados e as regras do jogo (XP, tabelas de oponentes, batalhas, itens, cartas, Shiny e salvamento). Em seguida ele roda uma simulação de jornadas com robôs para calibrar o equilíbrio de dificuldade.

```bash
python teste.py                    # testes + simulação
python teste.py --sem-simulacao    # só os testes
python teste.py --jornadas 100 --seed 7
```

Também é possível conferir se as tabelas de `codigos.py` batem com os JSON:

```bash
python codigos.py
```

A versão web tem testes próprios, que rodam sem navegador:

```bash
python teste_web.py
```

## Como contribuir com conteúdo

- **Nova pergunta:** adicione um item na dificuldade certa em `dados/perguntas.json`.
- **Novo Pokémon oponente:** adicione em `dados/pokemon.json` (confira se o nome em minúsculas é o nome do arquivo da sprite; se não for, inclua em `ESPECIAIS` no `sprites.py`).
- **Nova carta ou item:** inclua no JSON correspondente **e** registre uma letra (item) ou três letras (carta) em `codigos.py`. Sem isso o jogo se recusa a iniciar, já que `salvamento.py` valida as tabelas ao importar.

Depois rode `python teste.py` (e `python teste_web.py`) para garantir que nada quebrou.