"""v154: pagina de amostra (docs/amostra/), com um exemplo de cada componente do site, montada pelas mesmas
funcoes das paginas de verdade. Serve para conferir o visual de uma vez so. Nao aparece no menu.

Os nomes de uma parte ficam visiveis nas outras: o paginas.py os compartilha ao importar."""
import copy
import re
import time


def _sec(titulo, conteudo, nota=""):
    return (f"<section class='secao amostra-sec'><h2>{titulo}</h2>"
            + (f"<p class='legenda'>{nota}</p>" if nota else "") + conteudo + "</section>")


def escrever_amostra(saida, entradas, artigos, previstos, contagem, atualizado):
    agora = time.time()
    edital = next((e for e in entradas if e["aba"] == "concursos"), None) or (entradas[0] if entradas else None)
    outro = next((e for e in entradas if e["aba"] in ("oportunidades", "farmacia") and e is not edital), None)
    partes = []

    partes.append(_sec("Botões", "<div class='amostra-linha'>"
                       "<a class='botao' href='#'>Abrir página do edital</a>"
                       "<a class='botao sec' href='#'>Pôr o prazo no Google Agenda</a>"
                       "<button class='seguir' aria-pressed='false'>☆ Seguir</button>"
                       "<button class='seguir' aria-pressed='true'>★ Seguindo</button>"
                       "<button class='acao'>Salvar esta busca</button>"
                       "<button class='modo' aria-pressed='false'>☰ Ver em lista</button></div>"
                       "<div class='marcar-lidos'><button type='button'>✓ Marcar tudo como lido</button></div>"
                       "<div class='marcar-lidos'><button type='button' disabled>✓ Tudo lido nesta página</button></div>",
                       "Os dois últimos são o botão de baixo das abas em Hoje, Física e Farmácia: marca só os itens da "
                       "página aberta e fica apagado quando ela já está toda lida."))

    partes.append(_sec("Selos e marcas", "<div class='amostra-linha'>"
                       + selo_prazo(agora + 3 * 86400) + selo_prazo(agora + 40 * 86400) + selo_prazo(agora - 86400)
                       + selo_item({"inicio": agora + 5 * 86400, "fim": agora + 20 * 86400})
                       + selo_item({"fim": agora + 7 * 86400, "aba": "oportunidades"})
                       + selo_item({"andamento": {"prox": (agora + 10 * 86400, "prova objetiva")}})
                       + "<span class='selo-grupo'>grupo seguido</span><span class='selo-novo'>NOVO HOJE</span>"
                       + "<span class='tag'>etiqueta</span>"
                       + "".join(afinidade(n) for n in (1, 2, 3, 4, 5)) + "</div>"))

    partes.append(_sec("Chips", "<div class='chips-rapidos'>"
                       "<button class='chip ativo'>Todos <span class='n'>12</span></button>"
                       "<button class='chip'>Novos hoje <span class='n'>2</span></button>"
                       "<button class='chip'>Seguidos <span class='n'>1</span></button></div>"))

    cartoes = []
    if edital:
        e = copy.deepcopy(edital); e["novo"] = True
        cartoes.append(_card(e))
    if outro:
        cartoes.append(_card(copy.deepcopy(outro)))
    if artigos:
        a = dict(artigos[0]); a["_seguido"] = True
        cartoes.append(_card_artigo(a, True))     # "grupo seguido" antes de "NOVO HOJE"
    if edital:
        lido = _card(copy.deepcopy(edital)).replace("class='card ", "class='card lido ", 1)
        cartoes.append(lido.replace("data-id='" + str(edital["guid"]) + "'", "data-id='amostra-lido'", 1))
    partes.append(_sec("Cartões", "<div class='lista lista-grade'>" + "".join(cartoes) + "</div>",
                       "Edital novo, outro item, artigo de grupo seguido e, por último, um item já lido (cor apagada)."))
    if edital:
        partes.append(_sec("Cartão compacto", "<div class='lista'>" + _card_compacto(copy.deepcopy(edital)) + "</div>"))
    if previstos:
        try:
            partes.append(_sec("Previsto", "<div class='prev-lista'>" + _cartao_previsto(previstos[0]) + "</div>"))
        except Exception:
            pass

    if edital:
        f = ficha(edital, contagem, atualizado)
        m = re.search(r"<main id='conteudo'>(.*)</main>", f, re.S)
        if m:
            partes.append(_sec("Ficha", "<div class='amostra-ficha'>" + m.group(1) + "</div>",
                               "A ficha de um edital, como em docs/e/."))

    corpo = (cabecalho("", "hoje", contagem, atualizado) + "<main id='conteudo'><div class='painel ativo'>"
             "<h1 class='amostra-tit'>Amostra dos componentes</h1>"
             "<p class='legenda'>Página de conferência do visual. O topo e a barra de abas acima também fazem parte.</p>"
             + "".join(partes) + "</div></main>")
    (saida / "amostra").mkdir(exist_ok=True)
    (saida / "amostra" / "index.html").write_text(
        pagina("Amostra · Meus feeds", corpo, aqui="amostra/"), encoding="utf-8")
