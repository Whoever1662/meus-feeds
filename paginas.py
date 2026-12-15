"""Paginas do site (GitHub Pages).

Recebe os itens ja pontuados (estrelas) e os resumos guardados, e gera:
  docs/index.html        abas Fisica, Farmacia, Editais, Pos-docs, Artigos e Feeds
  docs/calendario.html   prazos, provas e resultados em calendario mensal
  docs/cal/<id>.ics      v140: um calendario por item (concurso, oportunidade, pos-doc), para o Google Agenda
  docs/e/<guid>.html     ficha de cada item: datas, temas, links de inscricao...
Nao baixa nada: so formata o que o gerar_feeds.py ja juntou.
"""
import datetime
import hashlib
import html
import re
import time
import unicodedata as _ud
from pathlib import Path
from urllib.parse import quote, urlsplit

import recorrentes as rec_mod
import resumir

FUSO = datetime.timezone(datetime.timedelta(hours=-3))
ABAS = [("hoje", "Hoje"), ("acompanhando", "Seguindo"), ("concursos", "Física"), ("farmacia", "Farmácia"),
        ("oportunidades", "Oportunidades"), ("artigos", "Artigos"), ("feeds", "Feeds")]
SECOES = ("acompanhando", "concursos", "farmacia", "oportunidades")     # abas com itens (e secoes do Hoje)
INTRO = {
    "acompanhando": "O que você segue. Toque em ☆ Seguir num edital, numa oportunidade ou num pós-doc: ele aparece "
                    "aqui e no Calendário. Os concursos vêm com o calendário lido do edital, os documentos da página "
                    "oficial, o programa e as provas anteriores, tudo já reunido pelo site.",
    "concursos": "Editais de concursos para professor de Física abertos agora. Os filtros separam por instituição.",
    "posdocs": "Vagas de pós-doutorado no Brasil e no exterior.",
    "farmacia": "Concursos e vagas para Farmácia, mais as seleções da FADE na área de saúde.",
    "oportunidades": "Bolsas, editais e chamadas (CAPES, CNPq, Oportunidades Docentes), FADE e ICTi Itaú, "
                     "e trabalhos extras pagos. Os pós-docs ficam na seção própria.",
}
DATAS = ["Inscrições", "Isenção da taxa", "Data da prova", "Resultado final"]
EVENTOS = {"Inscrições": ("Fim das inscrições", "insc"), "Isenção da taxa": ("Fim do pedido de isenção", "isen"),
           "Data da prova": ("Prova", "prova"), "Resultado final": ("Resultado final", "res")}
MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro",
         "outubro", "novembro", "dezembro"]

# v142: o CSS e o JavaScript ficam em arquivos proprios, na pasta site/ (estilo.css, comum.js,
# index.js, busca.js, arquivo.js e limpar.js). O site os copia para docs/ e as paginas os carregam
# com ?v=<hash>, para o navegador pegar a versao nova quando eles mudam.
PASTA_SITE = Path(__file__).resolve().parent / "site"
ARQ_CSS = "estilo.css"


def _ler_site(nome):
    return (PASTA_SITE / nome).read_text(encoding="utf-8")


CSS = _ler_site(ARQ_CSS)


def esc(texto):
    return html.escape(str(texto or ""), quote=True)


def url_segura(url):
    return url if urlsplit(url or "").scheme in ("http", "https") else ""


def data_br(ts):
    return datetime.datetime.fromtimestamp(ts, FUSO).strftime("%d/%m/%Y")


def dia_de(ts):
    return datetime.datetime.fromtimestamp(ts, FUSO).date()


def hoje():
    return datetime.datetime.now(FUSO).date()


def dia_do_lote(ts):
    """Dia de um lote de artigos do dia. A selecao sai na rodada da noite (22h as 6h, ver
    gerar_feeds.artigos_do_dia): a das 22h-23h59 conta para a manha seguinte, como a da 0h."""
    return (datetime.datetime.fromtimestamp(ts, FUSO) + datetime.timedelta(hours=2)).date()


def lotes_de_artigos(artigos):
    """[(dia, [artigos])], um bloco por lote publicado (os mais novos primeiro).
    v135: antes agrupava pela data do calendario, e duas noites seguidas (uma publicada depois da 0h,
    a outra antes) caiam no mesmo dia: dois lotes de 5 sob um titulo so. Agora cada lote e um bloco:
    os 5 de um lote saem com segundos de diferenca, entao uma pausa de mais de 1 h comeca outro lote."""
    lotes, ant = [], None
    for a in artigos:
        ts = a.get("data")
        d = dia_do_lote(ts) if ts else None
        if not lotes or lotes[-1][0] != d or (ts and ant and abs(ant - ts) > 3600):
            lotes.append((d, []))
        lotes[-1][1].append(dict(a, _dia=d))
        ant = ts or ant
    return lotes


def selo_prazo(ts, rotulo="inscrições até", passou="encerrado"):
    """Selo com o prazo; o JavaScript atualiza o "faltam N dias" ao abrir a pagina."""
    if not ts:
        return '<span class="prazo nd">prazo não identificado</span>'
    txt = f"{rotulo} {data_br(ts)}"
    dias = (dia_de(ts) - hoje()).days
    classe = "nd" if dias < 0 else "urgente" if dias <= 7 else "ok"
    fixo = (f"{txt} · {passou}" if dias < 0 else f"{txt} · termina hoje" if dias == 0
            else f"{txt} · falta 1 dia" if dias == 1 else f"{txt} · faltam {dias} dias")
    return (f'<span class="prazo {classe}" data-fim="{int(ts)}" data-txt="{esc(txt)}" '
            f'data-passou="{esc(passou)}">{esc(fixo)}</span>')


def selo_item(e):
    """Prazo do item; sem prazo, diz em quantos dias ele sai do site."""
    if e.get("andamento"):          # v138: inscricoes encerradas, concurso ainda em andamento
        prox = (e["andamento"] or {}).get("prox")
        if prox:
            dias = (dia_de(prox[0]) - hoje()).days
            quando = "hoje" if dias == 0 else "amanhã" if dias == 1 else data_br(prox[0])[:5]
            return (f"<span class='prazo andamento' title='Inscrições encerradas. Próxima etapa: {esc(prox[1])}, "
                    f"{data_br(prox[0])}'>em andamento · {esc(prox[1][:40])} {quando}</span>")
        return "<span class='prazo andamento'>em andamento · aguardando resultado</span>"
    if e.get("fim") and e.get("inicio") and dia_de(e["inicio"]) > hoje():
        # ainda nao abriu (dado oficial do PCI)
        return (f"<span class='prazo abre' title='inscrições de {data_br(e['inicio'])} a {data_br(e['fim'])}'>"
                f"abre {data_br(e['inicio'])[:5]} · até {data_br(e['fim'])[:5]}</span>")
    if e.get("fim"):
        dias = (dia_de(e["fim"]) - hoje()).days
        if e.get("aba") == "oportunidades" and 0 <= dias <= 14:
            # pos-docs e bolsas: o prazo perto do fim fica bem visivel
            texto = "fecha HOJE" if dias == 0 else ("fecha amanhã" if dias == 1 else f"fecha em {dias} dias")
            return f"<span class='prazo-fecha' title='inscrições até {data_br(e['fim'])}'>⏰ {texto}</span>"
        return selo_prazo(e["fim"])
    if e.get("inicio") and e["inicio"] > time.time() - 86400:
        return f"<span class='prazo nd'>inscrições a partir de {data_br(e['inicio'])}</span>"
    if e.get("expira"):
        dias = max(0, (dia_de(e["expira"]) - hoje()).days)
        return (f'<span class="prazo nd" title="Sem data de inscrição conhecida: o item sai do site sozinho">'
                f'prazo não identificado · sai em {dias} dia{"s" if dias != 1 else ""}</span>')
    return ""


def estrelas(n):
    return "★" * n + "☆" * (5 - n)


def afinidade(n, pts=None, dica="", mini=False):
    """v136: afinidade em 5 barrinhas (o mesmo desenho dos passos do funil dos previstos).
    As estrelas continuam no texto (leitores de tela, busca e copiar/colar)."""
    n = max(0, min(5, int(n or 0)))
    barras = "".join(f"<i class='{'ok' if i < n else ''}'></i>" for i in range(5))
    rot = "" if mini else (f"<span>afinidade {n}/5" + (f" · {pts} pts" if pts is not None else "") + "</span>")
    return (f"<span class='afin a{n}{' mini' if mini else ''}' title='{esc(dica or f'afinidade {n} de 5')}'>"
            f"<span class='estrelas' aria-label='{n} de 5 estrelas'>{estrelas(n)}</span>{barras}{rot}</span>")


HORAS_ATUALIZA = (0, 7, 11, 14, 17, 20)   # horarios da atualizacao automatica (Brasilia), aos 17 min


def proxima_atualizacao():
    agora = datetime.datetime.now(FUSO)
    hora = next((h for h in HORAS_ATUALIZA if h > agora.hour), None)
    return f"{hora}h17" if hora is not None else "0h17"


def _novos_menu(contagem, aba):
    n = contagem.get(aba + "_novos") or 0
    return n + (contagem.get("oportunidades_novos") or 0) if aba == "concursos" else n


def _hora_atualizado(atualizado):
    """v143 (L8): a data aparece uma vez so (o Hoje ja diz o dia); no topo fica so a hora, ou dia e hora."""
    m = re.match(r"(\d\d/\d\d)/(\d{4}) às (\S+)$", str(atualizado or ""))
    if not m:
        return str(atualizado or "")
    return f"às {m.group(3)}" if m.group(1) == f"{hoje():%d/%m}" else f"em {m.group(1)} às {m.group(3)}"


# v146: cada secao e uma pagina de verdade, com endereco limpo e sem # (fisica/, fisica/previstos/, seguindo/...).
# Os ids internos dos paineis nao mudam. Enderecos antigos com # (#concursos, #fisica/artigos, #acompanhando...)
# sao levados ao novo pelo comum.js.
ROTAS = {("hoje", 0): "", ("acompanhando", 0): "seguindo/",
         ("concursos", 0): "fisica/", ("concursos", 1): "fisica/previstos/",
         ("posdocs", 0): "fisica/posdocs/", ("posdocs", 1): "fisica/posdocs/temas/",
         ("oportunidades", 0): "fisica/oportunidades/", ("oportunidades", 1): "fisica/oportunidades/temas/",
         ("artigos", 0): "fisica/artigos/", ("artigos", 1): "fisica/artigos/temas/",
         ("farmacia", 0): "farmacia/", ("farmacia", 1): "farmacia/previstos/",
         ("calendario", 0): "calendario/", ("feeds", 0): "feeds/", ("busca", 0): "busca/"}
_GRUPO_ABA = {"oportunidades": "concursos", "posdocs": "concursos", "artigos": "concursos"}
# pagina sendo gravada agora (escrever_site muda): a subpagina aberta e a secao marcada saem prontas no HTML
_GER = {"aba": None, "pag": None}


def rota(aba, pag=0):
    """Endereco (relativo a raiz do site) de um painel e subpagina. O Hoje e a propria raiz ("./")."""
    r = ROTAS.get((aba, pag))
    if r is None:
        r = ROTAS.get((aba, 0), aba + "/")
    return r or "./"


def rota_area(aba):
    """Endereco do comeco da area de uma aba (fisica/, farmacia/, seguindo/...)."""
    return rota(aba)


# v146: um icone por aba (no celular a barra fica no pe da tela, com o icone e o nome pequeno embaixo)
_IC = {"hoje": "<circle cx='12' cy='12' r='4'/><path d='M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4'/>",
       "acompanhando": "<path d='M12 3l2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1-4.4-4.3 6.1-.9z'/>",
       "concursos": "<circle cx='12' cy='12' r='1.6'/><ellipse cx='12' cy='12' rx='9.5' ry='3.8'/><ellipse cx='12' cy='12' rx='9.5' ry='3.8' transform='rotate(60 12 12)'/><ellipse cx='12' cy='12' rx='9.5' ry='3.8' transform='rotate(120 12 12)'/>",
       "farmacia": "<rect x='3' y='8.5' width='18' height='7' rx='3.5' transform='rotate(-45 12 12)'/><path d='M9.5 9.5l5 5'/>",
       "calendario": "<rect x='3.5' y='5' width='17' height='15.5' rx='2.5'/><path d='M3.5 10h17M8 3v4M16 3v4'/>",
       "feeds": "<path d='M5 11a8 8 0 0 1 8 8M5 5a14 14 0 0 1 14 14'/><circle cx='6' cy='18' r='1.6'/>"}


def _icone(aba):
    return (f"<svg class='ic' viewBox='0 0 24 24' aria-hidden='true' fill='none' stroke='currentColor' stroke-width='1.8' "
            f"stroke-linecap='round' stroke-linejoin='round'>{_IC.get(aba, '')}</svg>")


def cabecalho(raiz, ativa, contagem, atualizado):
    inicio = raiz or "./"        # v144: a pagina inicial e a pasta (sem /index.html no endereco)
    links = []
    for aba, nome in ABAS:
        if aba in ("oportunidades", "artigos"):       # v136: secoes da aba Fisica (links antigos continuam valendo)
            continue
        n = contagem.get(aba)
        if aba == "concursos":
            n = (n or 0) + (contagem.get("oportunidades") or 0) or None
        links.append(f"<a href='{raiz}{rota_area(aba)}' data-aba='{aba}'"
                     f"{' class=ativa aria-current=page' if aba == ativa else ''}>{_icone(aba)}<span class='rot'>{nome}</span>"
                     f"<span class='n'>{n or ''}</span>"
                     + (f"<span class='n nv'>+{_novos_menu(contagem, aba)}</span>" if _novos_menu(contagem, aba) else "")
                     + "</a>")
    links.insert(len(links) - 1, f"<a href='{raiz}calendario/' data-aba='calendario'"
                    f"{' class=ativa aria-current=page' if ativa == 'calendario' else ''}>{_icone('calendario')}<span class='rot'>Calendário</span></a>")
    return (f"<a class='pular' href='#conteudo'>Pular para o conteúdo</a><header class='topo'><div class='topo-in'>"
            f"<a class='marca' href='{inicio}'><img class='logo' src='{raiz}favicon.svg' alt='' width='34' height='34'>"
            "<span><b class='serif'>Meus feeds</b><small>Concursos, editais, pós-docs e artigos, "
            "em ordem de afinidade</small></span></a>"
            "<button type='button' class='abrir-busca' aria-label='Abrir a busca' aria-expanded='false'>"
            "<svg class='ic-lupa' viewBox='0 0 24 24' aria-hidden='true' fill='none' stroke='currentColor' stroke-width='2' stroke-linecap='round'><circle cx='11' cy='11' r='6.5'/><path d='M16 16l4.5 4.5'/></svg>"
            "<svg class='ic-fechar' viewBox='0 0 24 24' aria-hidden='true' fill='none' stroke='currentColor' stroke-width='2' stroke-linecap='round'><path d='M6 6l12 12M18 6L6 18'/></svg></button>"
            f"<form class='busca' action='{raiz}busca/' role='search'>"
            "<input type='search' name='q' id='busca' placeholder='Buscar em tudo' "
            "autocomplete='off' enterkeyhint='search' aria-label='Buscar em todas as abas'></form>"
            f"<div class='quando' title='Atualizado em {esc(atualizado)}'><span class='pulso'></span>"
            f"<b>atualizado {esc(_hora_atualizado(atualizado))}</b></div></div></header>"
            f"<nav class='abas-faixa' aria-label='Abas do site'><div class='abas'>{''.join(links)}</div></nav>")


RODAPE = ("<footer class='rodape-site'><div><img src='{raiz}favicon.svg' alt='' width='22' height='22'>"
          "<b>Meus feeds</b> · gerado automaticamente a partir de páginas públicas · "
          "confira sempre o edital oficial</div><div>"
          "<a href='{inicio}'>Hoje</a> · <a href='{raiz}calendario/'>Calendário</a> · "
          "<a href='{raiz}arquivo.html'>Arquivo</a> · <a href='{raiz}saude.html'>Saúde das fontes</a> · "
          "<a href='{raiz}feeds/'>Feeds RSS</a> · <a href='#' class='ao-topo'>topo ↑</a></div></footer>")


