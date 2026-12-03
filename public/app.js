var app = document.getElementById("app");
var sessao = null;      // estado da jornada, lacrado pelo servidor
var teclas = {};        // atalhos da tela atual: tecla -> função
var travado = false;    // true enquanto espera o servidor ou mostra o certo/errado

// Troca símbolos como < e & para o texto não virar HTML.
function limpar(texto) {
  texto = String(texto);
  texto = texto.split("&").join("&amp;");
  texto = texto.split("<").join("&lt;");
  texto = texto.split(">").join("&gt;");
  texto = texto.split('"').join("&quot;");
  return texto;
}

// Mostra uma mensagem rápida no alto da tela.
function aviso(texto, erro) {
  var div = document.createElement("div");
  div.className = "aviso";
  if (erro) {
    div.className = "aviso erro";
  }
  div.textContent = texto;
  document.getElementById("avisos").appendChild(div);
  setTimeout(function () { div.remove(); }, 5600);
}

// Imagem do Pokémon. Se não carregar, aparece uma caixa com o nome.
function sprite(url, nome, classe) {
  return '<div class="sprite ' + classe + '"><img src="' + limpar(url) + '" alt="' + limpar(nome) + '">' +
    '<div class="ph">' + limpar(nome) + '</div></div>';
}
document.addEventListener("error", function (e) {
  var img = e.target;
  if (img.tagName == "IMG" && img.parentElement.className.indexOf("sprite") >= 0) {
    img.style.display = "none";
    img.parentElement.className += " falhou";
  }
}, true);

// Desenha uma tela. `atalhos` diz o que cada tecla faz nela.
function mostrar(html, atalhos) {
  app.innerHTML = html;
  teclas = atalhos || {};
  window.scrollTo(0, 0);
}

// Liga um clique ao elemento de id `id` (ignorado enquanto trava).
function clicar(id, funcao) {
  document.getElementById(id).addEventListener("click", function () {
    if (!travado) {
      funcao();
    }
  });
}

// Liga o clique de todos os elementos de uma classe; a função recebe a posição (0, 1, 2...).
function clicarTodos(classe, funcao) {
  var lista = app.getElementsByClassName(classe);
  for (let i = 0; i < lista.length; i++) {
    lista[i].addEventListener("click", function () {
      if (!travado) {
        funcao(i);
      }
    });
  }
}

document.addEventListener("keydown", function (e) {
  if (travado || e.ctrlKey || e.metaKey || e.altKey) {
    return;
  }
  var alvo = e.target.tagName;
  if (alvo == "INPUT") {
    return;
  }
  // num botão focado o Enter já clica sozinho
  if (alvo == "BUTTON" && (e.key == "Enter" || e.key == " ")) {
    return;
  }
  var funcao = teclas[e.key.toLowerCase()];
  if (funcao) {
    e.preventDefault();
    funcao();
  }
});

function formatar(numero) {
  return Number(numero).toLocaleString("pt-BR");
}

function porcentagemXp(jogador) {
  if (!jogador.xp_limite) {
    return 100;
  }
  return Math.round(100 * jogador.xp_parcial / jogador.xp_limite);
}


// falar com o servidor

// Manda um POST em JSON. Devolve {ok, status, dados}.
async function chamar(rota, corpo) {
  travado = true;
  document.body.classList.add("ocupado");
  var resultado;
  try {
    var r = await fetch(rota, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(corpo)
    });
    var dados = {};
    try {
      dados = await r.json();
    } catch (e) {
      dados = {};
    }
    resultado = { ok: r.ok, status: r.status, dados: dados };
  } catch (e) {
    resultado = { ok: false, status: 0, dados: { erro: "Sem conexão com o servidor." } };
  }
  document.body.classList.remove("ocupado");
  travado = false;
  return resultado;
}

// Começa uma jornada nova (ou continua a do código). Devolve o texto do erro, se houver.
async function novaJornada(codigo) {
  var corpo = {};
  if (codigo) {
    corpo = { codigo: codigo };
  }
  var r = await chamar("/api/jogo", corpo);
  if (!r.ok) {
    return r.dados.erro || "Não foi possível começar (erro " + r.status + ").";
  }
  sessao = r.dados.sessao;
  await receber(r.dados, null, null);
  return "";
}

