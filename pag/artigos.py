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


def arxiv_antigo(a, meses=2):
    """v158: arXiv 2607.20234 (julho) que reaparece em dezembro e so uma nova versao: nao e artigo novo."""
    m = re.search(r"arxiv\.org/(?:abs|pdf)/(\d{2})(\d{2})\.\d{4,5}", a.get("link") or "")
    if not m:
        return False
    hoje_ = datetime.date.today()
    idade = (hoje_.year - 2000 - int(m.group(1))) * 12 + hoje_.month - int(m.group(2))
    return idade > meses


def _card_artigo(a, novo):
    novo = novo and not arxiv_antigo(a)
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
    selos = (("<span class='selo-grupo'>grupo seguido</span>" if a.get("_seguido") else "")
             + ("<span class='selo-novo'>NOVO HOJE</span>" if novo else ""))
    m_aut = re.search(r"<b>Autores:</b>\s*([^<]+)", a.get("descricao_html") or "")
    autores = legivel.texto(html.unescape(m_aut.group(1))) if m_aut else ""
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
    # v157: algumas revistas (Nature) mandam o titulo no lugar do resumo; repetir o titulo nao ajuda
    _so = lambda t: re.sub(r"\W+", "", (t or "").lower())
    so_t, so_ti = _so(texto), _so(legivel.texto(a.get("titulo") or ""))
    # v159: o titulo guardado pode trazer estrelas e [revista] na frente, entao basta o resumo caber dentro dele
    # v158: resumo que e so o titulo (ou o titulo + nome da revista/data) tambem sai
    if not texto or not so_t or so_t == so_ti or so_t in so_ti or \
            (so_ti and so_t.startswith(so_ti) and len(so_t) - len(so_ti) < 90):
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
    texto = legivel.texto(html.unescape(m.group(1))).strip()    # v156: sem acento do LaTeX (Rudzi\'nski)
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


SEMANAS_GRAFICO = 6      # v157: com menos semanas a linha fica quase reta e sem datas; vai um resumo por semana