# arquivos de site/ copiados para docs/ (o ?v= muda quando o conteudo muda)
ARQUIVOS_SITE = ("estilo.css", "comum.js", "index.js", "busca.js", "arquivo.js", "limpar.js", "sw.js", "icone-512.png")


def _versao(nome):
    return hashlib.sha1((PASTA_SITE / nome).read_bytes()).hexdigest()[:8]


def escrever_arquivos_site(saida):
    """v142: copia o CSS e os scripts de site/ para docs/ (so regrava o que mudou)."""
    for nome in ARQUIVOS_SITE:
        dados = (PASTA_SITE / nome).read_bytes()
        destino = saida / nome
        if not destino.exists() or destino.read_bytes() != dados:
            destino.write_bytes(dados)


def pagina(titulo, corpo, scripts=(), raiz="", aqui=""):
    """scripts: nomes de arquivos de site/ (alem de comum.js e limpar.js, que vao em todas as paginas)."""
    scripts = list(scripts)
    if "id='busca'" in corpo and "busca.js" not in scripts and "p-busca" not in corpo:
        scripts.append("busca.js")          # outras paginas: a busca do topo leva ao indice com ?q=
    tags = "".join(f"<script src='{raiz}{n}?v={_versao(n)}'></script>"
                   for n in ["comum.js"] + scripts + ["limpar.js"])
    # v146: pagina numa pasta (fisica/previstos/...): <base> faz todo link relativo partir da raiz do site;
    # os links de rolagem (#conteudo, topo) continuam na propria pagina.
    base = f"<base href='{'../' * aqui.count('/')}'>" if aqui else ""
    html_ = ("<!DOCTYPE html><html lang='pt-BR'><head><meta charset='utf-8'>" + base +
            # pintado antes de tudo: no Firefox o instante entre uma pagina e outra fica com as cores do site
            "<style>html{background:#f4f5f8}@media (prefers-color-scheme:dark){html{background:#14161c}}</style>"
            # v146: sem JavaScript, some o que depende dele (Seguir, Ocultar, filtros, busca, copiar), em vez de botao morto
            "<noscript><style>.seguir,.ocultar,.ferramentas,form.busca,.abrir-busca,button.copiar,button.levar,.area-seguindo,"
            ".area-buscas,.stats .urg,.stats .seg,.seguidos-barra,.salvar-busca,.limpar-busca,.mostrar-ocultos,.so-js,.chips-rapidos,.filtros,.limpar-filtros"
            "{display:none}</style></noscript>"
            "<meta name='viewport' content='width=device-width,initial-scale=1,viewport-fit=cover,interactive-widget=resizes-content'>"
            "<meta name='color-scheme' content='light dark'><meta name='robots' content='noindex,nofollow,noarchive'><meta name='theme-color' content='#eceef6' media='(prefers-color-scheme: light)'><meta name='theme-color' content='#1d2029' media='(prefers-color-scheme: dark)'>"
            "<meta name='referrer' content='strict-origin-when-cross-origin'><meta http-equiv='Content-Security-Policy' content=\"default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; worker-src 'self'; manifest-src 'self'; object-src 'none'; frame-src 'none'; base-uri 'self'; form-action 'self'\">"
            "<meta name='apple-mobile-web-app-title' content='Meus feeds'><meta name='application-name' content='Meus feeds'>"
            "<meta name='description' content='Concursos, editais, pós-docs e artigos em ordem de afinidade.'>"
            f"<link rel='icon' href='{raiz}favicon.svg' type='image/svg+xml'>"
            f"<link rel='icon' href='{raiz}icone-32.png' sizes='32x32' type='image/png'>"
            f"<link rel='apple-touch-icon' href='{raiz}icone-180.png'>"
            f"<link rel='manifest' href='{raiz}manifest.webmanifest'>"
            f"<title>{esc(titulo)}</title><link rel='stylesheet' href='{raiz}{ARQ_CSS}?v={_versao(ARQ_CSS)}'>"
            +
            f"</head><body>{corpo}{RODAPE.format(raiz=raiz, inicio=raiz or './')}{tags}</body></html>\n")
    return html_.replace("href='#", f"href='{aqui}#") if aqui else html_


# ---------------------------------------------------------------- icones
# v138: simbolo de feed (RSS) branco num quadrado indigo, a mesma cor de acento do site
# (favicon da aba do navegador, logo do topo e icone da tela inicial do celular).
FAVICON_SVG = """<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'><defs><linearGradient id='g' x1='0' y1='0'
x2='1' y2='1'><stop offset='0' stop-color='#6366f1'/><stop offset='1' stop-color='#4338ca'/></linearGradient></defs>
<rect width='64' height='64' rx='15' fill='url(#g)'/><g fill='none' stroke='#fff' stroke-width='6.5' stroke-linecap='round'>
<path d='M19.5 30.5a14 14 0 0 1 14 14'/><path d='M19.5 18a26.5 26.5 0 0 1 26.5 26.5'/></g>
<circle cx='21.5' cy='42.5' r='4.6' fill='#fff'/></svg>"""
ICONES_PNG = {
    32: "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",
    180: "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",
    192: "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",
}


def escrever_icones(saida):
    import base64
    (saida / "favicon.svg").write_text(FAVICON_SVG, encoding="utf-8")
    for n, dados in ICONES_PNG.items():
        (saida / f"icone-{n}.png").write_bytes(base64.b64decode(dados))
    (saida / "manifest.webmanifest").write_text(
        '{"name":"Meus feeds","short_name":"Meus feeds","start_url":"./","display":"standalone",'
        '"id":"./","scope":"./","lang":"pt-BR","background_color":"#f4f5f8","theme_color":"#eceef6",'
        '"description":"Concursos, editais, pós-docs e artigos em ordem de afinidade",'
        '"icons":[{"src":"icone-192.png","sizes":"192x192","type":"image/png","purpose":"any"},'
        '{"src":"icone-512.png","sizes":"512x512","type":"image/png","purpose":"any"},'
        '{"src":"icone-180.png","sizes":"180x180","type":"image/png"}]}', encoding="utf-8")


# ---------------------------------------------------------------- ficha

def _agenda(titulo, ts, detalhes=""):
    """Link do Google Agenda com um evento de dia inteiro."""
    dia = dia_de(ts)
    datas = f"{dia:%Y%m%d}/{dia + datetime.timedelta(days=1):%Y%m%d}"
    return ("https://calendar.google.com/calendar/render?action=TEMPLATE"
            f"&text={quote(titulo[:120])}&dates={datas}&details={quote(detalhes[:300])}")


def _nome_pdf(url):
    nome = url.rstrip("/").split("/")[-1].split("?")[0]
    if nome in ("file", "download", "@@download", "view"):
        nome = url.rstrip("/").split("/")[-3] if url.count("/") > 3 else nome
    nome = re.sub(r"\.pdf$", "", nome, flags=re.I).replace("_", " ").replace("-", " ")
    return (nome[:70] or "documento") + " (PDF)"


def ficha(e, contagem, atualizado):
    """HTML da ficha de um item."""
    reg = e.get("registro") or {}
    campos = dict(resumir.campos_do_registro(reg))
    titulo = e["titulo"]
    fim = e.get("fim")
    topo = (f"<div class='ficha-topo'><a class='voltar' href='../{rota(_aba_link(e))}'>← {esc(e['etiqueta'])}</a>"
            f"<h1 class='serif'>{esc(titulo)}</h1><div class='linha1'>{afinidade(e['estrelas'], mini=True)}"
            f"<span>{esc(e['ranking_nome'])} {esc(e['nivel'])} · {e['pontos']} pontos</span>"
            + ("<span class='destaque'>DESTAQUE · 5 ESTRELAS</span>" if e["estrelas"] == 5 else "")
            + ("<span class='selo-novo'>NOVO HOJE</span>" if e.get("novo") else "") + "</div></div>")

    # coluna lateral: prazo, botoes, estrelas, documentos
    lado = ["<div class='secao'><h2>Prazo</h2><div class='grande'>"
            + (selo_item(e) or "<span class='prazo nd'>não identificado</span>") + "</div>"]
    if url_segura(e["link"]):
        lado.append(f"<a class='botao' href='{esc(url_segura(e['link']))}'>Abrir página do edital</a>")
    # v138: so links do proprio orgao, de banca ou de site publico; nunca a URL crua no botao
    vistos_insc = set()
    for texto, url in reg.get("inscricao") or []:
        if url_segura(url) and url not in vistos_insc and resumir.link_de_inscricao_ok(url, e["link"]):
            vistos_insc.add(url)
            rot = resumir.rotulo_inscricao(texto)
            lado.append(f"<a class='botao' href='{esc(url_segura(url))}' title='{esc(url)}'>"
                        + (f"Inscrição: {esc(resumir.cortar(rot, 48))}" if rot else "Fazer a inscrição") + "</a>")
            if len(vistos_insc) >= 2:
                break
    if fim:
        lado.append(f"<a class='botao sec' href='{esc(_agenda('Prazo: ' + titulo, fim, e['link']))}'>"
                    "Pôr o prazo no Google Agenda</a>")
    lado.append("</div>")
    if e.get("provas"):
        lado.append("<div class='secao' id='provas'><h2>Provas anteriores (PCI)</h2><ul class='provas-ficha'>"
                    + "".join(f"<li><a href='{esc(url_segura(l))}'>{esc(d)}</a><span class='pts'>{esc(o)} · {esc(str(a or ''))}"
                              + (f" · {esc(org)}" if org else "") + "</span></li>"
                              for d, o, a, org, l in e["provas"] if url_segura(l))
                    + f"</ul><p class='legenda'>Busca no PCI: “{esc(e.get('provas_busca', ''))}”.</p></div>")
    if e.get("motivos"):
        lado.append(f"<div class='secao'><h2>Por que afinidade {e['estrelas']} de 5</h2>"
                    "<div class='meta'>" + "".join(f"<span class='tag'>{esc(m)}</span>" for m in e["motivos"])
                    + "</div></div>")
    pdfs = [html.unescape(u) for u in (reg.get("pdfs") or re.findall(r'href="([^"]+)">\[PDF', reg.get("html") or ""))]
    pdfs = [u for u in pdfs if url_segura(u)]
    if pdfs:
        lado.append("<div class='secao'><h2>Documentos</h2><ul>"
                    + "".join(f"<li><a href='{esc(url_segura(u))}'>{esc(_nome_pdf(u))}</a></li>" for u in pdfs) + "</ul></div>")

    # coluna principal
    meio = []
    if not campos:
        resumo = e.get("descricao_html") or ""
        resumo = re.sub(r"^(?:\s*<p><b>[^<]*</b> \(-?\d+ pontos\).*?</p>)+", "", resumo, flags=re.S)
        meio.append("<div class='secao'><h2>Resumo</h2>"
                    + (resumo or "<p>Este item ainda não foi lido. O sistema lê aos poucos os que ficaram "
                       "sem resumo; volte depois da próxima atualização.</p>") + "</div>")
    else:
        linhas = []
        for rotulo in DATAS:
            if campos.get(rotulo):
                d = resumir.data_do_campo(reg, rotulo)
                prova = rotulo == "Data da prova"
                if d and rotulo == "Inscrições" and not d[1]:
                    # data solta: e o inicio (ou nao da para saber), nao o prazo final
                    extra = (f"<span class='prazo nd'>início em {data_br(d[0])} · fim não identificado</span>")
                else:
                    extra = selo_prazo(d[0], "em" if prova else "até", "já passou" if prova else "encerrado") if d else ""
                linhas.append(f"<tr><td>{esc(rotulo)}</td><td>{esc(campos[rotulo])}<br>{extra}</td></tr>")
        if linhas:
            meio.append("<div class='secao'><h2>Datas importantes</h2><table class='datas'>"
                        + "".join(linhas) + "</table></div>")
        info = []
        for rotulo, valor in campos.items():
            if rotulo in DATAS or rotulo == "Temas da prova":
                continue
            if isinstance(valor, str) and (len(valor.strip(" .:")) < 4 or valor.rstrip().endswith(":")):
                continue                     # campo que veio vazio ("Pré-Requisitos:")
            valor_html = ("<ul>" + "".join(f"<li>{esc(v)}</li>" for v in valor) + "</ul>"
                          if isinstance(valor, list) else esc(valor))
            if rotulo == "Remuneração" and e.get("salario_brl"):
                valor_html += (f"<br><b class='salario-brl'>{esc(e['salario_brl'])}</b> "
                               "<span class='pts'>(câmbio do BCE, aproximado)</span>")
            if rotulo == "Documentos pedidos" and isinstance(valor, str):
                valor_html = "<ul class='docs'>" + "".join(f"<li>{esc(v.strip())}</li>" for v in valor.split(";")) + "</ul>"
            info.append(f"<dt>{esc(rotulo)}</dt><dd>{valor_html}</dd>")
        if info:
            meio.append("<div class='secao'><h2>Sobre a vaga</h2><dl>" + "".join(info) + "</dl></div>")
        temas = campos.get("Temas da prova") if e["aba"] in ("concursos", "farmacia", "acompanhando") else None
        if temas:
            lista = temas if isinstance(temas, list) else [t.strip(" .") for t in re.split(r";|\n", temas) if t.strip(" .")]
            lista = [t for t in lista if not resumir.frase_de_regra(t)]  # tira "a prova tera 50 minutos..."
            if lista:
                meio.append("<div class='secao'><h2>Temas da prova</h2><ul class='temas'>"
                            + "".join(f"<li>{esc(t)}</li>" for t in lista) + "</ul></div>")
    meio.append("<p class='legenda'>Extraído automaticamente da página e dos PDFs do edital. "
                "Confira sempre no edital oficial.</p>")
    corpo = (cabecalho("../", e["aba"], contagem, atualizado) + "<main id='conteudo'>" + topo
             + f"<div class='grade'><div>{''.join(meio)}</div><aside class='lateral'>{''.join(lado)}</aside></div></main>")
    return pagina(titulo, corpo, raiz="../")


# ---------------------------------------------------------------- inicio

def _card_compacto(e):
    """Linha curta (aba Hoje): estrelas, titulo, fonte e prazo."""
    org, loc = _orgao_local(e)
    return (f"<div class='card compacto s{e['estrelas']}{' novo' if e.get('novo') else ''}' data-id='{e['guid']}' "
            f"data-s='{e['estrelas']}' data-pts='{e['pontos']}' data-ord='{int(e.get('fim') or 0)}'"
            + attrs_busca(e.get("titulo") or "", org, loc, e.get("etiqueta") or "", " ".join(e.get("motivos") or []))
            + ">"
            "<button class='ocultar' aria-label='Ocultar este item neste navegador' "
            "title='Tirar este item do site (neste navegador)'>✕</button>"
            + afinidade(e["estrelas"], dica=f"afinidade {e['estrelas']} de 5 · {e['pontos']} pontos", mini=True)
            + f"<h3><a href='e/{e['guid']}.html'>{esc(e['titulo'])}</a></h3>"
            f"<div class='meta'><span class='tag'>{esc(e['etiqueta'])}</span>"
            + selo_item(e) + "</div>"
            "</div>")


def _cargos_curto(cargos):
    """'PROFESSOR SUBSTITUTO - FÍSICA GERAL' -> 'Física geral'; junta os repetidos."""
    vistos = []
    for c in cargos:
        parte = c.split(" - ", 1)[-1] if " - " in c else c
        parte = parte.strip().capitalize()
        if parte not in vistos:
            vistos.append(parte)
    texto = " · ".join(vistos[:4]) + (f" · +{len(vistos) - 4}" if len(vistos) > 4 else "")
    return "Cargo: " + texto if len(vistos) == 1 else "Cargos: " + texto