// Manda a resposta do jogador. `pedidoRespondido` e `escolha` servem para mostrar o certo/errado.
async function enviar(resposta, pedidoRespondido, escolha) {
  var r = await chamar("/api/jogo", { sessao: sessao, resposta: resposta });
  if (!r.ok) {
    if (r.status == 404) {
      aviso("A sessão expirou. Comece de novo.", true);
      sessao = null;
      telaInicio();
    } else {
      aviso(r.dados.erro || "Algo deu errado.", true);
    }
    return;
  }
  sessao = r.dados.sessao;    // o estado mudou: a próxima chamada usa o novo
  await receber(r.dados, pedidoRespondido, escolha);
}


// ---------------------------------------------------------------- o que fazer com cada resposta

// Procura o primeiro evento de um tipo (ou null).
function acharEvento(dados, tipo) {
  for (var i = 0; i < dados.eventos.length; i++) {
    if (dados.eventos[i].tipo == tipo) {
      return dados.eventos[i];
    }
  }
  return null;
}

// Lista todos os eventos de um tipo.
function listarEventos(dados, tipo) {
  var lista = [];
  for (var i = 0; i < dados.eventos.length; i++) {
    if (dados.eventos[i].tipo == tipo) {
      lista.push(dados.eventos[i]);
    }
  }
  return lista;
}

async function receber(dados, pedidoRespondido, escolha) {
  if (dados.erro) {
    telaErro(dados.erro);
    return;
  }

  // Depois de responder uma pergunta, mostra se acertou antes de seguir.
  var resposta = acharEvento(dados, "resposta");
  if (resposta && pedidoRespondido && pedidoRespondido.tipo == "pergunta") {
    travado = true;
    telaPergunta(pedidoRespondido, { escolha: escolha, acertou: resposta.acertou,
                                     correta: resposta.correta, texto_correta: resposta.texto_correta });
    await new Promise(function (ok) { setTimeout(ok, 1100); });
    travado = false;
  }

  if (acharEvento(dados, "resultado")) {
    telaResultado(dados);
  } else {
    seguir(dados, true);
  }
}

// Mostra os avisos dos eventos e depois a tela do pedido (ou o fim da jornada).
function seguir(dados, comAvisos) {
  if (comAvisos) {
    for (var i = 0; i < dados.eventos.length; i++) {
      var e = dados.eventos[i];
      if (e.tipo == "item_usado") {
        aviso("Você usou " + e.item.nome + ".");
      } else if (e.tipo == "item_ganho") {
        aviso("Novo item: " + e.item.nome + ".");
      } else if (e.tipo == "level_up") {
        aviso("Nível " + e.nivel + "!");
      } else if (e.tipo == "mensagem") {
        aviso(e.texto);
      } else if (e.tipo == "recompensa_shiny") {
        aviso(textoShiny(e));
      }
    }
  }

  if (dados.fim) {
    telaFim(dados.fim);
    return;
  }

  var p = dados.pedido;
  if (!p) {
    telaErro("O jogo parou sem pedir nada.");
  } else if (p.tipo == "inicial") {
    telaInicial(p);
  } else if (p.tipo == "pergunta") {
    telaPergunta(p, null);
  } else if (p.tipo == "itens") {
    telaItens(p);
  } else if (p.tipo == "segunda_chance") {
    telaSegundaChance(p);
  } else if (p.tipo == "oferta") {
    telaOferta(p);
  } else if (p.tipo == "substituir") {
    telaSubstituir(p);
  } else if (p.tipo == "entre") {
    telaEntre(p);
  } else {
    telaErro("Pedido desconhecido.");
  }
}

function textoShiny(e) {
  if (e.recompensa == "carta") {
    return "Recompensa Shiny: carta " + e.nome + "!";
  }
  if (e.recompensa == "item") {
    return "Recompensa Shiny: item " + e.nome + "!";
  }
  return "Recompensa Shiny: " + formatar(e.xp) + " XP!";
}


// ---------------------------------------------------------------- tela inicial

