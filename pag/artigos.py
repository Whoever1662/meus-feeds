"""Artigos do dia (linha do tempo), Temas dos artigos (graficos e listas) e as subpaginas (Lista | Temas).

Os nomes de uma parte ficam visiveis nas outras: o paginas.py os compartilha ao importar."""
import datetime
import hashlib
import html
import legivel
import re
import time
import unicodedata as _ud
from pathlib import Path
from urllib.parse import quote, urlsplit

import recorrentes as rec_mod
import resumir


def _card_artigo(a, novo):
    m = re.match(r"^([★☆]{5})?\s*(.*)$", a.get("titulo", ""))
    titulo = m.group(2)
    quando = f"{a['_dia']:%d/%m/%Y}" if a.get("_dia") else (data_br(a["data"]) if a.get("data") else "")
    chave = "a:" + (a.get("link") or "")[-80:]
    n = a.get("_estrelas") or len((m.group(1) or "").replace("☆", ""))
    # v136: "3. [PRL] Titulo" -> posicao e revista vao para o topo do cartao, como o tipo nos previstos
    m2 = re.match(r"^(\d{1,2})\.\s+(.*)$", titulo)
    pos = m2.group(1) if m2 else ""
    titulo = m2.group(2) if m2 else titulo
    m3 = re.match(r"^\[([^\]]{1,60})\]\s*(.*)$", titulo)
    revista = (m3.group(1) if m3 else "") or a.get("revista") or ""
    titulo = legivel.texto(m3.group(2) if m3 else titulo)
    tipo = " · ".join(x for x in ((f"{pos}º do dia" if pos else ""), revista, quando) if x)
    selos = (("<span class='selo-novo'>NOVO HOJE</span>" if novo else "")
             + ("<span class='selo-grupo'>grupo seguido</span>" if a.get("_seguido") else ""))
    m_aut = re.search(r"<b>Autores:</b>\s*([^<]+)", a.get("descricao_html") or "")
    autores = html.unescape(m_aut.group(1)) if m_aut else ""
    return (f"<div class='card v136 artigo s{n}{' novo' if novo else ''}' data-id='{esc(chave)}' data-s='{n}'"
            + attrs_busca(titulo, revista, "", autores, a.get("descricao") or "", "-") + ">"
            f"<div class='linha1 card-topo'><span class='card-tipo'>{esc(tipo)}</span>"
            + (f"<span class='card-selos'>{selos}</span>" if selos else "") + "</div>"
            f"<h3><a href='{esc(url_segura(a.get('link')))}'>{esc(titulo)}</a></h3>"
            + (f"<div class='afin-linha'>{afinidade(n)}</div>" if n else "")
            + _autores_artigo(a)
            + _resumo_artigo(a) + "</div>")


def _resumo_artigo(a, corte=280):
    """v149: resumo inteiro do artigo; mostra o começo e "Ler mais" abre o resto (sem JS, com <details>)."""
    texto = ""
    for p in re.findall(r"<p>(.*?)</p>", a.get("descricao_html") or "", re.S):
        if not p.startswith(("<b>", "<i>")):
            texto = html.unescape(re.sub(r"<[^>]+>", "", p)).strip()
            break
    texto = legivel.texto(texto or (a.get("descricao") or "").strip())
    if not texto:
        return ""
    if len(texto) <= corte + 80:
        return f"<p class='resumo'>{esc(texto)}</p>"
    fim = max(texto.rfind(". ", 0, corte), texto.rfind("? ", 0, corte))
    if fim >= 120:
        ini, resto, reticencias = texto[:fim + 1], texto[fim + 2:], ""
    else:
        fim = texto.rfind(" ", 0, corte)
        ini, resto, reticencias = texto[:fim], texto[fim + 1:], "…"
    return (f"<details class='resumo'><summary><span class='res-ini'>{esc(ini)}{reticencias}</span> "
            f"<span class='res-ler'>Ler mais</span></summary><p class='res-resto'>{esc(resto)}</p></details>")


def _autores_artigo(a, mostrar=6):
    """Linha de autores (os primeiros e "+N"), tirada do resumo guardado do artigo."""
    m = re.search(r"<b>Autores:</b>\s*([^<]+)", a.get("descricao_html") or "")
    if not m:
        return ""
    texto = html.unescape(m.group(1)).strip()
    extra = 0
    mais = re.search(r"\s+e mais (\d+)$", texto)
    if mais:
        extra, texto = int(mais.group(1)), texto[:mais.start()]
    nomes = [n.strip() for n in texto.split(",") if n.strip()]
    extra += max(0, len(nomes) - mostrar)
    linha = ", ".join(nomes[:mostrar]) + (f" <span class='mais-aut'>+{extra}</span>" if extra else "")
    return f"<div class='autores' title='{esc(texto)}'>{esc(', '.join(nomes[:mostrar]))}" + \
           (f" <span class='mais-aut'>+{extra}</span>" if extra else "") + "</div>" if linha else ""