def _selo_local(e):
    """Cidade e pais da vaga (pos-doc no exterior), se o resumo achou."""
    local = dict(resumir.campos_do_registro(e.get("registro") or {})).get("Local")
    return f"<span class='tag local'>📍 {esc(local[:60])}</span>" if isinstance(local, str) and local else ""


_ID_OK = re.compile(r"[A-Za-z0-9_-]{1,80}")


def id_seguir(e):
    """v140: o que se segue de um item: a ficha do concurso ou, em oportunidades e pos-docs, o proprio item."""
    k = e.get("ficha") or (e.get("guid") if e.get("aba") == "oportunidades" else "")
    return k if k and _ID_OK.fullmatch(str(k)) else ""




# ---------------------------------------------------------------- v143: indice de busca e filtros
# Cada cartao leva o texto ja normalizado dos campos uteis (titulo, orgao, local, cargos, etiqueta, motivos),
# mais estado, regiao, tipo de vaga e se tem salario. A busca e os filtros do site leem so esses atributos.

_UFS = {"AC": ("Acre", "N"), "AL": ("Alagoas", "NE"), "AP": ("Amapá", "N"), "AM": ("Amazonas", "N"),
        "BA": ("Bahia", "NE"), "CE": ("Ceará", "NE"), "DF": ("Distrito Federal", "CO"), "ES": ("Espírito Santo", "SE"),
        "GO": ("Goiás", "CO"), "MA": ("Maranhão", "NE"), "MT": ("Mato Grosso", "CO"), "MS": ("Mato Grosso do Sul", "CO"),
        "MG": ("Minas Gerais", "SE"), "PA": ("Pará", "N"), "PB": ("Paraíba", "NE"), "PR": ("Paraná", "S"),
        "PE": ("Pernambuco", "NE"), "PI": ("Piauí", "NE"), "RJ": ("Rio de Janeiro", "SE"),
        "RN": ("Rio Grande do Norte", "NE"), "RS": ("Rio Grande do Sul", "S"), "RO": ("Rondônia", "N"),
        "RR": ("Roraima", "N"), "SC": ("Santa Catarina", "S"), "SP": ("São Paulo", "SE"), "SE": ("Sergipe", "NE"),
        "TO": ("Tocantins", "N")}
REGIOES = {"NE": "Nordeste", "N": "Norte", "CO": "Centro-Oeste", "SE": "Sudeste", "S": "Sul",
           "BR": "Nacional", "EX": "Exterior"}


def norm(txt):
    """Sem acento, minusculas, hifen e pontuacao viram espaco (a mesma regra do comum.js)."""
    t = _ud.normalize("NFD", str(txt or ""))
    t = "".join(c for c in t if not _ud.combining(c)).lower()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", t).split())


# nomes mais longos primeiro ("mato grosso do sul" antes de "mato grosso")
_UF_NOMES = sorted(((norm(n), uf) for uf, (n, _) in _UFS.items()), key=lambda x: -len(x[0]))
_UF_SIGLA = re.compile(r"(?:[-/(,]\s*|\b(?:UF|IF|UFR|UE|UNI)\s?)(" + "|".join(_UFS) + r")\b|\b(" + "|".join(_UFS) + r")\)?$")
_PAISES = re.compile(r"\b(france|germany|spain|italy|portugal|usa|united states|uk|united kingdom|england|netherlands|"
                     r"switzerland|belgium|sweden|denmark|norway|finland|austria|poland|czech|japan|china|canada|"
                     r"australia|singapore|korea|ireland|israel|chile|argentina|mexico|exterior)\b")


def ufs_de(texto):
    """Estados citados no texto (nome do estado ou sigla: 'UFPE', '- PE', '/PE')."""
    achou = []
    n = " " + norm(texto) + " "
    for nome, uf in _UF_NOMES:
        if f" {nome} " in n and uf not in achou:
            achou.append(uf)
            n = n.replace(f" {nome} ", " ")
    for m in _UF_SIGLA.finditer(str(texto or "")):
        uf = m.group(1) or m.group(2)
        if uf and uf not in achou:
            achou.append(uf)
    return achou[:3]


def regiao_de(texto, ufs=None):
    ufs = ufs if ufs is not None else ufs_de(texto)
    if ufs:
        return _UFS[ufs[0]][1]
    if _PAISES.search(norm(texto)):
        return "EX"
    return "BR"


_TIPOS_VAGA = [("posdoc", r"pos ?doc|postdoc|post doc|pdj|pds|pnpd|pos doutor"),
               ("bolsa", r"\bbolsa|fellowship|scholarship|\bprograma\b.*\bbolsa"),
               ("substituto", r"substitut|temporari|contrato temporario|\bpss\b|selecao simplificada"),
               ("visitante", r"visitante"),
               ("efetivo", r"efetiv|concurso publico|magisterio superior|professor adjunto|classe a\b|\bebtt\b")]


def tipos_vaga(texto):
    t = norm(texto)
    return [k for k, rx in _TIPOS_VAGA if re.search(rx, t)]


# siglas e nomes que a busca tambem acha (o texto do cartao ganha os dois)
_APELIDOS = [(r"\binstituto federal\b", "if"), (r"\bsubstitut", "subst"), (r"\bprofessor", "prof"),
             (r"\bpos doutor|\bpostdoc|\bpost doc", "posdoc pos doc"), (r"\buniversidade federal\b", "uf")]


def campos_busca(titulo, orgao="", local="", resto="", motivos=""):
    """(qt, qo, q, qm): titulo, orgao, tudo (com estado, regiao e apelidos) e motivos, ja normalizados."""
    todo = " ".join(x for x in (titulo, orgao, local, resto) if x)
    ufs = ufs_de(todo)
    extra = []
    for uf in ufs:
        extra += [uf.lower(), norm(_UFS[uf][0]), norm(REGIOES[_UFS[uf][1]])]
    n = norm(todo)
    for rx, ap in _APELIDOS:
        if re.search(rx, n):
            extra.append(ap)
    return norm(titulo), norm(orgao), " ".join([n] + extra), norm(motivos)


def attrs_busca(titulo, orgao="", local="", resto="", motivos="", tipo_txt=""):
    """Atributos data-* da busca e dos filtros (B2 e B6)."""
    qt, qo, q, qm = campos_busca(titulo, orgao, local, resto, motivos)
    todo = " ".join((titulo, orgao, local, resto))
    ufs = ufs_de(todo)
    reg = regiao_de(todo, ufs)
    tipos = tipos_vaga(tipo_txt or todo)
    return (f" data-qt='{esc(qt)}' data-qo='{esc(qo)}' data-q='{esc(q)}' data-qm='{esc(qm)}'"
            f" data-uf='{' '.join(ufs)}' data-reg='{reg}' data-tipo='{' '.join(tipos)}'")


def _orgao_local(e):
    campos = dict(resumir.campos_do_registro(e.get("registro") or {}))
    org = campos.get("Instituição") or campos.get("Órgão") or e.get("_inst") or ""
    loc = campos.get("Local") or ""
    return (org if isinstance(org, str) else ""), (loc if isinstance(loc, str) else "")


def _card(e, sem_estrelas=False):
    """v143: cartao com hierarquia: titulo; orgao e local com o prazo a direita; afinidade pequena e no maximo
    dois selos; motivos numa linha que abre ao tocar; Seguir e Ocultar numa linha de acoes no pe."""
    fim = e.get("fim") or 0
    selos = ("<span class='destaque'>DESTAQUE</span>" if not sem_estrelas and e["estrelas"] == 5 else "")
    selos += "<span class='selo-novo'>NOVO HOJE</span>" if e.get("novo") else ""
    sid = id_seguir(e)
    seguir = ""
    if sid:
        seguir = (f"<button class='seguir' data-f='{esc(sid)}'" + ("" if e.get("ficha") else " data-t='o'")
                  + " aria-pressed='false' title='Seguir: o item aparece na aba Seguindo e no Calendário'>☆ Seguir</button>")
    org, loc = _orgao_local(e)
    ufs = ufs_de(" ".join((e.get("titulo") or "", org, loc)))
    onde = loc or (", ".join(ufs) if ufs else "")
    linha_org = " · ".join(x for x in (org[:90], onde[:60]) if x)
    cargos = e.get("cargos") or []
    attrs = attrs_busca(e.get("titulo") or "", org, loc,
                        " ".join([e.get("etiqueta") or "", " ".join(cargos), e.get("pci_vagas") or "",
                                  e.get("pci_formacao") or ""]), " ".join(e.get("motivos") or []),
                        " ".join([e.get("titulo") or "", e.get("etiqueta") or "", " ".join(cargos)]))
    afin = ("" if sem_estrelas else afinidade(e["estrelas"], e["pontos"], f"{e['ranking_nome']} {e['nivel']}"))
    classe = "doc" if sem_estrelas else f"s{e['estrelas']}"
    sub = (afin + f"<span class='tag tag-et'>{esc(e['etiqueta'])}</span>"
           + (f"<span class='card-selos'>{selos}</span>" if selos else "")
           + (f"<a class='tag provas' href='e/{e['guid']}.html#provas' title='Provas anteriores do mesmo órgão (PCI)'>"
              f"📝 {len(e['provas'])} prova{'s' if len(e['provas']) > 1 else ''}</a>" if e.get("provas") else "")
           + (f"<span class='tag salario' title='convertido pelo câmbio do BCE; valor bruto aproximado'>"
              f"{esc(e['salario_brl'])}</span>" if e.get("salario_brl") else ""))
    return (f"<div class='card v143 {classe}{' novo' if e.get('novo') else ''}' data-id='{e['guid']}' "
            f"data-et='{esc(e['etiqueta'])}' data-grp='{esc(e.get('aba') or '')}' data-s='{0 if sem_estrelas else e['estrelas']}' "
            f"data-pts='{e['pontos']}' data-ord='{int(fim)}' data-visto='{int(e.get('visto') or 0)}'"
            f" data-sal='{1 if e.get('salario_brl') else 0}'{attrs}>"
            f"<h3><a href='e/{e['guid']}.html'>{esc(e['titulo'])}</a></h3>"
            f"<div class='card-linha'><span class='card-org'>{esc(linha_org)}</span>{selo_item(e)}</div>"
            f"<div class='card-sub'>{sub}</div>"
            + (f"<div class='cargos'>{esc(_cargos_curto(cargos))}"
               + (f"<span class='pci-vagas'> · {esc(e['pci_vagas'])}</span>" if e.get("pci_vagas") else "")
               + "</div>" if cargos else "")
            + (f"<p class='motivos' tabindex='0' title='Toque para ver todos os motivos'>{esc(' · '.join(e['motivos']))}</p>"
               if e.get("motivos") else "")
            + f"<div class='card-acoes'>{seguir}<a class='acao abrir' href='e/{e['guid']}.html'>Abrir</a>"
              "<button class='ocultar' aria-label='Ocultar este item neste navegador' "
              "title='Tirar este item do site (neste navegador)'>✕ Ocultar</button></div>"
            + "</div>")


def _com_divisores(ordem, novos):
    """Cartoes com um divisor "Novos hoje" antes dos novos e "Anteriores" depois."""
    if not novos:
        return "".join(_card(e) for e in ordem)
    return (f"<div class='divisor novo-div'>Novos hoje · {novos}</div>"
            + "".join(_card(e) for e in ordem if e.get("novo"))
            + "<div class='divisor'>Anteriores</div>" + "".join(_card(e) for e in ordem if not e.get("novo")))


def _bloco_preparo(nome, prep, ficha=False):
    """Topo da subaba: contagem regressiva, programa, topicos para marcar, provas anteriores."""
    if not prep:
        return ""
    partes = []
    etapas = prep.get("etapas") or []
    proxima = next(((t, n) for t, n in etapas if (dia_de(t) - hoje()).days >= 0), None)
    if etapas and (proxima or len(etapas) > 1):
        if proxima:
            dias = (dia_de(proxima[0]) - hoje()).days
            grande = ("<b>Hoje</b>" if dias == 0 else f"<b>{dias}</b>") + \
                     f"<span>{'' if dias == 0 else ('dia até' if dias == 1 else 'dias até')}: {esc(proxima[1])}</span>"
            partes.append(f"<div class='contagem'>{grande}<small>{data_br(proxima[0])}</small></div>")
        else:
            partes.append(f"<div class='contagem sem'><b>✓</b><span>etapas com data já passaram</span>"
                          f"<small>última: {esc(etapas[-1][1])} ({data_br(etapas[-1][0])})</small></div>")
    elif prep.get("prova"):
        dias = (dia_de(prep["prova"]) - hoje()).days
        if dias > 0:
            grande = f"<b>{dias}</b><span>dia{'s' if dias != 1 else ''} até a prova</span>"
        elif dias == 0:
            grande = "<b>Hoje</b><span>é o dia da prova</span>"
        else:
            grande = f"<b>{-dias}</b><span>dia{'s' if dias != -1 else ''} desde a prova</span>"
        partes.append(f"<div class='contagem'>{grande}<small>{data_br(prep['prova'])}"
                      + (f" · {esc(prep['fonte_prova'])}" if prep.get("fonte_prova") else "") + "</small></div>")
    else:
        partes.append("<div class='contagem sem'><b>?</b><span>prova ainda sem data</span>"
                      + ("<small>o edital lido ainda não trouxe datas; a ficha é revista a cada poucos dias</small>"
                         if ficha else
                         "<small>a data aparece quando o edital ou a configuração trouxer a prova</small>") + "</div>")
    lado = []
    if len(etapas) > 1 or (etapas and proxima is None):
        lis = "".join(
            f"<li class='{'feita' if (dia_de(t) - hoje()).days < 0 else ('prox' if (t, n) == proxima else '')}'>"
            f"<span class='q'>{data_br(t)[:5]}</span> {esc(n)}</li>" for t, n in etapas)
        lado.append(f"<details class='etapas' open><summary>Calendário do concurso</summary><ol>{lis}</ol></details>")
    if url_segura(prep.get("programa")):
        lado.append(f"<a class='acao' href='{esc(url_segura(prep['programa']))}'>"
                    + ("Edital com o programa ↗" if ficha else "Programa da prova ↗") + "</a>")
    topicos = prep.get("topicos") or []
    if topicos:
        itens_ = "".join(
            f"<li><label><input type='checkbox' data-k='{hashlib.sha1((nome + t).encode()).hexdigest()[:10]}'>"
            f"<span>{esc(t)}</span></label></li>" for t in topicos)
        lado.append(f"<details class='topicos' open><summary>Tópicos do programa <span class='prog'>"
                    f"<span class='feitos'>0</span> de {len(topicos)} estudados</span>"
                    f"<span class='barra'><span></span></span></summary>"
                    + ("<p class='legenda'>Tirados automaticamente do programa; confira no PDF.</p>"
                       if prep.get("topicos_auto") else "")
                    + f"<ol>{itens_}</ol></details>")
    provas = prep.get("provas") or []
    if provas:
        linhas = "".join(f"<li><a href='{esc(url_segura(l))}'>{esc(d)}</a><span class='pts'>{esc(o)} · {esc(str(a or ''))}"
                         + (f" · {esc(org)}" if org else "") + "</span></li>"
                         for d, o, a, org, l in provas if url_segura(l))
        lado.append(f"<details class='provas-ant'><summary>Provas anteriores com gabarito ({len(provas)})</summary>"
                    f"<ul>{linhas}</ul><p class='legenda'>Do acervo do PCI Concursos (busca: "
                    f"“{esc(prep.get('busca_provas', ''))}”).</p></details>")
    if not lado and ficha:
        lado.append("<p class='legenda'>O site ainda não achou o programa nem provas anteriores deste concurso.</p>")
    if not lado:
        lado.append("<p class='legenda'>O programa e as provas anteriores deste concurso ainda não foram achados.</p>")
    return f"<div class='preparo' data-c='{esc(nome)}'>" + partes[0] + "<div class='prep-lado'>" + "".join(lado) + "</div></div>"