function telaInicio() {
  mostrar(
    '<div class="tela inicio"><div class="miolo">' +
    '  <div class="col-titulo">' +
    '    <div><div class="sub">O QUIZ DOS TREINADORES</div><h1>POKE<br>RUN</h1></div>' +
    '    <div class="painel como">' +
    '      <div><b>3 acertos</b> vencem a batalha</div>' +
    '      <div><b>3 erros</b> encerram a jornada</div>' +
    '      <div>Suba do nível <b>1 ao 100</b></div>' +
    '    </div>' +
    '  </div>' +
    '  <div class="col-acoes">' +
    '    <button class="botao primario" id="novo">NOVA JORNADA</button>' +
    '    <form class="painel codigo-form" id="form">' +
    '      <label for="codigo">Continuar com um código salvo</label>' +
    '      <input id="codigo" autocomplete="off" spellcheck="false" placeholder="PKRN-C10-S67-FOG-E-0295">' +
    '      <div id="erro"></div>' +
    '      <button class="botao azul" type="submit">CONTINUAR</button>' +
    '    </form>' +
    '    <div class="rodape suave">Sem conta: o código guarda sua jornada.</div>' +
    '  </div>' +
    '</div></div>',
    { "enter": function () { document.getElementById("novo").click(); } }
  );

  var erro = document.getElementById("erro");

  clicar("novo", async function () {
    var mensagem = await novaJornada("");
    erro.textContent = mensagem;
  });

  document.getElementById("form").addEventListener("submit", async function (e) {
    e.preventDefault();
    if (travado) {
      return;
    }
    var codigo = document.getElementById("codigo").value.trim().toUpperCase();
    if (codigo == "") {
      erro.textContent = "Digite o código da jornada.";
      return;
    }
    erro.textContent = await novaJornada(codigo);
  });
}


// ---------------------------------------------------------------- escolha do inicial

function telaInicial(p) {
  var cartoes = "";
  var atalhos = { "escape": telaInicio };

  for (let i = 0; i < p.opcoes.length; i++) {
    var o = p.opcoes[i];
    var tipos = "";
    for (var t = 0; t < o.tipos.length; t++) {
      tipos += '<span class="chip">' + limpar(o.tipos[t]) + "</span>";
    }
    cartoes += '<button class="painel cartao">' + sprite(o.sprite, o.nome, "") +
      '<div><div class="nome">' + limpar(o.nome) + '</div><div class="chips">' + tipos + "</div></div></button>";
    atalhos[String(i + 1)] = function () { enviar(p.opcoes[i].nome, null, null); };
  }

  mostrar(
    '<div class="tela escolha"><div class="miolo">' +
    '<button class="voltar" id="voltar">← voltar</button>' +
    '<h1>Escolha seu<br>inicial</h1>' +
    '<div class="cartoes">' + cartoes + '</div>' +
    '</div></div>',
    atalhos
  );

  clicar("voltar", telaInicio);
  clicarTodos("cartao", function (i) { enviar(p.opcoes[i].nome, null, null); });
}


// ---------------------------------------------------------------- batalha

// Barra de vida em 3 pedaços; `vazios` pedaços já foram perdidos.
function barraVida(vazios) {
  var html = '<div class="seg-barra">';
  for (var i = 0; i < 3; i++) {
    if (i < vazios) {
      html += '<i class="v"></i>';
    } else {
      html += "<i></i>";
    }
  }
  return html + "</div>";
}

// A parte de cima da batalha: os dois Pokémon e as caixas de status.
function cena(b, acertos, erros) {
  var o = b.oponente;
  var j = b.jogador;
  var html = '<div class="cena"><div class="cena-in">';
  if (o.shiny) {
    html += '<div class="faixa-shiny">✨ UM POKÉMON SHINY APARECEU! ✨</div>';
  }
  html += '<div class="plat opp"></div><div class="plat eu"></div>';
  html += sprite(o.sprite, o.nome, "opp");
  html += sprite(j.sprite, j.pokemon, "eu");

  html += '<div class="caixa opp">' +
    '<div class="linha"><b class="nome">' + limpar(o.nome) + '</b><span>Nv' + o.nivel + '</span></div>' +
    '<div class="mini">' + limpar(o.tipos.join(" / ")) + ' · ' + limpar(o.dificuldade) + '</div>' +
    '<div class="barra"><span class="rotulo">VIDA</span>' + barraVida(acertos) + '</div></div>';

  html += '<div class="caixa eu">' +
    '<div class="linha"><b class="nome">' + limpar(j.pokemon) + '</b><span>Nv' + j.nivel + '</span></div>' +
    '<div class="barra"><span class="rotulo">VIDA</span>' + barraVida(erros) + '</div>' +
    '<div class="barra"><span class="rotulo">EXP</span><div class="exp"><b style="width:' + porcentagemXp(j) + '%"></b></div></div></div>';

  return html + "</div></div>";
}