_MESES_CURTOS = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]


def _rot_semana(w):
    return f"{w[8:10]}/{_MESES_CURTOS[int(w[5:7]) - 1]}/{w[2:4]}"


def _media_movel(vals, n=4):
    return [sum(vals[max(0, i - n + 1):i + 1]) / len(vals[max(0, i - n + 1):i + 1]) for i in range(len(vals))]


def _mini_grafico(serie):
    """Linha curta da tendencia semanal (media de 4 semanas). Com menos de 3 semanas, nada."""
    if not serie or len(serie) < 3:
        return ""
    larg, alt = 160, 26
    vals = _media_movel([v for _, v, _ in serie])
    topo = max(vals) or 1
    passo = larg / (len(vals) - 1)
    pts = " ".join(f"{i * passo:.1f},{alt - 2 - (alt - 4) * v / topo:.1f}" for i, v in enumerate(vals))
    dica = f"Tendência semanal de {_rot_semana(serie[0][0])} a {_rot_semana(serie[-1][0])} (média de 4 semanas)"
    return (f"<svg class='spark' viewBox='0 0 {larg} {alt}' preserveAspectRatio='none' role='img' "
            f"aria-label='{esc(dica)}'><title>{esc(dica)}</title>"
            f"<polyline points='{pts}' fill='none' stroke='currentColor' stroke-width='1.6' "
            f"vector-effect='non-scaling-stroke'/></svg>")