def _sem_documentos(prep):
    """Concurso sem documentos: diz se a pagina oficial falhou ou veio sem links reconheciveis."""
    n, erro = (prep.get("leitura") or (None, ""))[:2]
    url = prep.get("url") or ""
    if erro:
        motivo = f"A página oficial não abriu nesta rodada ({esc(erro[:120])})."
    elif n == 0:
        motivo = "A página oficial abriu, mas nenhum link de documento foi reconhecido (confira o <code>item</code> da linha)."
    else:
        motivo = "Nenhum documento lido da página oficial ainda."
    return (f"<p class='vazio'>{motivo}"
            + (f"<br><a href='{esc(url)}'>Abrir a página do concurso ↗</a>" if url_segura(url) else "") + "</p>")


def _ficha(fid, f):
    """v136: ficha de um concurso seguido (fica num <template>; o navegador mostra as que voce segue)."""
    etapas = f.get("etapas") or []
    prox = next(((t, n) for t, n in etapas if (dia_de(t) - hoje()).days >= 0), None)
    docs = f.get("docs") or []
    # v145: um link sem data quase sempre e parte do item com data logo acima dele na pagina oficial
    # (recurso, consulta individual, reimpressao...): vira sub-item desse item, sem repetir nomes.
    def _limpo(t):
        return re.sub(r"^[\s•·\-–]+", "", str(t or "")).strip()
    grupos = []
    for d in docs[:40]:
        if not url_segura(d.get("l")) or not _limpo(d.get("t")):
            continue
        if not d.get("d") and grupos and grupos[-1][0].get("d"):
            subs = grupos[-1][1]
            if _limpo(d["t"]).lower() not in {_limpo(x["t"]).lower() for x in subs}:
                subs.append(d)
            continue
        grupos.append((d, []))
    linhas = []
    for d, subs in grupos[:25]:
        quando = data_br(d["d"]) if d.get("d") else "sem data"
        dica = "data do documento" if d.get("d") else "o site ainda não achou a data deste documento"
        sub = ("<ul class='sub-docs'>" + "".join(
            f"<li><a href='{esc(url_segura(x['l']))}'>{esc(_limpo(x['t']))}</a></li>" for x in subs) + "</ul>") if subs else ""
        linhas.append(f"<li><span class='quando' title='{dica}'>{quando}</span>"
                      f"<div class='card doc mini-doc'><h3><a href='{esc(url_segura(d['l']))}'>{esc(_limpo(d['t']))}</a></h3>{sub}</div></li>")
    resumo = "".join(f"<div><dt>{esc(r)}</dt><dd>{esc(v)}</dd></div>" for r, v in f.get("resumo") or [])
    # v137: avisos (edital trocado no site, retificacao, errata, novo cronograma...)
    alertas = f.get("alertas") or []
    aviso = ""
    if alertas:
        itens_av = []
        for a in alertas[:5]:
            txt = esc(a.get("n") or "")
            if url_segura(a.get("l")):
                txt = f"<a href='{esc(url_segura(a['l']))}'>{txt}</a>"
            itens_av.append(f"<li><span class='q'>{data_br(a['t']) if a.get('t') else ''}</span> {txt}</li>")
        aviso = ("<div class='ficha-alertas' role='note'><b>⚠ Mudou algo neste concurso</b><ul>"
                 + "".join(itens_av) + "</ul><p class='legenda'>Confira as datas no documento antes de se "
                 "organizar por elas.</p></div>")
    fixo = bool(f.get("fixo"))
    conferida = f"conferida em {data_br(f['conferida'])}" if f.get("conferida") else "ainda não conferida na página oficial"
    rodape = (f"<p class='legenda ficha-fonte'>{conferida}"
              + (f" · <a href='{esc(f['url'])}'>página do concurso ↗</a>" if url_segura(f.get("url")) else "")
              + (" · a página oficial não abriu na última tentativa" if f.get("erro") else "") + "</p>")
    return (f"<div class='concurso ficha' data-c='f{esc(fid)}' data-f='{esc(fid)}' data-nome='{esc(f.get('nome'))}' "
            + attrs_busca(f.get("nome") or "", "", "", " ".join(str(v) for _, v in f.get("resumo") or [])) + " "
            f"data-prox='{int(prox[0]) if prox else 0}' data-proxn='{esc(prox[1]) if prox else ''}' "
            f"data-aba='{esc(f.get('aba') or '')}'"
            + (f" data-alerta='{esc(alertas[0].get('n') or '')}'" if alertas else "")
            + (" data-fixo='1'" if fixo else "") + ">"
            + aviso
            + _bloco_preparo(f.get("nome") or fid, f, ficha=True)
            + f"<div class='concurso-topo'><h2>{esc(f.get('nome'))}</h2>"
            f"<span class='qtd'>{len(docs)} documento{'' if len(docs) == 1 else 's'} na página oficial</span>"
            f"<button class='seguir' data-f='{esc(fid)}' aria-pressed='true'>"
            f"{'★ Seguindo (fixo)' if fixo else '★ Seguindo'}</button></div>"
            + (f"<dl class='ficha-resumo'>{resumo}</dl>" if resumo else "")
            + ("<ol class='linha-tempo'>" + "".join(linhas) + "</ol>" if linhas else
               "<p class='vazio'>Nenhum documento lido da página oficial ainda.</p>")
            + f"<div class='feed-concurso'><span class='fl-ico' aria-hidden='true'></span>"
            f"<span>Feed deste concurso para o seu leitor de RSS: documentos novos, avisos e próximas etapas.</span>"
            f"<a href='concurso/{esc(fid)}.xml'>abrir</a>"
            f"<button class='acao copiar' data-href='concurso/{esc(fid)}.xml'>Copiar link</button></div>"
            + f"<div class='feed-concurso cal-concurso'><span class='fl-ico cal' aria-hidden='true'></span>"
            f"<span>Calendário deste concurso: etapas, provas e resultados, para assinar no Google Agenda.</span>"
            f"<button class='acao copiar' data-href='cal/{esc(fid)}.ics'>Copiar link</button>"
            f"<a class='acao gcal' data-cal='{esc(fid)}' href='cal/{esc(fid)}.ics' target='_blank' rel='noopener'>"
            "Google Agenda</a></div>"
            + rodape + "</div>")


def _painel_acompanhando(itens, preparo=None, fichas=None):
    """Uma subaba por concurso; dentro, os documentos em ordem cronologica (linha do tempo).
    v136: os concursos seguidos no site (fichas) entram como subabas, montadas no navegador."""
    aba = "acompanhando"
    preparo = preparo or {}
    fichas = fichas or {}
    intro = f"<p class='intro'>{INTRO[aba]}</p>" if aba in INTRO else ""
    fixos = [k for k, f in fichas.items() if f.get("fixo")]
    seguidos = ("<div class='seguidos-barra'><span class='seguidos-n'></span>"
                "<button class='acao levar' hidden>Levar para outro aparelho</button>"
                "</div>"
                "<p class='vazio seguidos-vazio'>Você ainda não segue nada. Toque em <b>☆ Seguir</b> "
                "num edital de <a href='fisica/'>Física</a> ou <a href='farmacia/'>Farmácia</a>, numa "
                "<a href='fisica/oportunidades/'>oportunidade</a> ou num <a href='fisica/posdocs/'>pós-doc</a>.</p>"
                # v140: oportunidades e pos-docs seguidos (montados no navegador a partir dos cards da pagina)
                # v140: sub-abas por tipo (Fisica, Farmacia, Oportunidades, Pos-docs), so as que tem item
                "<nav class='area-nav seg-nav' aria-label='O que você segue, por tipo' hidden></nav>"
                "<div class='seguidos-itens' hidden><ul></ul></div>"
                # as fichas ficam em fichas.html, baixado so quando ha concurso seguido (index leve)
                f"<template id='t-fichas' data-src='fichas.html' data-fixos='{esc(','.join(fixos))}'></template>")
    if not itens and not preparo:
        return (f"<section class='painel' id='p-{aba}'>{intro}{seguidos}"
                "<div class='subabas' role='tablist'></div></section>")
    concursos = []
    for e in itens:
        if e["etiqueta"] not in concursos:
            concursos.append(e["etiqueta"])
    for nome in preparo:                # concurso ainda sem documentos tambem ganha subaba
        if nome not in concursos:
            concursos.append(nome)

    def quando(e):
        return e.get("publicado") or e.get("visto") or 0

    # abre na subaba do concurso com novidade mais recente
    com_novo = [e for e in itens if e.get("novo")]
    inicial = concursos.index(max(com_novo, key=quando)["etiqueta"]) if com_novo else 0
    botoes, paineis = [], []
    for i, nome in enumerate(concursos):
        docs = sorted((e for e in itens if e["etiqueta"] == nome), key=quando, reverse=True)   # ultimas primeiro
        novos = sum(1 for e in docs if e.get("novo"))
        ultimo = max((quando(e) for e in docs), default=0)
        botoes.append(f"<button class='subaba{' ativa' if i == inicial else ''}' data-c='{i}' role='tab'>"
                      f"{esc(nome)} <span class='n'>{len(docs)}</span>"
                      + (f"<span class='mais'>+{novos}</span>" if novos else "") + "</button>")
        linhas = []
        for e in docs:
            t = quando(e)
            rotulo = data_br(t) if t else "sem data"
            dica = ("data lida no próprio documento" if e.get("data_lida") else
                    "data do documento" if e.get("publicado") else "quando apareceu na página")
            linhas.append(f"<li><span class='quando' title='{dica}'>{rotulo}</span>{_card(e, sem_estrelas=True)}</li>")
        paineis.append(f"<div class='concurso{' ativo' if i == inicial else ''}' data-c='{i}'>"
                       + _bloco_preparo(nome, preparo.get(nome)) +
                       f"<div class='concurso-topo'><h2>{esc(nome)}</h2>"
                       f"<span class='qtd'>{len(docs)} documento{'' if len(docs) == 1 else 's'}"
                       + (f" · último em {data_br(ultimo)}" if ultimo else "") + "</span>"
                       + ("<button class='inverter acao'>Mais antigos primeiro ↑</button>" if docs else "") + "</div>"
                       + ("<ol class='linha-tempo'>" + "".join(linhas) + "</ol>" if linhas
                          else _sem_documentos(preparo.get(nome) or {})) + "</div>")
    return (f"<section class='painel' id='p-{aba}'>{intro}{seguidos}"
            "<div class='subabas' role='tablist'>" + "".join(botoes) + "</div>" + "".join(paineis) + "</section>")


def _painel_itens(aba, itens, quadro="", extras=()):
    if not itens:
        vazio = "<p class='vazio'>Nada aberto agora.</p>"
        nav = _nav_area(aba) if aba in PAINEIS_FISICA + ("farmacia",) else ""
        paginas_ = [p_ for p_ in [quadro, *extras] if p_]
        return (f"<section class='painel{' area-fisica' if nav else ''}' id='p-{aba}'>{nav}<p class='intro'>{INTRO.get(aba, '')}</p>"
                + (_subpaginas([(f"{_ROT_LISTA.get(aba, 'Editais')} <span class='n'>0</span>", vazio)] + paginas_)
                   if paginas_ else vazio)
                + "</section>")
    etiquetas = []
    for e in itens:
        if e["etiqueta"] not in etiquetas:
            etiquetas.append(e["etiqueta"])
    novos = sum(1 for e in itens if e.get("novo"))
    chips = [f"<button class='chip ativo' data-et=''>Todos <span class='n'>{len(itens)}</span></button>"]
    if novos:
        chips.append(f"<button class='chip' data-et='novo'>Novos hoje <span class='n'>{novos}</span></button>")
    grupos = [g for g in ("concursos", "oportunidades") if any(e.get("aba") == g for e in itens)]
    if len(grupos) > 1:           # v138: Fisica junta editais e pos-docs; o filtro separa de novo
        chips += [f"<button class='chip grupo' data-et='g:{g}'>{_NOME_GRUPO[g]} "
                  f"<span class='n'>{sum(1 for e in itens if e.get('aba') == g)}</span></button>" for g in grupos]
    intro = f"<p class='intro'>{INTRO[aba]}</p>" if aba in INTRO else ""
    lista_html = (_ferramentas(aba, itens, etiquetas, chips)
                  + "<p class='conta-itens' aria-live='polite'></p>"
                  "<div class='lista lista-grade'>" + _com_divisores(ordem_itens(itens), novos) + "</div>"
                  "<p class='sem-resultado' hidden>Nada sobrou com esta busca e estes filtros. "
                  "<button class='acao limpar-filtros'>Limpar busca e filtros</button></p>")
    lista_html = f"<div class='quadro-lista q-{aba}'>{lista_html}</div>"     # v136: painel como as colunas do funil
    nav = _nav_area(aba) if aba in PAINEIS_FISICA + ("farmacia",) else ""
    classe = " area-fisica" if nav else ""
    paginas_ = [p_ for p_ in [quadro, *extras] if p_]
    if not paginas_:
        return f"<section class='painel{classe}' id='p-{aba}'>{nav}{intro}{lista_html}</section>"
    return (f"<section class='painel{classe}' id='p-{aba}'>{nav}{intro}"
            + _subpaginas([(f"{_ROT_LISTA.get(aba, 'Editais')} <span class='n'>{len(itens)}</span>", lista_html)]
                          + paginas_) + "</section>")


def ordem_itens(itens):
    return sorted(itens, key=lambda e: (not e.get("novo"), -e["pontos"], e.get("fim") or 9e12))


_NOME_TIPO = {"efetivo": "Efetivo", "substituto": "Substituto", "visitante": "Visitante", "posdoc": "Pós-doc",
              "bolsa": "Bolsa"}


def _ferramentas(aba, itens, etiquetas, chips):
    """v143 (L2, B6, L4): busca da secao, botao Filtros, ordem e modo lista numa linha que fica presa no topo;
    os chips rapidos (Todos, Novos hoje) logo abaixo; os filtros que se somam num painel."""
    textos = [" ".join([e.get("titulo") or "", *_orgao_local(e)]) for e in itens]
    ufs, regs, tipos = {}, {}, {}
    for e, t in zip(itens, textos):
        us = ufs_de(t)
        for u in us:
            ufs[u] = ufs.get(u, 0) + 1
        r = regiao_de(t, us)
        regs[r] = regs.get(r, 0) + 1
        for k in tipos_vaga(" ".join([e.get("titulo") or "", e.get("etiqueta") or "", " ".join(e.get("cargos") or [])])):
            tipos[k] = tipos.get(k, 0) + 1

    def sel(chave, rotulo, opcoes, vazio="Todos"):
        if not opcoes:
            return ""
        return (f"<label>{rotulo}<select data-f='{chave}'><option value=''>{vazio}</option>"
                + "".join(f"<option value='{esc(v)}'>{esc(n)}</option>" for v, n in opcoes) + "</select></label>")
    op_reg = ([("NE,BR", "Nordeste e nacionais")] if "NE" in regs and "BR" in regs else []) + [
        (k, f"{REGIOES[k]} ({regs[k]})") for k in ("NE", "BR", "N", "CO", "SE", "S", "EX") if k in regs]
    filtros = (sel("reg", "Região", op_reg if len(regs) > 1 else [], "Todas")
               + sel("uf", "Estado", [(u, f"{_UFS[u][0]} ({n})") for u, n in sorted(ufs.items())] if ufs else [])
               + sel("prazo", "Prazo", [("7", "Fecha em até 7 dias"), ("30", "Fecha em até 30 dias"),
                                        ("sem", "Sem data de prazo")], "Qualquer")
               + sel("af", "Afinidade", [("4", "4 ou 5"), ("5", "Só 5")], "Qualquer")
               + sel("tipo", "Tipo de vaga", [(k, f"{_NOME_TIPO[k]} ({tipos[k]})") for k in _NOME_TIPO if k in tipos])
               + sel("et", "Etiqueta", [(t, f"{t} ({sum(1 for e in itens if e['etiqueta'] == t)})")
                                        for t in etiquetas] if len(etiquetas) > 1 else [])
               + ("<label class='ck'><input type='checkbox' data-f='sal'> Com salário</label>"
                  if any(e.get("salario_brl") for e in itens) else "")
               + "<label class='ck'><input type='checkbox' data-f='novo'> Só novos</label>"
                 "<label class='ck'><input type='checkbox' data-f='seg'> Só seguidos</label>"
                 "<button class='acao limpar-filtros'>Limpar filtros</button>")
    return ("<button type='button' class='abrir-ferr so-js' aria-expanded='false'>"
            "<svg viewBox='0 0 24 24' aria-hidden='true' fill='none' stroke='currentColor' stroke-width='2' stroke-linecap='round'><circle cx='11' cy='11' r='6.5'/><path d='M16 16l4.5 4.5'/></svg>"
            "<span>Buscar e filtrar nesta seção</span><span class='nb'></span>"
            "<svg class='seta' viewBox='0 0 24 24' aria-hidden='true' fill='none' stroke='currentColor' stroke-width='2' stroke-linecap='round'><path d='M6 9l6 6 6-6'/></svg></button>"
            f"<div class='ferramentas fixa' role='search' aria-label='Busca e filtros desta seção'>"
            "<input type='search' class='busca-aba' placeholder='Buscar nesta seção…' aria-label='Buscar nesta seção' "
            "autocomplete='off'>"
            f"<button class='acao abrir-filtros' aria-expanded='false' aria-controls='f-{aba}'>Filtros "
            "<span class='nf'></span></button>"
            "<select class='ordem' aria-label='Ordenar'><option value='novos'>Novos, depois afinidade</option>"
            "<option value='pts'>Só por afinidade</option><option value='prazo'>Prazo mais próximo</option></select>"
            "<button class='acao modo' aria-pressed='false' title='Trocar entre cartões e lista compacta'>Lista</button>"
            f"</div><div class='chips-rapidos'>{''.join(chips)}</div>"
            f"<div class='filtros' id='f-{aba}'>{filtros}</div>")