// Pergunta. `fb` só existe logo depois de responder: {escolha, acertou, correta, texto_correta}.
function telaPergunta(p, fb) {
  var b = p.batalha;
  var acertos = b.acertos;
  var erros = b.erros;
  if (fb && fb.acertou) {
    acertos += 1;
  }
  if (fb && !fb.acertou) {
    erros += 1;
  }

  var opcoes = "";
  var atalhos = {};
  for (let i = 0; i < p.opcoes.length; i++) {
    var classe = "";
    var desligado = "";
    var eliminada = p.eliminadas.indexOf(i) >= 0;

    if (fb) {
      desligado = "disabled";
      if (i == fb.correta) {
        classe = "certa";
      } else if (i == fb.escolha) {
        classe = "errada";
      }
    } else if (eliminada) {
      classe = "eliminada";
      desligado = "disabled";
    } else {
      atalhos[String(i + 1)] = function () { enviar(i, p, i); };
    }

    opcoes += '<button class="opcao ' + classe + '" ' + desligado + '><span class="num claro">' + (i + 1) + "</span>" +
      limpar(p.opcoes[i]) + "</button>";
  }

  var temItens = p.itens_usaveis.length > 0;
  var meta = "";
  var botaoItens = "";
  if (fb && fb.acertou) {
    meta = '<span class="ok">✔ Acertou!</span><span></span>';
  } else if (fb) {
    meta = '<span class="ruim">✘ Errou — certa: ' + limpar(fb.texto_correta) + "</span><span></span>";
  } else {
    var dica = "teclas 1–" + p.opcoes.length;
    if (temItens) {
      dica = "0 = itens · " + dica;
      botaoItens = '<button class="botao btn-itens" id="itens"><span class="num">0</span>Itens (' + p.itens_usaveis.length + ")</button>";
      atalhos["0"] = function () { enviar(null, null, null); };
    }
    meta = "<span>Acertos " + acertos + "/3 · Erros " + erros + '/3</span><span class="dica">' + dica + "</span>";
  }

  var classeTela = "tela batalha";
  if (b.oponente.shiny) {
    classeTela += " shiny";
  }
  mostrar(
    '<div class="' + classeTela + '">' + cena(b, acertos, erros) +
    '<div class="pergunta"><div class="pergunta-in">' +
    '<div class="meta">' + meta + "</div>" +
    "<h2>" + limpar(p.texto) + "</h2>" +
    '<div class="opcoes">' + opcoes + "</div>" +
    botaoItens +
    "</div></div></div>",
    atalhos
  );

  if (!fb) {
    clicarTodos("opcao", function (i) { enviar(i, p, i); });
    if (temItens) {
      clicar("itens", function () { enviar(null, null, null); });
    }
  }
}

// Batalha sem pergunta, usada como fundo das janelas.
function fundoBatalha(b) {
  var classeTela = "tela batalha";
  if (b.oponente.shiny) {
    classeTela += " shiny";
  }
  return '<div class="' + classeTela + '">' + cena(b, b.acertos, b.erros) +
    '<div class="pergunta"><div class="pergunta-in"></div></div></div>';
}

function telaItens(p) {
  var linhas = "";
  var atalhos = { "0": function () { enviar(null, null, null); }, "escape": function () { enviar(null, null, null); } };

  for (let i = 0; i < p.itens.length; i++) {
    var item = p.itens[i];
    linhas += '<button class="item-linha"><span class="num">' + (i + 1) + "</span>" +
      '<span class="flex1"><b>' + limpar(item.nome) + '</b><span class="d">' + limpar(item.descricao) + "</span></span>" +
      '<span class="usar">USAR</span></button>';
    atalhos[String(i + 1)] = function () { enviar(p.itens[i].id, null, null); };
  }

  mostrar(
    fundoBatalha(p.batalha) +
    '<div class="sobre"><div class="folha"><h2>Itens</h2>' + linhas +
    '<div class="nota">Só 1 item por batalha. Usar um fecha este menu.</div>' +
    '<button class="botao" id="voltar"><span class="num">0</span>Voltar</button></div></div>',
    atalhos
  );

  clicarTodos("item-linha", function (i) { enviar(p.itens[i].id, null, null); });
  clicar("voltar", function () { enviar(null, null, null); });
}