def _grafico_grande(serie, un="artigo"):
    """Grafico semanal dos ultimos 2 anos (% dos artigos de cada semana com o tema e a media de 4 semanas).
    Vai so como numeros curtos (data-*): o desenho e feito no navegador quando o painel abre (site/comum.js),
    para a pagina nao pesar com dezenas de graficos de 104 semanas.
    v157: com menos de 6 semanas, um resumo em barras de cada semana, sem grafico."""
    if not serie:
        return "<p class='sem-graf'>Ainda sem semanas de dados para este tema.</p>"
    if len(serie) < SEMANAS_GRAFICO:
        topo = max(v for _, v, _ in serie) or 1
        linhas = "".join(
            f"<li><span>semana de {_rot_semana(w)[:6]}</span><span class='ts-barra' aria-hidden='true'>"
            f"<i style='width:{100 * v / topo:.0f}%'></i></span><b>{100 * v:.1f}%</b>"
            f"<small>{c} {un}{'' if c == 1 else 's'}</small></li>" for w, v, c in serie)
        n = len(serie)
        return (f"<div class='tp-semanas'><ol>{linhas}</ol><p class='sem-graf'>Só {n} semana{'' if n == 1 else 's'} "
                f"de dados até agora; o gráfico de linha aparece com {SEMANAS_GRAFICO} semanas.</p></div>")
    import datetime as _dt
    ini = _dt.date.fromisoformat(serie[0][0])
    ws = ",".join(str((_dt.date.fromisoformat(w) - ini).days // 7) for w, _, _ in serie)
    vs = ",".join(str(round(v * 10000)) for _, v, _ in serie)
    cs = ",".join(str(c) for _, _, c in serie)
    return (f"<div class='graf-tema' data-u='{un}' data-ini='{serie[0][0]}' data-w='{ws}' data-v='{vs}' data-c='{cs}'>"
            "<noscript>O gráfico precisa de JavaScript.</noscript></div>")


def _sem_tex(t):
    """Titulo com TeX das revistas em texto legivel (v149: usa legivel.texto, o mesmo do resto do site)."""
    t = re.sub(r"\s+", " ", legivel.texto(t)).strip()
    return re.sub(r"\s+[-–|:]\s+\S{0,3}(\.\.\.|…)$", "", t)      # v158: titulo cortado pela fonte (" - D...")


def _semana_html(artigos, serie=None, c2a=0, c30=0, seta="", un="artigo", c7=0):
    """Painel expansivel do tema. v157: numeros em destaque, grafico so com 6 semanas ou mais (antes disso um resumo
    por semana em barras) e a lista da semana so com afinidade media ou maior (3 a 5)."""
    artigos = artigos or []
    if not artigos and not serie:
        return ""
    ult4 = serie[-4:] if serie else []
    fatia4 = (sum(v for _, v, _ in ult4) / len(ult4)) if ult4 else 0
    cor = {"▲": "sobe", "▼": "desce"}.get(seta, "")
    c7 = max(c7 or 0, len(artigos))
    das = "das" if un == "vaga" else "dos"
    bons = [a for a in artigos if (a[3] or 0) >= 3]
    n_top = sum(1 for a in bons if a[3] >= 5)
    numeros = ("<div class='tp-stats'>"
               f"<p><b>{c7}</b><span>{un}s nos últimos 7 dias</span></p>"
               f"<p><b class='{cor}'>{100 * fatia4:.1f}%{(' ' + seta) if seta else ''}</b><span>{das} {un}s das últimas 4 semanas</span></p>"
               f"<p><b>{len(bons)}</b><span>de afinidade média ou maior na semana</span></p></div>")
    if bons:
        lista = "<ol class='tp-lista'>" + "".join(
            f"<li{' class=tp-top' if n >= 5 else ''}>{afinidade(n, mini=True)}"
            f"<a href='{esc(url_segura(link))}' target='_blank' rel='noopener'>{esc(_sem_tex(titulo))}</a>"
            + (f"<span class='tag'>{esc(rev)}</span>" if rev else "") + "</li>"
            for titulo, link, rev, n in bons) + "</ol>"
        titulo_lista = (f"<h4>Afinidade média ou maior na semana<small>{len(bons)} de {c7}; somem após 1 semana</small></h4>")
    else:
        nenhum = "Nenhuma" if un == "vaga" else "Nenhum"
        lista = (f"<p class='tp-vazio'>{nenhum} {un} de afinidade média ou maior neste tema nos últimos 7 dias"
                 + (f" ({c7} no total, todos de afinidade baixa)" if c7 else "") + ".</p>")
        titulo_lista = "<h4>Afinidade média ou maior na semana</h4>"
    texto = f"Ver {len(bons)} da semana e a tendência" if bons else "Ver a tendência"
    marca = f"<span class='tm-a5'>{n_top} com afinidade 5</span>" if n_top else ""
    return (f"<details class='tema-mais'><summary><span class='tm-txt'>{texto}</span>{marca}</summary>"
            f"<div class='tema-painel'>{numeros}<h4>Tendência semanal<small>% {das} {un}s de cada semana com o tema"
            f"{'; a linha é a média de 4 semanas' if serie and len(serie) >= SEMANAS_GRAFICO else ''}</small></h4>"
            f"{_grafico_grande(serie, un)}{titulo_lista}{lista}</div></details>")


def _bloco_temas(titulo, dados, legenda):
    """Todos os assuntos dos ultimos 2 anos (v151: lista de cartoes como as outras paginas do site).
    Cada assunto: nome, numero dos ultimos 30 dias, barra, 2 anos e o painel expansivel."""
    lista, total, total_mes, tendencia = dados or ([], 0, 0, False)
    un_l = "artigo" if titulo.startswith("Temas dos artigos") else "vaga"
    qtd = (f"{total_mes} itens nos últimos 30 dias" + (f", {total} em 2 anos" if total != total_mes else "")
           + f" · {len(lista)} assuntos")
    topo = (f"<header class='temas-cab'><h2>{esc(titulo)}</h2><p class='qtd'>{qtd}</p></header>"
            f"<details class='como-ler'><summary>Como ler esta página</summary>"
            f"<p class='legenda'>{legenda} Cada item conta uma vez por assunto. O número grande e a barra são dos "
            "últimos 30 dias; embaixo, os 2 anos"
            + (". ▲▼: o assunto subiu ou caiu no último mês em relação ao resto dos 2 anos" if tendencia else
               ". As setas ▲▼ (o que subiu ou caiu no último mês) aparecem com 60 dias de histórico")
            + ". ✦: tema descoberto sozinho (palavras-chave e expressões que passaram a se repetir)"
            + ". A barra dourada à esquerda marca os assuntos com mais itens de afinidade 4 ou 5"
            + ".</p></details>")
    if not lista:
        return ("<div class='temas'>" + topo
                + "<p class='vazio'>Ainda sem dados: a contagem começa na próxima atualização.</p></div>")
    maior = max(x[2] for x in lista) or 1
    fortes = sorted((x[7] for x in lista if len(x) > 7 and x[7]), reverse=True)
    corte_forte = max(3, fortes[len(fortes) // 4] if fortes else 3)
    linhas = []
    for nome, c, c30, seta, *resto in lista:
        marca = (f" <span class='{'sobe' if seta == '▲' else 'desce'}'>{seta}</span>" if seta else "")
        nf = resto[3] if len(resto) > 3 else 0
        forte = nf >= corte_forte
        selo = (f"<span class='tag tag-forte' title='{nf} {un_l}s de afinidade 4 ou 5 nos últimos 6 meses'>"
                f"{nf} de afinidade 4-5</span>" if forte else "")
        meta = (f"2 anos: {c} · " if c != c30 else "") + f"{100 * c30 / max(total_mes, 1):.0f}% dos últimos 30 dias"
        painel = (_semana_html(resto[1], resto[0], c, c30, seta, un_l, resto[2] if len(resto) > 2 else len(resto[1]))
                  if len(resto) > 1 else "")
        linhas.append(f"<li class='tema{' forte' if forte else ''}'>"
                      f"<div class='tema-l1'><h3>{esc(nome)}{marca}</h3>"
                      f"<span class='tema-n' title='últimos 30 dias'><b>{c30}</b><small>30 dias</small></span></div>"
                      f"<div class='tema-barra'><span style='width:{100 * c30 / maior:.0f}%'></span></div>"
                      f"<div class='tema-meta'><span>{meta}</span>{selo}</div>{painel}</li>")
    return ("<div class='temas'>" + topo + _destaques_temas(lista, un_l, tendencia)
            + f"<h3 class='temas-sub'>Todos os assuntos <span class='n'>{len(lista)}</span></h3>"
            + "<ol class='temas-lista'>" + "".join(linhas) + "</ol></div>")


def _destaques_temas(lista, un, tendencia):
    """v157: destaques em duas colunas de barras (antes eram 3 linhas de pilulas cinza que repetiam os mesmos temas).
    Mais frequentes: barra dos ultimos 30 dias com a ultima semana em tom mais forte (junta "no mes" e "na semana").
    Mais fortes para voce: temas com mais itens de afinidade 4 ou 5 em 6 meses (barra dourada)."""
    def c7(x):
        return (x[6] if len(x) > 6 else len(x[5]) if len(x) > 5 else 0) or 0

    def nf(x):
        return (x[7] if len(x) > 7 else 0) or 0
    fortes = sorted((x for x in lista if nf(x)), key=lambda x: -nf(x))[:6]
    nomes_fortes = {x[0] for x in fortes}
    subindo = sorted((x for x in lista if x[3] == "▲"), key=lambda x: -x[2])[:6] if tendencia else []
    freq = subindo or sorted(lista, key=lambda x: -x[2])[:6]
    tit = "Subindo no mês" if subindo else "Mais frequentes"

    def barras(itens, valor, sub, classe=""):
        topo = max((valor(x) for x in itens), default=0) or 1
        linhas = []
        for x in itens:
            v = valor(x)
            semana = (f"<i class='td-sem' style='width:{100 * min(c7(x), v) / topo:.0f}%'></i>" if not classe else "")
            estrela = ("<span class='td-estrela' title='também está entre os de afinidade 4 ou 5'>★</span>"
                       if not classe and x[0] in nomes_fortes else "")
            linhas.append(f"<li><span class='td-nome' title='{esc(x[0])}'>{esc(x[0])}{estrela}</span>"
                          f"<span class='td-barra' aria-hidden='true'><i style='width:{100 * v / topo:.0f}%'></i>{semana}</span>"
                          f"<b>{v}{sub(x)}</b></li>")
        return f"<ol class='td-barras'>{''.join(linhas)}</ol>"
    cols = [f"<div class='td-col'><h3>{tit}<small>{un}s nos últimos 30 dias; o trecho mais escuro é a última semana</small></h3>"
            + barras(freq, lambda x: x[2], lambda x: f"<small>{c7(x)} na semana</small>" if c7(x) else "") + "</div>"]
    if fortes:
        cols.append("<div class='td-col td-fortes'><h3>Mais fortes para você<small>"
                    f"{un}s de afinidade 4 ou 5 nos últimos 6 meses</small></h3>"
                    + barras(fortes, nf, lambda x: "", "forte") + "</div>")
    return "<section class='temas-dest' aria-label='Destaques'>" + "".join(cols) + "</section>"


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
                     f"{' aria-current=page' if i == atual else ''}>{icone_sec(rot.split('<')[0])}{rot}</a>"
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
    # v159: versao nova de arXiv antigo (2607.x em dezembro) sai da lista dos dias, nao so perde o selo de novo
    dias = [(d, l) for d, l in ((d, [a for a in lote if not arxiv_antigo(a)]) for d, lote in dias) if l]
    for i, (d, lote) in enumerate(dias):
        destaque = i == 0
        if d is None:
            nome = "Sem data"
        elif destaque:
            # v163: o titulo diz quantos sao de fato (versao nova de arXiv antigo nao conta)
            nome = (f"Os {len(lote)} de hoje" if d >= dia_hoje else f"Os {len(lote)} mais recentes") + f" · {d:%d/%m}"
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