def _aba_link(e):
    """v139: secao do site onde o item aparece (pos-docs tem secao propria dentro de Fisica)."""
    return "posdocs" if e.get("aba") == "oportunidades" and rec_mod.e_posdoc(e) else e.get("aba")


_NOME_GRUPO = {"concursos": "Concursos", "oportunidades": "Pós-docs e bolsas"}
_ROT_LISTA = {"posdocs": "Pós-docs", "oportunidades": "Oportunidades"}   # v139: nome da primeira subpagina


DIAS_SEMANA = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado", "domingo"]


def _painel_hoje(por_aba, artigos, eventos, contagem, previstos=None):
    """v140: o Hoje numa ordem fixa e previsivel, sem item repetido:
    1. Seguindo: o que voce segue, com a proxima data (montado no navegador);
    2. Fecham nos proximos 7 dias: so as inscricoes do que voce segue (filtradas no navegador);
    3. Fisica e depois Farmacia: um atalho por secao, com quantos itens tem e quantos sao novos, e logo
       abaixo as novidades daquela area (so as secoes com algo novo, sempre na mesma ordem);
    4. v144: os artigos do dia, por ultimo."""
    h = hoje()
    unicos = {e["guid"]: e for aba in por_aba for e in por_aba[aba]}.values()
    novos_total = sum(1 for e in unicos if e.get("novo"))
    partes = [f"<section class='painel' id='p-hoje'><div class='hoje-topo'>"
              f"<h1 class='serif'>{DIAS_SEMANA[h.weekday()].capitalize()}, {h.day} de {MESES[h.month - 1]}</h1>"
              f"<p>{novos_total} ite{'ns' if novos_total != 1 else 'm'} novo{'s' if novos_total != 1 else ''} "
              "desde a última atualização. Primeiro o que você segue e os prazos da semana, depois "
              "Física e Farmácia, cada uma com as suas novidades, e, por último, os artigos do dia.</p></div>"]

    # 1. Seguindo
    seg = ""
    docs = [e for e in por_aba.get("acompanhando") or [] if e.get("novo")]
    if docs:          # documentos novos dos concursos da lista fixa (se houver)
        seg = ("<div class='bloco bq bq-acompanhando'>"
               + _cab_bloco(_NOME_HOJE["acompanhando"], len(docs), "documentos novos desde a última atualização",
                            "<a href='seguindo/'>ver →</a>")
               + "<div class='lista-compacta'>" + "".join(_card_compacto(e) for e in docs) + "</div></div>")
    partes.append(_area_hoje("acompanhando area-seguindo", "Seguindo",
                  "<div class='hoje-seguindo'><div class='bq-cab'><h2>O que você segue</h2>"
                  "<a href='seguindo/'>ver em Seguindo →</a></div><ul><li class='seg-vazio'>Você ainda não segue "
                  "nada. Toque em ☆ Seguir num edital, numa oportunidade ou num pós-doc e ele aparece aqui, com a "
                  "próxima data.</li></ul></div>" + seg))

    partes.append("<div class='area area-buscas' id='hoje-buscas' hidden><h2 class='area-tit'><span></span>Minhas buscas</h2>"
                  "<ul class='minhas-buscas'></ul></div>")

    # Novidades de cada area (v144: ficam dentro da area, logo abaixo dos atalhos)
    def bloco_novos(aba, nome):
        itens = por_aba.get(aba) or []
        novos = sorted((e for e in itens if e.get("novo")), key=lambda e: (-e["pontos"], e.get("fim") or 9e12))
        if not novos:
            return ""
        fortes = sum(1 for e in novos if e["estrelas"] >= 4)
        explica = (f"novo{'s' if len(novos) != 1 else ''} desde a última atualização"
                   + (f", {fortes} com 4 ou 5 de afinidade" if fortes else ""))
        return (f"<div class='bloco bq bq-{aba}'>" + _cab_bloco(nome, len(novos), explica,
                                                                f"<a href='{rota(aba)}'>ver todos ({len(itens)}) →</a>")
                + "<div class='lista-compacta'>" + "".join(_card_compacto(e) for e in novos) + "</div></div>")
    art = ""
    if artigos and artigos[0].get("data"):
        lote = lotes_de_artigos(artigos)[0][1]         # v135: o ultimo lote publicado, nao o dia do calendario
        art = ("<div class='bloco bq bq-artigos'>"
               + _cab_bloco("Artigos do dia", len(lote), "os de maior afinidade entre os lidos das revistas "
                            "na última noite", "<a href='fisica/artigos/'>ver os dos últimos 30 dias →</a>")
               + "<div class='lista lista-grade'>" + "".join(_card_artigo(a, True) for a in lote) + "</div></div>")
    nov_fis = (bloco_novos("concursos", "Editais de Física") + _previstos_do_hoje(previstos, "concursos")
               + bloco_novos("posdocs", "Pós-docs") + bloco_novos("oportunidades", "Oportunidades"))
    nov_far = bloco_novos("farmacia", "Editais de Farmácia") + _previstos_do_hoje(previstos, "farmacia")

    # 2. Prazos da semana (v144: logo depois do Seguindo; as novidades foram para dentro de cada area)
    semana = sorted((e for e in unicos if e.get("fim") and 0 <= (dia_de(e["fim"]) - h).days <= 7),
                    key=lambda e: (e["fim"], -e["estrelas"]))
    # v144: so o que voce segue; todas as linhas vao no HTML com o id de seguir e o navegador esconde o resto
    linhas = "".join(
        f"<div class='linha' data-f='{esc(id_seguir(e) or '')}' hidden>{afinidade(e['estrelas'], mini=True)}"
        f"<a href='e/{e['guid']}.html'>{esc(e['titulo'])}</a>{selo_prazo(e['fim'], 'até')}</div>"
        for e in semana if id_seguir(e))
    partes.append(_area_hoje("semana", "Esta semana",
        "<div class='bloco bq bq-prazo hoje-semana' id='hoje-semana'>"
        + _cab_bloco("Fecham nos próximos 7 dias", 0, "inscrições do que você segue que terminam nesta semana",
                     "<a href='calendario/'>calendário →</a>")
        + "<div class='linhas' hidden>" + linhas + "</div>"
        "<div class='nada semana-vazia'>Nada do que você segue termina nos próximos 7 dias.</div></div>"))

    # 4. As areas, cada secao num atalho do mesmo formato
    def n_prev(aba):
        return sum(1 for x in previstos or [] if (x.get("aba") or "concursos") == aba and not x.get("saiu")
                   and not x.get("observacao"))

    def atalho(href, pag, nome, n, novos, legenda):
        return (f"<a class='atalho' href='{rota(href, pag)}'><b>{n}</b><span>{esc(nome)}</span>"
                + (f"<i>{novos} novo{'s' if novos != 1 else ''}</i>" if novos else f"<small>{esc(legenda)}</small>")
                + "</a>")

    def conta(aba):
        itens = por_aba.get(aba) or []
        return len(itens), sum(1 for e in itens if e.get("novo"))
    n_art = len(lotes_de_artigos(artigos)[0][1]) if artigos and artigos[0].get("data") else 0
    fis = [atalho("concursos", 0, "Editais", *conta("concursos"), "abertos"),
           atalho("concursos", 1, "Previstos", n_prev("concursos"), 0, "no funil"),
           atalho("posdocs", 0, "Pós-docs", *conta("posdocs"), "abertos"),
           atalho("oportunidades", 0, "Oportunidades", *conta("oportunidades"), "abertas"),
           atalho("artigos", 0, "Artigos", n_art, 0, "no último dia")]
    far = [atalho("farmacia", 0, "Editais", *conta("farmacia"), "abertos"),
           atalho("farmacia", 1, "Previstos", n_prev("farmacia"), 0, "no funil")]
    # v144: cada area com seus atalhos e, logo abaixo, as suas novidades (o numero "novos" do topo
    # leva para a primeira area que tem novidade)
    alvo = "farmacia" if nov_far and not nov_fis else "fisica"

    def novidades(area, html_):
        ident = " id='hoje-novidades'" if area == alvo else ""
        return (f"<div class='hoje-nov'{ident}><h3 class='hoje-nov-tit'>Novidades</h3>"
                + (html_ or "<div class='nada'>Nada novo desde a última atualização.</div>") + "</div>")
    partes.append(_area_hoje("fisica", "Física", "<div class='atalhos'>" + "".join(fis) + "</div>"
                             + novidades("fisica", nov_fis)))
    partes.append(_area_hoje("farmacia", "Farmácia", "<div class='atalhos'>" + "".join(far) + "</div>"
                             + novidades("farmacia", nov_far)))
    if art:                     # v144: os artigos do dia sao a ultima coisa do Hoje
        partes.append(_area_hoje("artigos", "Artigos", art))
    partes.append("</section>")
    contagem["hoje"] = novos_total or None
    contagem["hoje_novos"] = 0
    return "".join(partes)


def _area_hoje(classe, nome, conteudo):
    return (f"<div class='area area-{classe}' id='hoje-{classe.split()[0]}'><h2 class='area-tit'><span></span>{nome}</h2>{conteudo}</div>")


_NOME_HOJE = {"concursos": "Editais de Física", "posdocs": "Pós-docs", "oportunidades": "Oportunidades",
              "farmacia": "Editais de Farmácia", "acompanhando": "Documentos dos concursos seguidos"}
# v136: a aba Fisica junta varios paineis, cada um com subpaginas
# v139: uma secao por tipo, como antes: Editais (com Previstos), Pos-docs, Oportunidades e Artigos.
# Pos-docs, Oportunidades e Artigos tem cada um a sua subpagina de Temas. Farmacia: Editais e Previstos.
_AREA_FISICA = [("concursos", 0, "Editais"), ("concursos", 1, "Previstos"), ("posdocs", 0, "Pós-docs"),
                ("oportunidades", 0, "Oportunidades"), ("artigos", 0, "Artigos")]
_AREA_FARMACIA = [("farmacia", 0, "Editais"), ("farmacia", 1, "Previstos")]
PAINEIS_FISICA = ("concursos", "posdocs", "oportunidades", "artigos")


def _nav_area(painel):
    """Barra de secoes das abas Fisica e Farmacia (o JavaScript marca a secao aberta)."""
    secoes, rotulo = (_AREA_FARMACIA, "Farmácia") if painel == "farmacia" else (_AREA_FISICA, "Física")
    return (f"<nav class='area-nav' aria-label='Seções de {rotulo}'>" + "".join(
        f"<a href='{rota(p, i)}' data-sec='{p}:{i}'{' class=ativa aria-current=page' if (p, i) == _sec_atual(painel) else ''}>{nome}</a>"
        for p, i, nome in secoes) + "</nav>")


def _sec_atual(painel):
    """Secao marcada na barra da area: a subpagina aberta, ou o comeco do painel (Temas nao esta na barra)."""
    atual = (painel, _GER["pag"] or 0) if _GER["aba"] == painel else (painel, 0)
    secs = {(p, i) for p, i, _ in _AREA_FISICA + _AREA_FARMACIA}
    return atual if atual in secs else (painel, 0)


def _cab_bloco(nome, n, explica, link=""):
    """v136: cabecalho de bloco do Hoje no desenho das colunas do funil (numero na bolinha e explicacao)."""
    return (f"<div class='bloco-topo bq-topo'><span class='funil-passo'>{n}</span>"
            f"<div><h2>{esc(nome)}</h2><small>{esc(explica)}</small></div>{link}</div>")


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
    titulo = m3.group(2) if m3 else titulo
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
            + f"<div class='motivos' style='white-space:normal'>{esc((a.get('descricao') or '')[:280])}</div></div>")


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


_TEX = {"alpha": "α", "beta": "β", "gamma": "γ", "delta": "δ", "epsilon": "ε", "theta": "θ", "lambda": "λ",
        "mu": "μ", "pi": "π", "sigma": "σ", "tau": "τ", "phi": "φ", "chi": "χ", "psi": "ψ", "omega": "ω",
        "Delta": "Δ", "Gamma": "Γ", "Omega": "Ω", "times": "×", "pm": "±", "sim": "~", "approx": "≈"}


def _sem_tex(t):
    """Titulo com TeX das revistas ($\\alpha\\text{-}\\mathrm{MnTe}$) em texto legivel (α-MnTe)."""
    if "$" not in t and "\\" not in t:
        return t
    t = re.sub(r"\\(?:text|mathrm|mathbf|mathit|rm|bf|it)\s*\{([^{}]*)\}", r"\1", t)
    t = re.sub(r"\\([A-Za-z]+)", lambda m: _TEX.get(m.group(1), m.group(1)), t)
    t = re.sub(r"_\{([^{}]*)\}|_(\w)", lambda m: m.group(1) or m.group(2), t)
    t = re.sub(r"\^\{([^{}]*)\}|\^(\w)", lambda m: m.group(1) or m.group(2), t)
    return re.sub(r"\s+", " ", t.replace("$", "").replace("{", "").replace("}", "")).strip()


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
            f"<p class='legenda'>{legenda} Cada item conta uma vez por assunto. A barra e o número são dos "
            "últimos 2 anos; a coluna da direita, dos últimos 30 dias"
            + (". ▲▼: o assunto subiu ou caiu no último mês em relação ao resto dos 2 anos" if tendencia else
               ". As setas ▲▼ (o que subiu ou caiu no último mês) aparecem com 60 dias de histórico")
            + ". ✦: tema descoberto sozinho (palavras-chave e expressões que passaram a se repetir)"
            + ". A linha embaixo de cada assunto é a tendência semanal (média de 4 semanas, até 2 anos)"
            + ".</p>")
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


_SITUACAO = {"edital": ("Edital publicado", "ed"), "banca": ("Banca definida", "ba"), "autorizado": ("Autorizado", "au"),
             "recursos": ("Cargos liberados", "re"), "anunciado": ("Anunciado", "an"),
             "encerrado": ("Encerrado", "en")}
_TIPO = {"escola": "Rede de ensino", "universidade": "Universidade", "instituto": "Instituto federal",
         "militar": "Forças Armadas", "nacional": "Nacional", "saude": "Saúde estadual",
         "federal": "Órgão federal", "pericia": "Perícia oficial"}