function telaSegundaChance(p) {
  mostrar(
    fundoBatalha(p.batalha) +
    '<div class="sobre"><div class="painel janela"><h2>Você perdeu!</h2>' +
    '<p>Usar a <b>Segunda Chance</b> para evitar o Game Over? (sem XP nesta batalha)</p>' +
    '<button class="botao primario" id="sim"><span class="num">S</span>Usar Segunda Chance</button>' +
    '<button class="botao" id="nao"><span class="num">N</span>Não usar</button></div></div>',
    { "s": function () { enviar(true, null, null); }, "n": function () { enviar(false, null, null); } }
  );
  clicar("sim", function () { enviar(true, null, null); });
  clicar("nao", function () { enviar(false, null, null); });
}


// ---------------------------------------------------------------- resultado da batalha

function telaResultado(dados) {
  var r = acharEvento(dados, "resultado");
  var j = dados.jogador;
  var shiny = r.oponente.shiny;

  var titulo = '<h1 class="titulo-res">VITÓRIA!</h1>';
  if (r.vitoria && shiny) {
    titulo = '<h1 class="titulo-res ouro">✨ VITÓRIA SHINY! ✨</h1>';
  } else if (!r.vitoria && r.segunda_chance_usada) {
    titulo = '<h1 class="titulo-res neutro">SEGUNDA CHANCE</h1>';
  } else if (!r.vitoria && shiny) {
    titulo = '<h1 class="titulo-res neutro">O SHINY FUGIU</h1>';
  } else if (!r.vitoria) {
    titulo = '<h1 class="titulo-res neutro">DERROTA</h1>';
  }

  var blocos = '<div class="painel bloco">' +
    '<div class="linha"><span>Acertos × erros</span><b class="grande">' + r.acertos + " × " + r.erros + "</b></div>" +
    '<div class="linha"><span>' + limpar(r.oponente.nome) + "</span><span>Nv" + r.oponente.nivel + "</span></div></div>";

  if (r.vitoria && !shiny) {
    var progresso = "nível máximo";
    if (j.xp_limite) {
      progresso = formatar(j.xp_parcial) + " / " + formatar(j.xp_limite);
    }
    blocos += '<div class="painel bloco"><div class="xp">+' + formatar(r.xp_ganho) + " XP</div>" +
      '<div class="linha"><span class="nivel-tag">Nv ' + j.nivel + '</span><span class="suave">' + progresso + "</span></div>" +
      '<div class="barra-xp"><b style="width:' + porcentagemXp(j) + '%"></b></div></div>';
  }

  // Outras coisas que aconteceram nesta batalha
  var extras = "";
  if (r.segunda_chance_usada) {
    extras += "<div>A Segunda Chance foi usada: sem XP, mas a jornada continua.</div>";
  }
  var premios = listarEventos(dados, "recompensa_shiny");
  for (var i = 0; i < premios.length; i++) {
    extras += '<div class="grande">🎁 ' + limpar(textoShiny(premios[i])) + "</div>";
  }
  var niveis = listarEventos(dados, "level_up");
  for (i = 0; i < niveis.length; i++) {
    extras += '<div class="grande">⬆ Nível ' + niveis[i].nivel + "!</div>";
  }
  var itens = listarEventos(dados, "item_ganho");
  for (i = 0; i < itens.length; i++) {
    extras += "<div>Novo item: <b>" + limpar(itens[i].item.nome) + "</b></div>";
  }
  var mensagens = listarEventos(dados, "mensagem");
  for (i = 0; i < mensagens.length; i++) {
    extras += '<div class="suave">' + limpar(mensagens[i].texto) + "</div>";
  }
  if (extras != "") {
    blocos += '<div class="painel bloco">' + extras + "</div>";
  }

  function continuar() {
    // os eventos já foram mostrados aqui, então vão vazios
    seguir({ eventos: [], pedido: dados.pedido, fim: dados.fim, jogador: dados.jogador }, false);
  }

  mostrar(
    '<div class="tela resultado"><div class="miolo"><div class="res-grid">' +
    '<div class="res-esq">' + titulo + sprite(r.oponente.sprite, r.oponente.nome, "grande") + "</div>" +
    '<div class="res-dir">' + blocos + '<div class="espaco"></div>' +
    '<button class="botao primario" id="seguir"><span class="num claro">↵</span>CONTINUAR</button></div>' +
    "</div></div></div>",
    { "enter": continuar, " ": continuar }
  );
  clicar("seguir", continuar);
}