def _grafico_grande(serie, un="artigo"):
    """Grafico semanal dos ultimos 2 anos (% dos artigos de cada semana com o tema e a media de 4 semanas).
    Vai so como numeros curtos (data-*): o desenho e feito no navegador quando o painel abre (site/comum.js),
    para a pagina nao pesar com dezenas de graficos de 104 semanas."""
    if not serie or len(serie) < 2:
        return "<p class='sem-graf'>O gráfico aparece a partir da 2ª semana de dados.</p>"
    import datetime as _dt
    ini = _dt.date.fromisoformat(serie[0][0])
    ws = ",".join(str((_dt.date.fromisoformat(w) - ini).days // 7) for w, _, _ in serie)
    vs = ",".join(str(round(v * 10000)) for _, v, _ in serie)
    cs = ",".join(str(c) for _, _, c in serie)
    return (f"<div class='graf-tema' data-u='{un}' data-ini='{serie[0][0]}' data-w='{ws}' data-v='{vs}' data-c='{cs}'>"
            "<noscript>O gráfico precisa de JavaScript.</noscript></div>")


def _sem_tex(t):
    """Titulo com TeX das revistas em texto legivel (v149: usa legivel.texto, o mesmo do resto do site)."""
    return re.sub(r"\s+", " ", legivel.texto(t)).strip()


def _semana_html(artigos, serie=None, c2a=0, c30=0, seta="", un="artigo", c7=0):
    """Painel expansivel do tema: numeros, grafico semanal de 2 anos e os artigos dos ultimos 7 dias
    (mais estrelas primeiro). Dos artigos, so titulo, link, revista e estrelas; a lista some em 7 dias."""
    artigos = artigos or []
    if not artigos and not serie:
        return ""
    ult4 = serie[-4:] if serie else []
    fatia4 = (sum(v for _, v, _ in ult4) / len(ult4)) if ult4 else 0
    cor = {"▲": "sobe", "▼": "desce"}.get(seta, "")
    c7 = max(c7 or 0, len(artigos))
    top = f"Top {len(artigos)} {un}{'s' if len(artigos) != 1 else ''} da semana" + (f" (de {c7})" if c7 > len(artigos) else "")
    numeros = (f"<div class='pt-num'><div><b>{c7}</b><span>{un}s nos últimos 7 dias</span></div>"
               f"<div><b>{c30}</b><span>nos últimos 30 dias</span></div>"
               f"<div><b>{c2a}</b><span>em 2 anos</span></div>"
               f"<div><b class='{cor}'>{100 * fatia4:.1f}%{(' ' + seta) if seta else ''}</b>"
               f"<span>{'das' if un == 'vaga' else 'dos'} {un}s nas últimas 4 semanas</span></div></div>")
    if artigos:
        lista = "<ol class='pt-lista'>" + "".join(
            f"<li{' class=pt-top' if n >= 5 else ''}>{afinidade(n, mini=True)}"
            f"<a href='{esc(url_segura(link))}' target='_blank' rel='noopener'>{esc(_sem_tex(titulo))}</a>"
            + (f"<span class='pt-rev'>{esc(rev)}</span>" if rev else "") + "</li>"
            for titulo, link, rev, n in artigos) + "</ol>"
        titulo_lista = f"<h4>{top} <small>maior afinidade primeiro · somem após 1 semana</small></h4>"
    else:
        lista, titulo_lista = f"<p class='sem-graf'>{'Nenhuma' if un == 'vaga' else 'Nenhum'} {un} do tema nos últimos 7 dias.</p>", ""
    resumo = top if artigos else "tendência"
    n_top = sum(1 for _, _, _, n in artigos if n >= 5)   # v142: destaque so com 5
    if n_top:
        resumo = f"{n_top} com afinidade 5 · " + resumo
    return (f"<details class='sem-art'><summary><span class='pt-bot{' tem-top' if n_top else ''}'>{resumo} · gráfico de 2 anos</span></summary>"
            f"<div class='painel-tema'>{numeros}<h4>Tendência semanal <small>% {'das' if un == 'vaga' else 'dos'} {un}s de cada semana; "
            f"a linha é a média de 4 semanas</small></h4>{_grafico_grande(serie, un)}{titulo_lista}{lista}</div></details>")


def _bloco_temas(titulo, dados, legenda):
    """Todos os assuntos dos ultimos 2 anos, com barra, quantidade, % e os ultimos 30 dias
    (cada assunto tem o painel expansivel: itens da semana e grafico semanal de 2 anos)."""
    lista, total, total_mes, tendencia = dados or ([], 0, 0, False)
    topo = (f"<div class='temas-topo'><h2>{esc(titulo)}</h2><span class='qtd'>{total} itens em 2 anos "
            f"({total_mes} nos últimos 30 dias) · {len(lista)} assuntos</span></div>"
            f"<details class='como-ler'><summary>Como ler esta página</summary>"
            f"<p class='legenda'>{legenda} Cada item conta uma vez por assunto. A barra e o número são dos "
            "últimos 2 anos; a coluna da direita, dos últimos 30 dias"
            + (". ▲▼: o assunto subiu ou caiu no último mês em relação ao resto dos 2 anos" if tendencia else
               ". As setas ▲▼ (o que subiu ou caiu no último mês) aparecem com 60 dias de histórico")
            + ". ✦: tema descoberto sozinho (palavras-chave e expressões que passaram a se repetir)"
            + ". A linha embaixo de cada assunto é a tendência semanal (média de 4 semanas, até 2 anos)"
            + ".</p></details>")
    if not lista:
        return ("<div class='secao temas-art'>" + topo
                + "<p class='vazio'>Ainda sem dados: a contagem começa na próxima atualização.</p></div>")
    maior = max(x[1] for x in lista)
    # destaque: temas com varios itens de 4-5 estrelas nos ultimos 6 meses (os do quartil de cima, minimo 3)
    fortes = sorted((x[7] for x in lista if len(x) > 7 and x[7]), reverse=True)
    corte_forte = max(3, fortes[len(fortes) // 4] if fortes else 3)
    un_l = "artigo" if titulo.startswith("Temas dos artigos") else "vaga"
    linhas = []
    for nome, c, c30, seta, *resto in lista:
        marca = (f" <span class='{'sobe' if seta == '▲' else 'desce'}'>{seta}</span>" if seta else "")
        nf = resto[3] if len(resto) > 3 else 0
        forte = nf >= corte_forte
        top_semana = any(n >= 5 for *_, n in (resto[1] if len(resto) > 1 else []))
        if forte:
            marca += (f" <span class='selo-forte' title='{nf} {un_l}s de afinidade 4 ou 5 nos últimos 6 meses'>"
                      f"{nf} de afinidade 4-5</span>")
        graf = _mini_grafico(resto[0] if resto else None)
        if len(resto) > 1:                 # painel expansivel: artigos ou vagas da semana e grafico de 2 anos
            painel = _semana_html(resto[1], resto[0], c, c30, seta,
                                  "artigo" if titulo.startswith("Temas dos artigos") else "vaga",
                                  resto[2] if len(resto) > 2 else len(resto[1]))
        else:
            painel = ""
        # o painel fica fora da celula do nome: ocupa a linha inteira, embaixo dos numeros (cabe em tela pequena)
        classes = " ".join(c_ for c_, sim in (("forte", forte), ("top-semana", top_semana)) if sim)
        linhas.append(f"<li{f' class={chr(39)}{classes}{chr(39)}' if classes else ''}><span class='nome' title='{esc(nome)}'>{esc(nome)}{marca}{graf}</span><span class='barra'>"
                      f"<span style='width:{100 * c / maior:.0f}%'></span></span>"
                      f"<span class='n'>{c}<small>{100 * c / max(total, 1):.0f}%</small></span>"
                      f"<span class='n ult30' title='últimos 30 dias'>{c30}</span>{painel}</li>")
    cab = ("<li class='cab'><span class='nome'></span><span class='barra-vazia'></span>"
           "<span class='n'>2 anos</span><span class='n ult30'>30 dias</span></li>")
    return ("<div class='secao temas-art'>" + topo + _destaques_temas(lista, un_l, tendencia)
            + "<div class='temas-todos'><div class='temas-todos-topo'><b>Todos os assuntos</b>"
              "<small>abra um assunto para ver os itens da semana e o gráfico de 2 anos</small></div>"
            + "<ol>" + cab + "".join(linhas) + "</ol></div></div>")


def _destaques_temas(lista, un, tendencia):
    """v136: tres colunas no desenho do funil: o que subiu no mes, o que mais teve itens fortes (4-5) e o que
    mais apareceu na semana. Cada assunto e um cartaozinho com os numeros e a tendencia."""
    def c7(x):
        return (x[6] if len(x) > 6 else len(x[5]) if len(x) > 5 else 0) or 0

    def nf(x):
        return (x[7] if len(x) > 7 else 0) or 0
    plural = "vagas" if un == "vaga" else "artigos"
    if tendencia:
        sobe = sorted((x for x in lista if x[3] == "▲"), key=lambda x: -x[2])[:5]
        col1 = ("Subindo", "subiram no último mês em relação aos 2 anos", sobe)
    else:
        col1 = ("Mais no mês", "mais itens nos últimos 30 dias", sorted(lista, key=lambda x: -x[2])[:5])
    colunas = [col1,
               ("Mais fortes", f"mais {plural} com afinidade 4 ou 5 nos últimos 6 meses",
                sorted((x for x in lista if nf(x)), key=lambda x: -nf(x))[:5]),
               ("Na semana", f"mais {plural} nos últimos 7 dias", sorted((x for x in lista if c7(x)), key=lambda x: -c7(x))[:5])]
    html_ = []
    for i, (nome, explica, itens) in enumerate(colunas):
        cards = "".join(
            f"<div class='tema-card'><b>{esc(x[0])}</b>"
            + (f" <span class='{'sobe' if x[3] == '▲' else 'desce'}'>{x[3]}</span>" if x[3] else "")
            + f"<span class='tema-num'>{x[2]} no mês · {c7(x)} na semana"
            + (f" · {nf(x)} de 4-5" if nf(x) else "") + "</span>"
            + _mini_grafico(x[4] if len(x) > 4 else None) + "</div>" for x in itens) \
            or "<p class='funil-vazio'>Nenhum agora.</p>"
        html_.append(f"<section class='funil-col tc{i}'><header class='funil-topo'><span class='funil-passo'>{len(itens)}</span>"
                     f"<div><b>{nome}</b><small>{explica}</small></div></header>{cards}</section>")
    return "<div class='funil temas-dest'>" + "".join(html_) + "</div>"


# v143 (L10): partes pesadas (Temas e artigos de dias anteriores) vao para docs/partes/ e so sao baixadas
# quando a subpagina abre (ou quando a busca precisa delas).
PARTES = {}


def _adiado(nome, html_, busca=False):
    """v146: cada secao virou uma pagina propria, entao nada mais fica para depois: o HTML sai pronto."""
    return html_


def _subpaginas(paginas_):
    """Subpaginas de um painel: [(rotulo html, conteudo html)]. v146: cada uma e uma pagina com endereco proprio;
    as abas sao links e so o conteudo da subpagina aberta vai no HTML (na pagina de busca, vao todas)."""
    aba, atual = _GER["aba"], _GER["pag"]
    todas = atual is None
    atual = atual or 0
    botoes = "".join(f"<a class='pag{' ativa' if i == atual else ''}' href='{rota(aba, i)}'"
                     f"{' aria-current=page' if i == atual else ''}>{rot}</a>"
                     for i, (rot, _) in enumerate(paginas_))
    corpo = "".join(f"<div class='subpagina{' ativa' if i == atual else ''}' data-p='{i}'>{html_}</div>"
                    for i, (_, html_) in enumerate(paginas_)
                    if i == atual or (todas and "data-q" in html_))      # na busca, so o que tem cartao para achar
    # v146: Temas fica a vista, em abas lado a lado no topo da secao; onde todas as subpaginas ja estao na barra
    # da area (Editais | Previstos), as abas daqui nao se repetem
    secs = {(p, i) for p, i, _ in _AREA_FISICA + _AREA_FARMACIA}
    repete = all((aba, i) in secs for i in range(len(paginas_)))
    return (f"<nav class='paginas-abas{' na-barra' if repete else ''}' aria-label='Subpáginas'>{botoes}</nav>{corpo}")


def pci_mcp_ts(txt):
    """'2027-01-29' -> timestamp (meio-dia, para nao virar o dia por fuso)."""
    try:
        return time.mktime(time.strptime(str(txt) + " 12:00", "%Y-%m-%d %H:%M"))
    except (TypeError, ValueError):
        return None


def _data_iso_br(txt):
    t = pci_mcp_ts(txt)
    return data_br(t) if t else str(txt)


def _temas_artigos(recorrentes=None):
    return _bloco_temas("Temas dos artigos", (recorrentes or {}).get("artigos"),
                        "Assuntos de todos os artigos lidos das revistas (não só os 5 publicados por dia).")


_DIAS_CURTOS = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"]


def _marca_dia(d):
    """v146: marcador da linha do tempo dos artigos (dia, mes e dia da semana na barra lateral)."""
    if d is None:
        return "<div class='dia-marca' aria-hidden='true'><b>?</b></div>"
    return (f"<div class='dia-marca' aria-hidden='true'><b>{d.day:02d}</b><span>{_MESES_CURTOS[d.month - 1]}</span>"
            f"<small>{_DIAS_CURTOS[d.weekday()]}</small></div>")


def _painel_artigos(artigos, recorrentes=None):
    n_temas = len(((recorrentes or {}).get("artigos") or [[]])[0])
    if not artigos:
        return ("<section class='painel area-fisica' id='p-artigos'>" + _nav_area("artigos")
                + _subpaginas([("Artigos", "<p class='vazio'>Nenhum artigo publicado nos últimos 30 dias.</p>"),
                               (f"Temas <span class='n'>{n_temas}</span>", _temas_artigos(recorrentes))])
                + "</section>")
    # v146: os 5 de cada dia dos ultimos 30 dias, numa linha do tempo: a barra lateral marca a data de cada lote
    dias = lotes_de_artigos(artigos)                  # v135: um bloco por lote publicado
    dia_hoje = hoje()
    blocos = []
    for i, (d, lote) in enumerate(dias):
        destaque = i == 0
        if d is None:
            nome = "Sem data"
        elif destaque:
            nome = ("Os 5 de hoje" if d >= dia_hoje else "Os 5 mais recentes") + f" · {d:%d/%m}"
        else:
            nome = f"{DIAS_SEMANA[d.weekday()].capitalize()}, {d.day} de {MESES[d.month - 1]}"
        if d and i and dias[i - 1][0] == d and lote[0].get("data"):   # raro: 2 lotes no mesmo dia (rodada atrasada)
            nome += f" · {datetime.datetime.fromtimestamp(lote[0]['data'], FUSO):%Hh%M}"
        blocos.append(f"<div class='dia-artigos{' destaque' if destaque else ''}'>" + _marca_dia(d)
                      + f"<div class='dia-corpo'><div class='dia-topo'><h2>{nome}</h2><span class='qtd'>{len(lote)}</span></div>"
                      "<div class='lista'>" + "".join(_card_artigo(a, destaque) for a in lote) + "</div></div></div>")
    n_dias = len({d for d, _ in dias})
    return ("<section class='painel area-fisica' id='p-artigos'>" + _nav_area("artigos")
            + "<p class='intro'>Os artigos de maior afinidade lidos das revistas a cada noite, 5 por dia, "
              f"dos últimos 30 dias ({n_dias} dia{'s' if n_dias != 1 else ''} com artigos). A barra à esquerda marca a data.</p>"
            + _subpaginas([("Artigos", "<div class='artigos-tempo'>" + "".join(blocos[:1]) + (
                               "<div class='dias-anteriores'><h2 class='dia-sep'>Dias anteriores</h2>"
                               + _adiado("artigos-anteriores", "".join(blocos[1:]), busca=True) + "</div>" if blocos[1:] else "")
                            + "</div>"),
                           (f"Temas <span class='n'>{n_temas}</span>", _adiado("temas-artigos", _temas_artigos(recorrentes)))])
            + "</section>")