_LEGENDA_PREV = {
    "concursos": "Concursos de professor de Física que ainda não têm edital",
    "farmacia": "Concursos com vagas para farmacêutico, no Nordeste ou nacionais, que ainda não têm edital",
}

# v134: os previstos viram um funil de 3 etapas, da mais incerta a mais perto do edital.
# "recursos" (cargos liberados, so das linhas manuais antigas) fica junto de "autorizado".
_FUNIL = [("anunciado", "Anunciado", "uma fonte confiável diz que vai ter concurso"),
          ("autorizado", "Autorizado", "o governo ou o conselho autorizou as vagas"),
          ("banca", "Banca definida", "a banca foi escolhida: falta só o edital")]
_ETAPA_FUNIL = {"anunciado": 0, "recursos": 1, "autorizado": 1, "banca": 2, "edital": 2}
DIAS_PREV_NOVO = 7


HORAS_PREV_HOME = 20         # v142: previsto so aparece no Hoje se o cartao mudou nesta janela


def _prev_novo(x):
    return bool(x.get("nasceu")) and time.time() - x["nasceu"] < DIAS_PREV_NOVO * 86400


def _cartao_previsto(x, rotulo_aba=""):
    etapa = _ETAPA_FUNIL.get(x["situacao"], 0)
    rot, cls = _SITUACAO.get(x["situacao"], ("Previsto", "an"))
    novo = _prev_novo(x)
    passos = "".join(f"<i class='{'ok' if i <= etapa else ''}' title='{esc(n)}'></i>"
                     for i, (_, n, _) in enumerate(_FUNIL)) + "<i title='Edital'></i>"
    desde = f" desde {data_br(x['mudou'])}" if x.get("mudou") else ""
    linhas = [f"<div class='prev-passos'>{passos}<span>{esc(rot.lower())}{desde}</span></div>"]
    selos = []                                    # v136: o que a maquina conferiu
    if x.get("area_ok"):
        selos.append(f"<span class='prev-selo ok' title='a notícia cita vaga de {esc(x['area_ok'])}'>"
                     f"✓ cita {esc(x['area_ok'])}</span>")
    if x.get("confianca"):
        selos.append(f"<span class='prev-selo conf-{esc(_sem_acento_classe(x['confianca']))}' "
                     f"title='pelo peso das fontes: oficial 3, portal de concurso 2, jornal 1'>"
                     f"confiança {esc(x['confianca'])}</span>")
    if x.get("verificado"):
        selos.append(f"<span class='prev-selo' title='busquei prova, gabarito ou edital mais novos e não achei'>"
                     f"conferido em {data_br(x['verificado'])}</span>")
    if x.get("observacao"):
        selos.append(f"<span class='prev-selo obs'>{esc(x.get('obs_motivo') or 'área não confirmada')}</span>")
    if selos:
        linhas.append("<div class='prev-selos'>" + "".join(selos) + "</div>")
    if x.get("resumo"):
        alvo = x.get("link") or ""
        linhas.append("<p class='prev-resumo'>" + (f"<a href='{esc(url_segura(alvo))}' target='_blank' rel='noopener'>"
                                                     f"{esc(x['resumo'])}</a>" if url_segura(alvo) else esc(x["resumo"]))
                      + "</p>")
    info = [(k, x.get(c)) for k, c in (("Exigência", "exigencia"), ("Quando", "quando")) if x.get(c)]
    if x.get("noticia_fim"):
        info.append(("Na notícia", f"data mais recente citada: {data_br(x['noticia_fim'])}"))
    if info:
        linhas.append("<dl class='prev-info'>" + "".join(f"<dt>{k}</dt><dd>{esc(v)}</dd>" for k, v in info) + "</dl>")
    # fonte visivel sempre: os sites das noticias mais recentes (uma por site), cada um com link
    fontes = [f for f in x.get("fontes") or [] if url_segura(f.get("l") or "")]
    if not fontes and url_segura(x.get("link") or ""):
        host = urlsplit(x["link"]).netloc.removeprefix("www.").removeprefix("site.")
        fontes = [{"f": x.get("fonte") or host, "l": x["link"], "t": x.get("resumo") or "", "d": None}]
    if fontes:
        n = x.get("n_noticias") or len(fontes)
        links = ", ".join(f"<a href='{esc(url_segura(f['l']))}' target='_blank' rel='noopener' title='{esc(f.get('t') or '')}'>"
                          f"{esc(f.get('f') or 'fonte')}</a>" for f in fontes)
        linhas.append(f"<div class='prev-rodape'>{n} notícia{'s' if n != 1 else ''} · Fontes: {links}</div>")
    return (f"<article class='prev prev-{cls}{' prev-novo' if novo else ''}' data-s='{esc(x['situacao'])}' "
            f"data-id='p{hashlib.sha1(norm(x['nome']).encode()).hexdigest()[:10]}'"
            + attrs_busca(x["nome"], _TIPO.get(x.get("tipo"), x.get("tipo") or ""), "",
                          " ".join(str(x.get(k) or "") for k in ("resumo", "exigencia", "quando", "area_ok")), "", "-")
            + ">"
            f"<div class='prev-topo'><span class='prev-tipo'>{esc((rotulo_aba + ' · ') if rotulo_aba else '')}"
            f"{esc(_TIPO.get(x.get('tipo'), x.get('tipo') or ''))}</span>"
            + ("<span class='selo-novo'>NOVO</span>" if novo else "") + "</div>"
            f"<h3>{esc(x['nome'])}</h3>" + "".join(linhas) + "</article>")


def _sem_acento_classe(txt):
    return {"média": "media"}.get(txt, re.sub(r"[^a-z]", "", str(txt).lower()))


def _rotulo_previstos(previstos):
    novos = sum(1 for x in previstos if _prev_novo(x))
    return (f"Previstos <span class='n'>{len(previstos)}</span>"
            + (f"<span class='n novos' title='novos nos últimos {DIAS_PREV_NOVO} dias'>+{novos}</span>" if novos else ""))


def _previstos_adiados(previstos, aba):
    """v144 (L10): a subpagina Previstos (funil) vai para docs/partes/ e so baixa quando abre ou quando a busca
    precisa dela; o rotulo com o numero continua na barra."""
    q = _quadro_previstos(previstos, aba)
    if not q:
        return ""
    return (q[0], _adiado(f"previstos-{aba}", q[1], busca=True))


def _quadro_previstos(previstos, aba="concursos"):
    """Subpagina "Previstos" de uma aba (Fisica, Farmacia): funil anunciado -> autorizado -> banca definida."""
    todos = [x for x in previstos or [] if (x.get("aba") or "concursos") == aba]
    previstos = [x for x in todos if not x.get("saiu") and not x.get("observacao")]
    observa = _observacao_previstos([x for x in todos if x.get("observacao") and not x.get("saiu")], aba)
    saidas = _saidas_previstos([x for x in todos if x.get("saiu")])
    como = ("<p class='legenda prev-legenda'>" + _LEGENDA_PREV.get(aba, "Concursos previstos")
            + ". Cada concurso aparece uma vez só, juntando todas as notícias sobre ele (Gran e Google Notícias, "
              "com peso pela confiabilidade do site). Ele anda da esquerda para a direita; quando o edital sai, "
              "deixa esta página e passa a aparecer em <b>Editais abertos</b>. Notícia de concurso de ano "
              "anterior, de prova ou de resultado não cria cartão; previsão com mais de 2 meses só entra depois "
              "de eu conferir que nada mais novo saiu. Em universidade e instituto federal o cartão só entra "
              "se alguma notícia citar vaga da sua área. As mudanças chegam também no feed "
              "<i>Previstos</i> desta aba (aba Feeds).</p>")
    if not previstos:                   # a subpagina aparece mesmo vazia, para nao sumir do site
        return (_rotulo_previstos([]), como + "<p class='vazio'>Nenhum concurso previsto no momento. Os cartões "
                "aparecem sozinhos quando sai notícia de um concurso previsto do Nordeste ou nacional (se for só "
                "anunciado, precisa ser confirmado por mais de uma fonte).</p>" + observa + saidas)
    colunas = []
    for i, (sit, nome, explica) in enumerate(_FUNIL):
        daqui = sorted((x for x in previstos if _ETAPA_FUNIL.get(x["situacao"], 0) == i),
                       key=lambda x: (not _prev_novo(x), -(x.get("mudou") or 0)))
        cls = _SITUACAO.get(sit, ("", "an"))[1]
        cards = "".join(_cartao_previsto(x) for x in daqui) or "<p class='funil-vazio'>Nenhum agora.</p>"
        colunas.append(f"<section class='funil-col prev-{cls}'><header class='funil-topo'>"
                       f"<span class='funil-passo'>{i + 1}</span><div><b>{nome}</b> <span class='n'>{len(daqui)}</span>"
                       f"<small>{explica}</small></div></header>{cards}</section>")
    fim = ("<div class='funil-fim'><span class='funil-passo'>4</span><div><b>Edital publicado</b>"
           "<small>sai daqui e vai para Editais abertos (com prazo e estrelas)</small></div></div>")
    html_ = como + f"<div class='funil'>{''.join(colunas)}</div>{fim}" + observa + saidas
    return (_rotulo_previstos(previstos), html_)


def _previstos_do_hoje(previstos, aba=None):
    """v136: bloco do Hoje com os previstos novos ou que avancaram, com o mesmo cartao do funil.
    v140: um bloco por area (aba). v142: so entra o cartao que nasceu ou mudou nas ultimas
    HORAS_PREV_HOME horas (a mesma janela de "novo" dos editais). Sem nada novo, nao aparece."""
    agora = time.time()
    def mexeu(x):
        return any(agora - (x.get(k) or 0) < HORAS_PREV_HOME * 3600 for k in ("nasceu", "mudou"))
    lista = [x for x in previstos or [] if not x.get("saiu") and not x.get("observacao")
             and (aba is None or (x.get("aba") or "concursos") == aba) and mexeu(x)]
    if not lista:
        return ""
    nomes = dict(ABAS)
    lista.sort(key=lambda x: (not _prev_novo(x), -_ETAPA_FUNIL.get(x["situacao"], 0), -(x.get("mudou") or 0)))
    novos = sum(1 for x in lista if _prev_novo(x))
    explica = (f"{novos} novo{'s' if novos != 1 else ''}" if novos else "") + \
              (" e " if novos and len(lista) > novos else "") + \
              (f"{len(lista) - novos} com atualização" if len(lista) > novos else "") + " desde ontem"
    abas = sorted({x.get("aba") or "concursos" for x in lista}, key=lambda a: [k for k, _ in ABAS].index(a)
                  if a in nomes else 99)
    links = " · ".join(f"<a href='{rota(a, 1)}'>{'ver o funil' if aba else 'funil de ' + nomes.get(a, a)} →</a>"
                       for a in abas)
    cards = "".join(_cartao_previsto(x, rotulo_aba="" if aba else nomes.get(x.get("aba") or "concursos"))
                    for x in lista[:6])
    mais = (f"<p class='legenda'>e mais {len(lista) - 6} na subpágina Previstos.</p>" if len(lista) > 6 else "")
    titulo = {"concursos": "Previstos de Física", "farmacia": "Previstos de Farmácia"}.get(aba, "Concursos previstos")
    return ("<div class='bloco bq bq-previstos'>" + _cab_bloco(titulo, len(lista), explica,
                                                                 f"<span class='bq-links'>{links}</span>")
            + f"<div class='prev-hoje'>{cards}</div>{mais}</div>")


def _radar_previstos(previstos, aba, so_link=False):
    """Linha "Radar" do Hoje: previstos novos ou que mudaram de etapa nos ultimos 7 dias (link para o funil)."""
    lista = [x for x in previstos or [] if (x.get("aba") or "concursos") == aba and not x.get("saiu")
             and not x.get("observacao")]
    if not lista:
        return ""
    agora = time.time()
    mexeu = sorted((x for x in lista if _prev_novo(x) or agora - (x.get("mudou") or 0) < DIAS_PREV_NOVO * 86400),
                   key=lambda x: -(x.get("mudou") or 0))
    ver = (f"<a class='radar-ver' href='{rota(aba, 1)}'>ver os {len(lista)} previsto"
           f"{'s' if len(lista) != 1 else ''} →</a>")
    if so_link and mexeu:            # v136: os novos ja estao em destaque no topo do Hoje
        return (f"<div class='radar'><span class='radar-rot'>Radar</span><span>{len(mexeu)} previsto"
                f"{'s' if len(mexeu) != 1 else ''} com novidade, mais abaixo em Concursos previstos</span>{ver}</div>")
    if not mexeu:
        return f"<div class='radar'><span class='radar-rot'>Radar</span><span>nenhum previsto novo nesta semana</span>{ver}</div>"
    itens = "".join(f"<li><a href='{rota(aba, 1)}'>{esc(x['nome'])}</a>"
                    f"<span class='radar-sit'>{'novo · ' if _prev_novo(x) else 'agora '}"
                    f"{esc(_SITUACAO.get(x['situacao'], ('previsto', ''))[0].lower())}</span></li>" for x in mexeu[:5])
    return (f"<div class='radar'><span class='radar-rot'>Radar</span><ul>{itens}</ul>{ver}</div>")


def _observacao_previstos(lista, aba):
    """v136: universidade/IF com noticia de previsao, mas sem confirmacao de vaga na area (fora do funil)."""
    if not lista:
        return ""
    area = {"concursos": "Física", "farmacia": "Farmácia"}.get(aba, "sua área")
    itens = "".join(
        f"<li><b>{esc(x['nome'])}</b> <span class='pts'>{esc(_SITUACAO.get(x['situacao'], ('previsto', ''))[0].lower())}</span><br>"
        + (f"<a href='{esc(url_segura(x['link']))}' target='_blank' rel='noopener'>{esc(x.get('resumo') or 'notícia')}</a>"
           if url_segura(x.get("link") or "") else esc(x.get("resumo") or ""))
        + (f" <span class='legenda'>({esc(x.get('fonte') or '')})</span>" if x.get("fonte") else "") + "</li>"
        for x in sorted(lista, key=lambda x: -(x.get("mudou") or 0)))
    return (f"<details class='prev-saidas prev-obs'><summary>Em observação ({len(lista)})</summary>"
            f"<ul>{itens}</ul><p class='legenda'>Universidades e institutos com concurso previsto, mas nenhuma "
            f"notícia lida até agora cita vaga de {area}. Se uma notícia citar, o cartão entra no funil sozinho; "
            "se uma notícia detalhar as vagas sem a sua área, ele sai.</p></details>")


def _saidas_previstos(saidas):
    """Lista recolhida dos cartoes que sairam nos ultimos 30 dias, com o motivo (para conferir a maquina)."""
    if not saidas:
        return ""
    itens = "".join(
        f"<li><b>{esc(s['nome'])}</b> <span class='pts'>{data_br(s['quando'])}</span><br>"
        f"<span class='legenda'>{esc(s['motivo'])}</span>"
        + (f" · <a href='{esc(s['link'])}' target='_blank' rel='noopener'>fonte</a>" if url_segura(s.get("link") or "") else "")
        + "</li>" for s in saidas)
    return (f"<details class='prev-saidas'><summary>Saíram recentemente ({len(saidas)})</summary>"
            f"<ul>{itens}</ul><p class='legenda'>Cartões que saíram nos últimos 30 dias e o motivo. "
            "Se algum saiu por engano, ele volta sozinho quando aparecer notícia nova.</p></details>")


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