// ---------------------------------------------------------------- oferta de nível

function telaOferta(p) {
  var cards = "";
  var atalhos = {};
  for (let i = 0; i < p.opcoes.length; i++) {
    var o = p.opcoes[i];
    var tipo = "CARTA";
    var classe = "";
    if (o.tipo == "item") {
      tipo = "ITEM";
      classe = "item";
    }
    var aviso2 = "";
    if (o.tipo == "carta" && p.pode_manter) {
      aviso2 = '<div class="peq">Troca por uma carta que você já tem.</div>';
    }
    cards += '<button class="carta-oferta ' + classe + '">' +
      '<div class="linha"><span class="num">' + (i + 1) + '</span><span class="tag ' + (classe || "carta") + '">' + tipo + "</span></div>" +
      '<div class="t">' + limpar(o.nome) + '</div><div class="d">' + limpar(o.descricao) + "</div>" + aviso2 + "</button>";
    atalhos[String(i + 1)] = function () { enviar(i, null, null); };
  }

  var rodape = "Cartas: " + p.jogador.cartas.length + "/" + p.max_cartas;
  var botaoManter = "";
  if (p.pode_manter) {
    rodape += " — cheio: escolher uma carta pede para trocar.";
    botaoManter = '<button class="botao" id="manter"><span class="num">0</span>Manter minhas cartas</button>';
    atalhos["0"] = function () { enviar(null, null, null); };
  }

  mostrar(
    '<div class="tela oferta"><div class="miolo">' +
    '<div class="pre">NÍVEL ' + p.nivel + "</div>" +
    "<h1>Escolha uma<br>recompensa</h1>" +
    '<div class="ofertas">' + cards + "</div>" +
    '<div class="painel rodape-caixa">' + rodape + "</div>" + botaoManter +
    "</div></div>",
    atalhos
  );

  clicarTodos("carta-oferta", function (i) { enviar(i, null, null); });
  if (p.pode_manter) {
    clicar("manter", function () { enviar(null, null, null); });
  }
}

function telaSubstituir(p) {
  var linhas = "";
  var atalhos = {};
  for (let i = 0; i < p.cartas.length; i++) {
    linhas += '<button class="item-linha"><span class="num">' + (i + 1) + "</span>" +
      '<span class="flex1"><b>' + limpar(p.cartas[i].nome) + '</b><span class="d">' + limpar(p.cartas[i].descricao) + "</span></span>" +
      '<span class="usar">TROCAR</span></button>';
    atalhos[String(i + 1)] = function () { enviar(i, null, null); };
  }

  mostrar(
    '<div class="tela oferta"><div class="miolo">' +
    '<div class="pre">CARTAS CHEIAS</div><h1>Qual carta<br>sai?</h1>' +
    '<div class="ofertas">' + linhas + "</div></div></div>",
    atalhos
  );
  clicarTodos("item-linha", function (i) { enviar(i, null, null); });
}


// ---------------------------------------------------------------- entre batalhas

function telaEntre(p) {
  var ficha = "";
  for (var i = 0; i < p.ficha.length; i++) {
    ficha += '<div class="linha"><span>' + limpar(p.ficha[i][0]) + "</span><b>" + limpar(p.ficha[i][1]) + "</b></div>";
  }

  mostrar(
    '<div class="tela entre"><div class="miolo"><h1>Próxima<br>batalha?</h1><div class="cols">' +
    '<div class="painel ficha">' + ficha + "</div>" +
    '<div class="col-dir">' + caixaCodigo(p.codigo, "Guarde o código para continuar depois.") +
    '<div class="acoes">' +
    '<button class="botao primario" id="seguir"><span class="num claro">↵</span>PRÓXIMA BATALHA</button>' +
    '<button class="botao" id="salvar"><span class="num">S</span>Salvar e sair</button>' +
    "</div></div></div></div></div>",
    {
      "enter": function () { enviar(false, null, null); },
      "n": function () { enviar(false, null, null); },
      "s": function () { enviar(true, null, null); }
    }
  );

  clicar("seguir", function () { enviar(false, null, null); });
  clicar("salvar", function () { enviar(true, null, null); });
  ligarCopiar(p.codigo);
}