def _painel_feeds(grupos, sufixo):
    """v142: os 3 feeds (Fisica, Farmacia, Artigos com os avisos) numa lista: abrir ou copiar o endereco."""
    def lista(feeds, classe="feeds-lista"):
        if not feeds:
            return "<p class='vazio'>Nenhum feed gerado ainda.</p>"
        return (f"<ul class='{classe}'>" + "".join(
            f"<li><span class='fl-ico' aria-hidden='true'></span><a href='{slug}.xml{sufixo}'>{esc(nome)}</a>"
            f"<button class='acao copiar' data-href='{slug}.xml{sufixo}'>Copiar link</button></li>"
            for nome, slug, _, _ in feeds) + "</ul>")
    return ("<section class='painel' id='p-feeds'>"
            "<div class='pg-topo'><div><h2>Feeds RSS</h2>"
            "<p>Assine estes no seu leitor de RSS. Os de vagas trazem o tipo no começo de cada título: "
            "[EDITAL], [PÓS-DOC], [BOLSA], e os previstos trazem a etapa: [ANUNCIADO], [AUTORIZADO], "
            "[BANCA DEFINIDA]... O de artigos também traz os avisos do sistema, com [AVISO], quando "
            "alguma fonte para ou volta. O arquivo OPML traz os três de uma vez.</p></div>"
            "<a class='botao' href='feeds.opml' download='meus-feeds.opml'>Baixar todos (OPML)</a></div>"
            + lista(grupos["principais"])
            + "<div class='pg-bloco'><h3>Um item só</h3><p>Cada concurso tem um feed próprio, com os documentos "
            "novos da página oficial, os avisos de edital trocado e as próximas etapas. E cada concurso, "
            "oportunidade ou pós-doc tem um calendário próprio, para assinar no Google Agenda. Toque em "
            "<b>☆ Seguir</b> no item: aparecem o link do feed, o do calendário e o botão <b>Google Agenda</b>; "
            "eles também ficam na aba Seguindo. Não precisa de login.</p></div>"
            "<p class='legenda pg-nota'>Atualiza 6 vezes por dia: 0h17, 7h17, 11h17, 14h17, 17h17 e 20h17 "
            "(horário de Brasília). Os artigos do dia saem à 0h17.</p></section>")


# ---------------------------------------------------------------- calendario

def eventos_de(entradas):
    """(data, tipo, classe, entrada) para cada prazo, prova e resultado conhecido."""
    eventos, vistos = [], set()
    for e in entradas:
        reg = e.get("registro") or {}
        if e.get("inicio") and not e.get("fim") and ((e["guid"], "inicio") not in vistos):
            vistos.add((e["guid"], "inicio"))
            eventos.append((dia_de(e["inicio"]), "Início das inscrições", "abre", e))
        for rotulo, (nome, classe) in EVENTOS.items():
            if rotulo == "Inscrições":
                # so o FIM conhecido vira evento; data solta (inicio) entra acima como "inicio"
                d = (e["fim"], True) if e.get("fim") else None
            else:
                d = resumir.data_do_campo(reg, rotulo)
            if not d:
                continue
            chave = (e["guid"], rotulo)
            if chave in vistos:
                continue
            vistos.add(chave)
            eventos.append((dia_de(d[0]), nome, classe, e))
        if e.get("andamento"):       # v138: etapas do concurso em andamento (lidas na pagina oficial)
            for t, n in e.get("etapas") or []:
                nn = resumir.sem_acento(n).lower()
                classe = "prova" if re.search(r"\bprova", nn) else "res"
                if (e["guid"], round(t), classe) not in vistos:
                    vistos.add((e["guid"], round(t), classe))
                    eventos.append((dia_de(t), n, classe, e))
    return sorted(eventos, key=lambda x: (x[0], -x[3]["estrelas"]))




DIAS_NO_CALENDARIO = 60
TIPO_CAL = {"insc": "fim inscrições", "abre": "início inscrições", "isen": "fim isenção", "prova": "prova",
            "res": "resultado", "etapa": "etapa"}


def _classe_etapa(n):
    nn = resumir.sem_acento(n).lower()
    return ("res" if re.search(r"resultado|gabarito|homolog|classifica", nn) else "prova" if re.search(r"\bprova", nn)
            else "isen" if "isen" in nn else "insc" if "inscri" in nn else "etapa")


def eventos_calendario(entradas, fichas):
    """v140: os eventos dos itens mais as etapas lidas na pagina oficial de cada concurso (fichas), para
    que um concurso seguido mostre o cronograma todo; no mesmo dia, o evento do item vale."""
    eventos = eventos_de(entradas)
    vistos = {(id_seguir(e), d) for d, _, _, e in eventos}
    por_ficha = {e.get("ficha"): e for e in entradas if e.get("ficha")}
    for k, f in (fichas or {}).items():
        if not _ID_OK.fullmatch(str(k)):
            continue
        base_e = por_ficha.get(k)
        for t, n in f.get("etapas") or []:
            d = dia_de(t)
            if (k, d) in vistos:
                continue
            vistos.add((k, d))
            pseudo = {"guid": k, "ficha": k, "titulo": f.get("nome") or k, "andamento": True,
                      "estrelas": base_e["estrelas"] if base_e else 3,
                      "etiqueta": base_e["etiqueta"] if base_e else "Concurso",
                      "href": f"e/{base_e['guid']}.html" if base_e else "./#seguindo"}
            eventos.append((d, n, _classe_etapa(n), pseudo))
    return sorted(eventos, key=lambda x: (x[0], -x[3]["estrelas"]))
SEM_CURTO = ("seg", "ter", "qua", "qui", "sex", "sáb", "dom")


def _calendario(eventos):
    """v138: agenda dos proximos DIAS_NO_CALENDARIO dias, so com os dias que tem algo (e o de hoje),
    agrupada por mes; cada evento numa linha, com o tipo, a afinidade e o titulo."""
    h = hoje()
    ate = h + datetime.timedelta(days=DIAS_NO_CALENDARIO)
    por_dia = {}
    for d, nome, classe, e in eventos:
        if h <= d < ate:
            por_dia.setdefault(d, []).append((nome, classe, e))
    # v140: o calendario mostra so o que voce segue (o navegador esconde o resto e conta os eventos)
    topo = ("<div class='pg-topo'><div><h2>Calendário</h2>"
            f"<p class='cal-resumo'>Prazos, provas e resultados dos próximos {DIAS_NO_CALENDARIO} dias, só do que "
            "você segue.</p></div></div>"
            "<div class='cal-vazio' hidden><b>Seu calendário está vazio por enquanto.</b> Toque em <b>☆ Seguir</b> "
            "num <a href='fisica/'>edital</a>, numa <a href='fisica/oportunidades/'>oportunidade</a> ou num "
            "<a href='fisica/posdocs/'>pós-doc</a>: os prazos, provas e resultados dele aparecem aqui. Cada item seguido "
            "também tem um calendário próprio para assinar no Google Agenda.</div>")
    linhas, mes_atual = [], None
    for d in sorted(set(por_dia) | {h}):
        if d.month != mes_atual:
            mes_atual = d.month
            linhas.append(f"<h3 class='ag-mes'>{MESES[d.month - 1].capitalize()} de {d.year}</h3>")
        evs = por_dia.get(d, [])
        dias = (d - h).days
        quando = "hoje" if dias == 0 else "amanhã" if dias == 1 else f"em {dias} dias"
        itens = "".join(
            f"<a class='ag-ev' data-f='{esc(id_seguir(e))}' href='{esc(e.get('href') or 'e/' + e['guid'] + '.html')}'>"
            f"<span class='ag-tipo t-{classe}'>{TIPO_CAL[classe]}</span>"
            + afinidade(e["estrelas"], mini=True) +
            f"<span class='ag-tit'>{esc(e['titulo'])}"
            + (f" <span class='ag-etapa'>· {esc(nome)}</span>" if e.get("andamento") else "") + "</span>"
            "</a>"
            for nome, classe, e in evs if id_seguir(e)) + "<span class='ag-nada'>nada marcado para hoje</span>"
        linhas.append(f"<div class='ag-dia{' hoje' if dias == 0 else ''}{' perto' if 0 < dias < 7 else ''}'>"
                      f"<div class='ag-data'><b>{d.day}</b><span>{SEM_CURTO[d.weekday()]}</span></div>"
                      f"<div class='ag-evs'><div class='ag-quando'>{quando}</div>{itens}</div></div>")
    # v144 (L10): a agenda (todos os eventos, filtrados no navegador) so baixa quando ha algo seguido
    return topo + _adiado("calendario", "<div class='agenda'>" + "".join(linhas) + "</div>")


def _redireciona_calendario():
    """O calendario agora e uma aba da pagina principal (sem troca de pagina); o endereco antigo leva ate ela."""
    return ("<!DOCTYPE html><html lang='pt-BR'><head><meta charset='utf-8'>"
            "<meta name='robots' content='noindex,nofollow'>"
            "<meta http-equiv='refresh' content='0;url=calendario/'>"
            "<script>location.replace('calendario/')</script><title>Calendário</title></head>"
            "<body><a href='calendario/'>Calendário</a></body></html>\n")


def _ics_item(k, nome, eventos, base):
    """v140: calendario de um item so (concurso, oportunidade ou pos-doc), para assinar no Google Agenda.
    Um arquivo por item, mesmo sem eventos ainda: a assinatura recebe as datas quando elas aparecerem."""
    def txt(s):
        return re.sub(r"([,;\\])", r"\\\1", str(s)).replace("\r", " ").replace("\n", " ")
    agora = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    linhas = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//meus-feeds//calendario//PT", "CALSCALE:GREGORIAN",
              "METHOD:PUBLISH", f"X-WR-CALNAME:{txt(nome)[:70]}", "X-WR-TIMEZONE:America/Sao_Paulo",
              "REFRESH-INTERVAL;VALUE=DURATION:PT6H", "X-PUBLISHED-TTL:PT6H"]
    usados = set()
    for d, rotulo, classe, e in eventos:
        if d < hoje() - datetime.timedelta(days=60):
            continue
        uid = f"{k}-{d:%Y%m%d}-{classe}"
        if uid in usados:
            continue
        usados.add(uid)
        ficha_url = base + (e.get("href") or f"e/{e['guid']}.html")
        linhas += ["BEGIN:VEVENT", f"UID:{uid}@meus-feeds", f"DTSTAMP:{agora}",
                   f"DTSTART;VALUE=DATE:{d:%Y%m%d}", f"DTEND;VALUE=DATE:{d + datetime.timedelta(days=1):%Y%m%d}",
                   f"SUMMARY:{txt(rotulo + ' · ' + e['titulo'])[:240]}",
                   f"DESCRIPTION:{txt(e.get('etiqueta') or '')} · {txt(ficha_url)}", f"URL:{ficha_url}", "END:VEVENT"]
    linhas.append("END:VCALENDAR")
    return "\r\n".join(_dobrar(x) for x in linhas) + "\r\n"


def _dobrar(linha):
    """Linhas do .ics com no maximo 75 bytes (RFC 5545): o resto continua na linha seguinte, com um espaco."""
    b = linha.encode("utf-8")
    if len(b) <= 75:
        return linha
    partes, atual = [], b""
    for ch in linha:
        c = ch.encode("utf-8")
        if len(atual) + len(c) > (75 if not partes else 74):
            partes.append(atual.decode("utf-8"))
            atual = b""
        atual += c
    partes.append(atual.decode("utf-8"))
    return "\r\n ".join(partes)


def escrever_calendarios(saida, entradas, fichas, eventos, base):
    """v140: docs/cal/<id>.ics para cada concurso com ficha e cada oportunidade ou pos-doc listado. O
    calendario geral (calendario.ics) saiu. Arquivo de item que saiu da lista fica enquanto tiver evento
    dos ultimos 30 dias (quem assinou ainda ve o resultado) e depois e apagado."""
    pasta = saida / "cal"
    pasta.mkdir(exist_ok=True)
    nomes = {k: f.get("nome") or k for k, f in (fichas or {}).items() if _ID_OK.fullmatch(str(k))}
    for e in entradas:
        k = id_seguir(e)
        if k and k not in nomes:
            nomes[k] = e["titulo"]
    por_id = {}
    for ev in eventos:
        por_id.setdefault(id_seguir(ev[3]), []).append(ev)
    for k, nome in nomes.items():
        novo = _ics_item(k, nome, por_id.get(k, []), base)
        arq = pasta / f"{k}.ics"
        velho = arq.read_text(encoding="utf-8") if arq.exists() else ""
        if re.sub(r"DTSTAMP:\S+", "", velho) != re.sub(r"DTSTAMP:\S+", "", novo):   # sem commit a toa
            arq.write_text(novo, encoding="utf-8")
    limite = (hoje() - datetime.timedelta(days=30)).strftime("%Y%m%d")
    for arq in pasta.glob("*.ics"):
        if arq.stem in nomes:
            continue
        datas = re.findall(r"DTSTART;VALUE=DATE:(\d{8})", arq.read_text(encoding="utf-8", errors="replace"))
        if not datas or max(datas) < limite:
            arq.unlink()
    velho = saida / "calendario.ics"
    if velho.exists():
        velho.unlink()


# ---------------------------------------------------------------- tudo

def _pagina_saude(det, contagem, atualizado, oficiais=None, rodada=None):
    """saude.html: cada fonte, a ultima leitura boa, quantos itens trouxe e o ultimo erro.
    v137: tambem as paginas oficiais dos concursos (fichas) que falham revisao apos revisao, e uma
    linha sobre a rodada (paginas que responderam 304, PDFs lidos por OCR)."""
    agora = time.time()

    def quando(ts):
        if not ts:
            return "nunca"
        h = (agora - ts) / 3600
        return "agora há pouco" if h < 1 else (f"há {h:.0f} h" if h < 48 else f"há {h / 24:.0f} dias")

    linhas = []
    for slug, d in sorted(det.items(), key=lambda kv: (not (kv[1].get("erro_q", 0) > kv[1].get("ok", 0)),
                                                       kv[1].get("grupo", ""), kv[1].get("nome", ""))):
        com_erro = d.get("erro_q", 0) > d.get("ok", 0)
        parciais = d.get("parciais") or []
        estado_ = ("erro" if com_erro else "aviso" if parciais or d.get("n") == 0 else "ok")
        rotulo = {"erro": "com problema", "aviso": "atenção", "ok": "funcionando"}[estado_]
        detalhe = ""
        if com_erro:
            detalhe = f"<div class='erro'>{esc(d.get('erro', ''))}</div>"
        elif parciais:
            detalhe = ("<div class='erro'>" + "<br>".join(esc(x) for x in parciais) + "</div>")
        elif d.get("n") == 0:
            detalhe = "<div class='erro'>A página abriu, mas não trouxe nenhum item.</div>"
        nome = (f"<a href='{esc(d['url'])}'>{esc(d.get('nome', slug))}</a>" if url_segura(d.get("url"))
                else esc(d.get("nome", slug)))
        linhas.append(f"<tr class='{estado_}'><td><span class='bola'></span>{rotulo}</td><td>{nome}"
                      f"<div class='pts'>{esc(d.get('grupo', ''))}</div>{detalhe}</td>"
                      f"<td>{quando(d.get('ok'))}</td><td class='n'>{d.get('n', '–')}</td></tr>")
    problemas = sum(1 for d in det.values() if d.get("erro_q", 0) > d.get("ok", 0))
    resumo = (f"<p class='intro'><b>{len(det)}</b> fontes · <b>{problemas}</b> com problema agora. "
              "Uma fonte com problema costuma ser um site que mudou de layout ou ficou fora do ar; "
              "o resto do site continua funcionando. Itens = elementos que a página trouxe antes dos filtros.</p>")
    corpo = (cabecalho("", "", contagem, atualizado) + "<main id='conteudo'><div class='ficha-topo'>"
             "<a class='voltar' href='./'>← Início</a><h1 class='serif'>Saúde das fontes</h1>"
             f"{resumo}</div><div class='tabela-saude'><table><thead><tr><th>Situação</th><th>Fonte</th>"
             "<th>Última leitura boa</th><th>Itens</th></tr></thead><tbody>" + "".join(linhas)
             + "</tbody></table></div>" + _saude_oficiais(oficiais or [], quando)
             + "".join(f"<p class='legenda'>{esc(x)}</p>" for x in (rodada or []) if x) + "</main>")
    return pagina("Saúde das fontes · Meus feeds", corpo)


def _saude_oficiais(oficiais, quando):
    """Tabela das paginas oficiais de concursos (as das fichas) que falharam varias revisoes seguidas."""
    if not oficiais:
        return ("<h2 class='busca-aba'>Páginas oficiais dos concursos</h2><p class='legenda'>"
                "Nenhuma página oficial de concurso falhando seguidamente.</p>")
    linhas = []
    for o in oficiais[:60]:
        nome = (f"<a href='{esc(o['url'])}'>{esc(o['nome'][:110])}</a>" if url_segura(o.get("url"))
                else esc(o["nome"][:110]))
        linhas.append(f"<tr class='erro'><td><span class='bola'></span>{o['falhas']} falhas seguidas</td><td>{nome}"
                      f"<div class='erro'>{esc(o.get('erro', ''))}</div></td><td>{quando(o.get('ok'))}</td></tr>")
    return ("<h2 class='busca-aba'>Páginas oficiais dos concursos <span class='qtd'>" + str(len(oficiais))
            + " com problema</span></h2><p class='legenda'>Páginas dos editais que o sistema abre para montar as "
            "fichas da aba Seguindo. Uma página que falha várias vezes seguidas deixa a ficha sem documentos novos; "
            "vale abrir o link e ver se o concurso mudou de endereço.</p><div class='tabela-saude'><table><thead><tr>"
            "<th>Situação</th><th>Concurso</th><th>Última conferência boa</th></tr></thead><tbody>"
            + "".join(linhas) + "</tbody></table></div>")


NOMES_ABA = {"concursos": "Física", "farmacia": "Farmácia", "oportunidades": "Oportunidades"}


def _pagina_arquivo(lista, contagem, atualizado):
    """arquivo.html: itens de 4 e 5 estrelas que sairam do site, por mes."""
    abas = [a for a in ("concursos", "farmacia", "oportunidades") if any(v.get("a") == a for v in lista)]
    chips = ("<button class='chip ativo' data-a=''>Todos <span class='qtd'>" + str(len(lista)) + "</span></button>"
             + "".join(f"<button class='chip' data-a='{a}'>{NOMES_ABA.get(a, a)} <span class='qtd'>"
                       f"{sum(1 for v in lista if v.get('a') == a)}</span></button>" for a in abas))
    por_mes, grafico = {}, {}
    for v in lista:
        mes = datetime.datetime.fromtimestamp(v.get("saiu") or time.time(), FUSO).strftime("%Y-%m")
        por_mes.setdefault(mes, []).append(v)
        grafico[mes] = grafico.get(mes, 0) + 1
    meses_pt = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]
    maior = max(grafico.values(), default=1)
    barras = "".join(f"<div class='mes-barra' title='{n} itens'><span style='height:{100 * n / maior:.0f}%'></span>"
                     f"<small>{meses_pt[int(m[5:]) - 1]}/{m[2:4]}</small></div>"
                     for m, n in sorted(grafico.items())[-24:])
    blocos = []
    for mes in sorted(por_mes, reverse=True):
        nome_mes = f"{meses_pt[int(mes[5:]) - 1]}/{mes[:4]}"
        itens_ = []
        for v in por_mes[mes]:
            datas = []
            if v.get("f"):
                datas.append(f"prazo {data_br(v['f'])}")
            if v.get("p"):
                datas.append(f"apareceu {data_br(v['p'])}")
            extra = " · ".join(x for x in (v.get("i"), v.get("loc")) if x)
            itens_.append(f"<li data-a='{esc(v.get('a') or '')}'"
                          + attrs_busca(v.get("t") or "", v.get("i") or "", v.get("loc") or "", v.get("et") or "") + f">{afinidade(v.get('s') or 0, mini=True)} "
                          + (f"<a href='{esc(v['l'])}'>{esc(v.get('t'))}</a>" if url_segura(v.get("l")) else esc(v.get("t")))
                          + f"<div class='pts'>{esc(NOMES_ABA.get(v.get('a'), v.get('a') or ''))} · "
                          f"{esc(v.get('et') or '')}" + (f" · {esc(extra)}" if extra else "")
                          + (f" · {' · '.join(datas)}" if datas else "") + "</div></li>")
        blocos.append(f"<div class='secao arq-mes'><h2>{nome_mes} <span class='qtd'>{len(por_mes[mes])}</span></h2>"
                      f"<ul class='arq'>{''.join(itens_)}</ul></div>")
    vazio = ("<p class='vazio'>Ainda vazio: os itens de 4 e 5 estrelas entram aqui quando saem do site "
             "(prazo vencido, encerrado ou uma semana sem prazo).</p>") if not lista else ""
    corpo = (cabecalho("", "", contagem, atualizado) + "<main id='conteudo'><div class='ficha-topo'>"
             "<a class='voltar' href='./'>← Início</a><h1 class='serif'>Arquivo</h1>"
             "<p class='intro'>Concursos, pós-docs e oportunidades de 4 e 5 estrelas que já saíram do site, "
             "guardados por 2 anos. Mostra com que frequência e em que época a sua área abre vagas.</p></div>"
             + (f"<div class='secao'><h2>Itens arquivados por mês</h2><div class='grafico-meses'>{barras}</div></div>"
                if barras else "")
             + f"<div class='ferramentas'>{chips}</div><div class='ferramentas fixa'><input type='search' class='busca-arq' "
               "placeholder='Buscar no arquivo…' aria-label='Buscar no arquivo' autocomplete='off'></div>"
               "<p class='conta-itens' aria-live='polite'></p>" + vazio + "".join(blocos) + "</main>")
    return pagina("Arquivo · Meus feeds", corpo, ["arquivo.js"])




def escrever_site(saida, entradas, artigos, grupos, sufixo, atualizado, base="", recorrentes=None, preparo=None,
                  saude=None, arquivo=None, previstos=None, fichas=None, saude_oficiais=None, rodada=None):
    """Grava index.html, calendario.html/.ics e as fichas; apaga fichas de itens que sairam."""
    por_aba = {aba: [e for e in entradas if e["aba"] == aba] for aba, _ in ABAS}
    contagem = {aba: len(v) for aba, v in por_aba.items() if v}
    # v139: pos-docs (que chegam na aba oportunidades) ganham a secao propria de novo
    por_aba["posdocs"] = [e for e in por_aba["oportunidades"] if rec_mod.e_posdoc(e)]
    por_aba["oportunidades"] = [e for e in por_aba["oportunidades"] if not rec_mod.e_posdoc(e)]
    contagem.update({aba + "_novos": sum(1 for e in v if e.get("novo")) for aba, v in por_aba.items()})
    # Acompanhando: quantos concursos (nao documentos); Artigos: os do dia mais recente (5 por dia)
    contagem["acompanhando"] = len({e["etiqueta"] for e in por_aba["acompanhando"]} | set(preparo or {})) or None
    contagem["artigos"] = None        # a aba Artigos fica sem numero

    PARTES.clear()
    escrever_icones(saida)
    escrever_arquivos_site(saida)
    (saida / "robots.txt").write_text("User-agent: *\nDisallow: /\n", encoding="utf-8")
    pasta = saida / "e"
    pasta.mkdir(exist_ok=True)
    feitas = set()
    for e in entradas:
        if e["guid"] not in feitas:
            feitas.add(e["guid"])
            (pasta / f"{e['guid']}.html").write_text(ficha(e, contagem, atualizado), encoding="utf-8")
    for velho in pasta.glob("*.html"):
        if velho.stem not in feitas:
            velho.unlink()

    if (saida / "temas.html").exists():   # pagina "Temas que mais caem" foi removida
        (saida / "temas.html").unlink()
    eventos = eventos_calendario(entradas, fichas)
    (saida / "calendario.html").write_text(_redireciona_calendario(), encoding="utf-8")
    (saida / "saude.html").write_text(_pagina_saude(saude or {}, contagem, atualizado,
                                                         saude_oficiais, rodada), encoding="utf-8")
    (saida / "arquivo.html").write_text(_pagina_arquivo(arquivo or [], contagem, atualizado), encoding="utf-8")
    escrever_calendarios(saida, entradas, fichas, eventos, base)

    unicos = {e["guid"]: e for e in entradas}.values()
    novos = sum(1 for e in unicos if e.get("novo"))
    fortes = sum(1 for e in unicos if e["estrelas"] >= 4)
    # v143 (L8): tres numeros que levam ao bloco certo; o terceiro e contado no navegador (o que voce segue)
    stats = (f"<nav class='stats stats3' aria-label='Resumo do dia'>"
             f"<a class='stat novo' href='#hoje-novidades'><b>{novos}</b><span>novos</span></a>"
             f"<a class='stat urg' href='#hoje-semana'><b class='n-semana'>0</b><span>seguidos fecham em 7 dias</span></a>"
             f"<a class='stat seg' href='calendario/'><b class='n-seg'>0</b><span>datas do que você segue</span></a></nav>")
    rec = recorrentes or {}
    # v139: Pos-docs e Oportunidades voltam a ser secoes proprias, cada uma com a sua subpagina de Temas
    def temas(chave, titulo, legenda):
        n = len({x[0] for x in (rec.get(chave) or [[]])[0]})
        return (f"Temas <span class='n'>{n}</span>", "<div class='temas-duas'>"
                + _bloco_temas(titulo, rec.get(chave), legenda) + "</div>")

    def painel(aba):
        """HTML de um painel, para a subpagina em _GER (todas, quando _GER['pag'] e None)."""
        if aba == "hoje":
            return _painel_hoje(por_aba, artigos, eventos, contagem, previstos).replace("</div>", "</div>" + stats, 1)
        if aba == "acompanhando":
            return _painel_acompanhando(por_aba[aba], preparo, fichas)
        if aba == "posdocs":
            return _painel_itens("posdocs", por_aba["posdocs"], temas(
                "posdoc", "Temas dos pós-docs", "Assuntos das vagas de pós-doutorado (Brasil e exterior) que passaram "
                "pela seção."))
        if aba == "oportunidades":
            return _painel_itens(aba, por_aba[aba], temas(
                "oportunidades", "Temas das oportunidades", "Assuntos das bolsas, editais, chamadas, FADE/ICTi e "
                "trabalhos extras (pós-docs e concursos não entram)."))
        if aba in ("concursos", "farmacia"):
            return _painel_itens(aba, por_aba[aba], _previstos_adiados(previstos, aba))
        if aba == "artigos":
            return _painel_artigos(artigos, recorrentes)
        if aba == "calendario":
            return "<section class='painel' id='p-calendario'>" + _calendario(eventos) + "</section>"
        if aba == "feeds":
            return _painel_feeds(grupos, sufixo)
        return ""

    legenda = ("<p class='legenda'>Afinidade em barras: " + afinidade(5, mini=True) + " alta (destaque) · "
               + afinidade(4, mini=True) + " boa · " + afinidade(3, mini=True) + " média · "
               + afinidade(2, mini=True) + " baixa · " + afinidade(1, mini=True) + " muito baixa. "
               "O ponto verde marca o que é novo. "
               "Itens de afinidade baixa não saem; saem só os de inscrição encerrada. </p>")
    fixos = [k for k, f in (fichas or {}).items() if f.get("fixo")]
    # v146: o que o navegador precisa para montar Seguindo, Esta semana e a contagem de datas em qualquer pagina
    # (oportunidades e pos-docs seguidos e as datas dos proximos dias), sem baixar as outras paginas
    h0 = hoje()
    t_itens = "".join(f"<i data-f='{esc(id_seguir(e))}' data-nome='{esc(e['titulo'])}' data-tipo='{aba}' "
                      f"data-fim='{int(e.get('fim') or 0)}'></i>"
                      for aba in ("posdocs", "oportunidades") for e in por_aba[aba] if id_seguir(e) and not e.get("ficha"))
    t_ev = "".join(f"<i data-f='{esc(id_seguir(e))}' data-d='{(d - h0).days}'></i>"
                   for d, _, _, e in eventos if id_seguir(e) and 0 <= (d - h0).days < DIAS_NO_CALENDARIO)
    dados = (f"<template id='t-itens'>{t_itens}</template><template id='t-ev'>{t_ev}</template>")
    t_fichas = f"<template id='t-fichas' data-src='fichas.html' data-fixos='{esc(','.join(fixos))}'></template>"
    titulos = {"hoje": "Meus feeds", "acompanhando": "Seguindo", "concursos": "Física", "posdocs": "Pós-docs · Física",
               "oportunidades": "Oportunidades · Física", "artigos": "Artigos · Física", "farmacia": "Farmácia",
               "calendario": "Calendário", "feeds": "Feeds RSS"}
    sub = {("concursos", 1): "Previstos", ("farmacia", 1): "Previstos", ("posdocs", 1): "Temas",
           ("oportunidades", 1): "Temas", ("artigos", 1): "Temas"}
    gravadas = set()
    for (aba, pag), caminho in ROTAS.items():
        if aba == "busca":
            continue
        _GER.update(aba=aba, pag=pag)
        corpo = painel(aba).replace("<section class='painel", "<section class='painel ativo", 1)
        extra = dados + (t_fichas if aba == "hoje" else "")
        if aba == "acompanhando":
            corpo = corpo.replace("<p class='vazio seguidos-vazio'>", "<noscript><p class='vazio'>Seguir guarda a sua lista neste "
                                  "navegador e precisa de JavaScript ligado. Sem ele, as seções Física e Farmácia e o Calendário "
                                  "funcionam normalmente.</p></noscript><p class='vazio seguidos-vazio so-js'>", 1)
        html_ = (cabecalho("", _GRUPO_ABA.get(aba, aba), contagem, atualizado) + "<main id='conteudo'>" + corpo
                 + (legenda if aba not in ("calendario", "feeds") else "") + extra + "</main>")
        titulo = " · ".join(x for x in (sub.get((aba, pag)), titulos.get(aba)) if x)
        titulo = titulo if aba == "hoje" else titulo + " · Meus feeds"
        destino = saida / caminho if caminho else saida
        destino.mkdir(parents=True, exist_ok=True)
        (destino / "index.html").write_text(pagina(titulo, html_, ["index.js", "busca.js"], aqui=caminho), encoding="utf-8")
        gravadas.add(caminho)
    # pagina de busca: os resultados e, escondido, todo o conteudo do site (que a busca procura)
    _GER.update(aba=None, pag=None)
    todos = ""
    for a in ("acompanhando", "concursos", "posdocs", "oportunidades", "farmacia", "artigos"):
        _GER.update(aba=a, pag=None)
        todos += painel(a)
    _GER.update(aba=None, pag=None)
    busca_html = (cabecalho("", "", contagem, atualizado) + "<main id='conteudo'>"
                  "<section class='painel ativo' id='p-busca'><div class='busca-topo'><h2>Resultados</h2>"
                  "<span class='qtd'></span><button class='acao salvar-busca' hidden>Salvar esta busca</button>"
                  "<button class='acao limpar-busca'>Limpar busca ✕</button></div>"
                  "<p class='legenda busca-dica'>Dica: \"frase exata\", -palavra para excluir, uf:pe, prazo:15 "
                  "(fecha em até 15 dias), af:4 (afinidade 4 ou 5). Enter abre o primeiro resultado.</p>"
                  "<noscript><p class='vazio'>A busca precisa de JavaScript. Sem ele, use as seções do menu.</p></noscript>"
                  "<div class='busca-info' aria-live='polite'></div><div class='busca-res'></div></section>"
                  + todos + "</main>")
    (saida / "busca").mkdir(exist_ok=True)
    (saida / "busca" / "index.html").write_text(pagina("Busca · Meus feeds", busca_html, ["index.js", "busca.js"],
                                                      aqui="busca/"), encoding="utf-8")
    _GER.update(aba=None, pag=None)
    # v146: as partes adiadas acabaram (cada secao e uma pagina); a pasta antiga sai
    pasta_p = saida / "partes"
    if pasta_p.exists():
        for velho in pasta_p.glob("*.html"):
            velho.unlink()
        try:
            pasta_p.rmdir()
        except OSError:
            pass
    # v136: fichas dos concursos (Acompanhando), num arquivo a parte
    (saida / "fichas.html").write_text("".join(_ficha(k, f) for k, f in (fichas or {}).items()), encoding="utf-8")