// Caixa escura com o código de salvamento e o botão de copiar.
function caixaCodigo(codigo, texto) {
  return '<div class="cod-box"><div class="r">CÓDIGO DA JORNADA</div><code id="cod">' + limpar(codigo) + "</code>" +
    "<p>" + texto + '</p><button class="botao" id="copiar" style="color:var(--tinta)">Copiar código</button></div>';
}

function ligarCopiar(codigo) {
  clicar("copiar", async function () {
    try {
      await navigator.clipboard.writeText(codigo);
      aviso("Código copiado!");
    } catch (e) {
      // sem permissão para copiar: seleciona o texto para o jogador copiar
      var selecao = window.getSelection();
      var faixa = document.createRange();
      faixa.selectNodeContents(document.getElementById("cod"));
      selecao.removeAllRanges();
      selecao.addRange(faixa);
      aviso("Selecione e copie o código.");
    }
  });
}


// ---------------------------------------------------------------- fim da jornada

function resumo(j) {
  var cartas = "(nenhuma)";
  if (j.cartas.length > 0) {
    var nomes = [];
    for (var i = 0; i < j.cartas.length; i++) {
      nomes.push(j.cartas[i].nome);
    }
    cartas = nomes.join(", ");
  }
  var itens = "(nenhum)";
  if (j.itens.length > 0) {
    var nomes2 = [];
    for (var k = 0; k < j.itens.length; k++) {
      nomes2.push(j.itens[k].nome);
    }
    itens = nomes2.join(", ");
  }
  return '<div class="resumo"><div class="r">SUA JORNADA</div>' +
    '<div class="linha"><span>Pokémon</span><b>' + limpar(j.pokemon) + "</b></div>" +
    '<div class="linha"><span>Nível</span><b>' + j.nivel + "</b></div>" +
    '<div class="linha"><span>XP total</span><b>' + formatar(j.xp) + "</b></div>" +
    '<div class="linha"><span>Cartas</span><b>' + limpar(cartas) + "</b></div>" +
    '<div class="linha"><span>Itens</span><b>' + limpar(itens) + "</b></div></div>";
}

function telaFim(fim) {
  sessao = null;
  var j = fim.jogador;
  var figura = sprite(j.sprite, j.pokemon, "grande");
  var botaoNovo = '<button class="botao primario" id="novo"><span class="num claro">↵</span>NOVA JORNADA</button>';
  var html;

  if (fim.tipo == "vitoria") {
    html = '<div class="tela fim vitoria"><div class="miolo">' +
      '<div class="col-esq"><h1>MESTRE<br>POKÉMON!</h1>' + figura + '<div class="centro">Você chegou ao nível 100.</div></div>' +
      '<div class="col-dir">' + resumo(j) + botaoNovo + "</div></div></div>";
  } else if (fim.tipo == "salvo") {
    html = '<div class="tela fim salvo"><div class="miolo">' +
      '<div class="col-esq"><h1>JORNADA<br>SALVA</h1>' + figura + '<div class="centro">Volte quando quiser.</div></div>' +
      '<div class="col-dir">' + caixaCodigo(fim.codigo, "Cole este código na tela inicial para continuar.") +
      resumo(j) + botaoNovo + "</div></div></div>";
  } else {
    html = '<div class="tela fim"><div class="miolo">' +
      '<div class="col-esq"><h1>GAME<br>OVER</h1>' + figura +
      '<div class="centro">Sua jornada terminou no nível ' + j.nivel + ".</div></div>" +
      '<div class="col-dir">' + resumo(j) + botaoNovo + "</div></div></div>";
  }

  mostrar(html, { "enter": telaInicio });
  clicar("novo", telaInicio);
  if (fim.tipo == "salvo") {
    ligarCopiar(fim.codigo);
  }
}

function telaErro(texto) {
  sessao = null;
  mostrar(
    '<div class="tela fim"><div class="miolo">' +
    '<div class="col-esq"><h1>OPS!</h1><div class="centro">' + limpar(texto) + "</div></div>" +
    '<div class="col-dir"><button class="botao primario" id="novo">VOLTAR AO INÍCIO</button></div></div></div>',
    { "enter": telaInicio }
  );
  clicar("novo", telaInicio);
}


telaInicio();