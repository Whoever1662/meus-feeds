"""Base do gerador: constantes, datas, selos, rotas (enderecos das paginas), cabecalho, rodape,
esqueleto de pagina (pagina()), copia de site/ para docs/ e icones.

Os nomes de uma parte ficam visiveis nas outras: o paginas.py os compartilha ao importar."""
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
                    "aqui e na Agenda. Os concursos vêm com o calendário lido do edital, os documentos da página "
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
PASTA_SITE = Path(__file__).resolve().parent.parent / "site"
ARQ_CSS = "estilo.css"


def _bytes_site(nome):
    """v148: o estilo.css e montado juntando site/css/*.css em ordem (00-, 10-, 20-...).
    Cada parte e pequena: para mudar o visual, edite so a parte do assunto (veja ESTRUTURA.md)."""
    pasta_css = PASTA_SITE / "css"
    if nome == ARQ_CSS and pasta_css.is_dir():
        return "".join(f"/* ---- css/{f.name} ---- */\n" + f.read_text(encoding="utf-8")
                       for f in sorted(pasta_css.glob("*.css"))).encode("utf-8")
    return (PASTA_SITE / nome).read_bytes()


def _ler_site(nome):
    return _bytes_site(nome).decode("utf-8")


def esc(texto):
    # v157: "ơ"/"Ɵ" sao a ligadura "ti" mal lida de PDF (Cienơfico)
    return html.escape(str(texto or "").replace("ơ", "ti").replace("Ɵ", "ti"), quote=True)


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
                f'prazo não identificado · sai {"hoje" if dias == 0 else "amanhã" if dias == 1 else f"em {dias} dias"}</span>')
    return ""


def estrelas(n):
    return "★" * n + "☆" * (5 - n)


def afinidade(n, pts=None, dica="", mini=False):
    """v136: afinidade em 5 barrinhas (o mesmo desenho dos passos do funil dos previstos).
    As estrelas continuam no texto (leitores de tela, busca e copiar/colar)."""
    n = max(0, min(5, int(n or 0)))
    barras = "".join(f"<i class='{'ok' if i < n else ''}'></i>" for i in range(5))
    rot = "" if mini else (f"<span>afinidade {n}/5" + (f" · {pts} pt{'' if abs(int(pts)) == 1 else 's'}" if pts is not None else "") + "</span>")
    return (f"<span class='afin a{n}{' mini' if mini else ''}' title='{esc(dica or f'afinidade {n} de 5')}'>"
            f"<span class='estrelas' aria-label='{n} de 5 estrelas'>{estrelas(n)}</span>{barras}{rot}</span>")


HORAS_ATUALIZA = (0, 7, 11, 14, 17, 20)   # horarios da atualizacao automatica (Brasilia), aos 17 min


def proxima_atualizacao():
    agora = datetime.datetime.now(FUSO)
    hora = next((h for h in HORAS_ATUALIZA if h > agora.hour), None)
    return f"{hora}h17" if hora is not None else "0h17"


def _novos_menu(contagem, aba):
    if aba in (contagem.get("_ids") or {}):      # v154: conta pelos mesmos itens do numero da aba
        return len(contagem["_ids"][aba][1])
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
         ("acompanhando", 1): "seguindo/agenda/", ("feeds", 0): "feeds/", ("busca", 0): "busca/"}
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
        if aba in ("oportunidades", "artigos", "feeds"):   # v136: secoes da aba Fisica; v151: Feeds vira o botao Feed RSS do topo
            continue
        n = contagem.get(aba)
        if aba == "concursos":
            n = (n or 0) + (contagem.get("oportunidades") or 0) or None
        # v154: ids dos itens contados (e dos novos), para o cedo.js descontar os ja lidos
        ids, novos = (contagem.get("_ids") or {}).get(aba, (None, None))
        if ids is not None:
            n = len(ids) or None
        dados = (f" data-ids='{' '.join(ids)}' data-novos='{' '.join(novos)}'" if ids is not None else "")
        if aba == "acompanhando" and contagem.get("_seg") is not None:
            # v156: novidades de cada concurso (id:ids), para o cedo.js acender o +N com o que voce segue
            seg = ";".join(f"{k}:{','.join(v)}" for k, v in contagem["_seg"].items() if v)
            dados += f" data-seg='{esc(seg)}' data-segfixos='{esc(','.join(contagem.get('_segfixos') or []))}'"
        links.append(f"<a href='{raiz}{rota_area(aba)}' data-aba='{aba}'{dados}"
                     f"{' class=ativa aria-current=page' if aba == ativa else ''}>{_icone(aba)}<span class='rot'>{nome}</span>"
                     f"<span class='n'>{n or ''}</span>"
                     + (f"<span class='n nv'>+{_novos_menu(contagem, aba)}</span>" if _novos_menu(contagem, aba) else "")
                     + "</a>")
    return (f"<a class='pular' href='#conteudo'>Pular para o conteúdo</a><header class='topo'><div class='topo-in'>"
            f"<a class='marca' href='{inicio}'><img class='logo' src='{raiz}favicon.svg' alt='' width='34' height='34'>"
            "<span><b class='serif'>Meus feeds</b><small>Concursos, editais, pós-docs e artigos, "
            "em ordem de afinidade</small>"
            f"<small class='q-cel'><span class='pulso'></span>atualizado {esc(_hora_atualizado(atualizado))}</small></span></a>"
            "<button type='button' class='abrir-busca' aria-label='Abrir a busca' aria-expanded='false'>"
            "<svg class='ic-lupa' viewBox='0 0 24 24' aria-hidden='true' fill='none' stroke='currentColor' stroke-width='2' stroke-linecap='round'><circle cx='11' cy='11' r='6.5'/><path d='M16 16l4.5 4.5'/></svg>"
            "<svg class='ic-fechar' viewBox='0 0 24 24' aria-hidden='true' fill='none' stroke='currentColor' stroke-width='2' stroke-linecap='round'><path d='M6 6l12 12M18 6L6 18'/></svg></button>"
            f"<form class='busca' action='{raiz}busca/' role='search'>"
            "<input type='search' name='q' id='busca' placeholder='Buscar em tudo' "
            "autocomplete='off' enterkeyhint='search' aria-label='Buscar em todas as abas'></form>"
            f"<div class='quando' title='Atualizado em {esc(atualizado)}'><span class='pulso'></span>"
            f"<b><span class='q-pal'>atualizado </span>{esc(_hora_atualizado(atualizado))}</b></div>"
            # v151: os feeds saem das abas e viram um botao em destaque no topo (computador e celular)
            f"<a class='bt-rss{' ativa' if ativa == 'feeds' else ''}' href='{raiz}feeds/'"
            f"{' aria-current=page' if ativa == 'feeds' else ''} title='Assinar os feeds RSS do site'>"
            f"{_icone('feeds')}<span>Feed RSS</span></a></div></header>"
            f"<nav class='abas-faixa' aria-label='Abas do site'><div class='abas'>{''.join(links)}</div></nav>")


def redireciona(destino, titulo="Meus feeds"):
    """v157: endereco antigo terminado em .html leva ao novo (pasta), mantendo ?busca e #ancora."""
    return ("<!DOCTYPE html><html lang='pt-BR'><head><meta charset='utf-8'>"
            "<meta name='robots' content='noindex,nofollow'>"
            f"<meta http-equiv='refresh' content='0;url={destino}'><link rel='canonical' href='{destino}'>"
            f"<script>location.replace('{destino}'+location.search+location.hash)</script><title>{titulo}</title></head>"
            f"<body><a href='{destino}'>{titulo}</a></body></html>\n")


RODAPE = ("<footer class='rodape-site'><div class='rs-marca'><img src='{raiz}favicon.svg' alt='' width='28' height='28'>"
          "<div><b>Meus feeds</b><small>Gerado automaticamente a partir de páginas públicas. "
          "Confira sempre o edital oficial.</small></div></div>"
          "<nav class='rs-links' aria-label='Rodapé'><a href='{inicio}'>Hoje</a>"
          "<a href='{raiz}arquivo/'>Arquivo</a><a href='{raiz}saude/'>Saúde das fontes</a>"
          "<a href='{raiz}feeds/'>Feed RSS</a><a href='#' class='ao-topo'>Voltar ao topo ↑</a></nav></footer>")


# arquivos de site/ copiados para docs/ (o ?v= muda quando o conteudo muda)
ARQUIVOS_SITE = ("estilo.css", "cedo.js", "comum.js", "index.js", "busca.js", "arquivo.js", "limpar.js", "sw.js", "icone-512.png")


def _versao(nome):
    return hashlib.sha1(_bytes_site(nome)).hexdigest()[:8]


def escrever_arquivos_site(saida):
    """v142: copia o CSS e os scripts de site/ para docs/ (so regrava o que mudou)."""
    for nome in ARQUIVOS_SITE:
        dados = _bytes_site(nome)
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
    # v154: cedo.js logo depois da barra de abas: conta so o que nao foi lido e acerta lista/ocultos antes de pintar
    cedo = (f"<script src='{raiz}cedo.js?v={_versao('cedo.js')}" + ("&amp;o=1" if "index.js" in scripts else "") + "'></script>")
    if "</nav>" in corpo:
        corpo = corpo.replace("</nav>", "</nav>" + cedo, 1)
    html_ = ("<!DOCTYPE html><html lang='pt-BR'><head><meta charset='utf-8'>" + base +
            # pintado antes de tudo: no Firefox o instante entre uma pagina e outra fica com as cores do site
            "<style>html{background:#f7f2ea}@media (prefers-color-scheme:dark){html{background:#17130f}}</style>"
            # v146: sem JavaScript, some o que depende dele (Seguir, Ocultar, filtros, busca, copiar), em vez de botao morto
            "<noscript><style>.seguir,.ocultar,.ferramentas,form.busca,.abrir-busca,button.copiar,button.levar,.area-seguindo,"
            ".area-buscas,.stats .urg,.stats .seg,.seguidos-barra,.salvar-busca,.limpar-busca,.mostrar-ocultos,.so-js,.chips-rapidos,.filtros,.limpar-filtros"
            "{display:none}</style></noscript>"
            "<meta name='viewport' content='width=device-width,initial-scale=1,viewport-fit=cover,interactive-widget=resizes-content'>"
            "<meta name='color-scheme' content='light dark'><meta name='robots' content='noindex,nofollow,noarchive'><meta name='theme-color' content='#efe3d3' media='(prefers-color-scheme: light)'><meta name='theme-color' content='#241c15' media='(prefers-color-scheme: dark)'>"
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
# v153: marcador (o que voce segue) com estrela (afinidade), no lugar do icone generico de RSS
FAVICON_SVG = """<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'><defs><linearGradient id='g' x1='0' y1='0'
x2='1' y2='1'><stop offset='0' stop-color='#d4561c'/><stop offset='1' stop-color='#8a2f0b'/></linearGradient></defs>
<rect width='64' height='64' rx='15' fill='url(#g)'/><path d='M19 11h26a3 3 0 0 1 3 3v40l-16-10-16 10V14a3 3 0 0 1 3-3z' fill='#fff'/>
<path d='M32.00 18.50L34.70 25.28L41.99 25.76L36.37 30.42L38.17 37.49L32.00 33.60L25.83 37.49L27.63 30.42L22.01 25.76L29.30 25.28Z' fill='#f2b84b'/></svg>"""
ICONES_PNG = {
    32: "iVBORw0KGgoAAAANSUhEUgAAACAAAAAgCAYAAABzenr0AAADv0lEQVR42r2XS2yUVRTHf9+daZkWCkgKpKVWQ8NCSkygBIkLtWokNnEDMSllYaKJD+ymxpiwMZUdJLpUcUFM1JhQXNbGtgRU0pDQB7YJajpqk0JrodVWWqbTme/+XcyDGeZ7JDT0JJO5OXe++zvnu+c1DgWiTsy10bpW69ijEk0S2wQRKyGBIPMt5deW7F5+P7Nn8zqlJWdK2J+sdc680n/7ciHTyS1Gj9TvTOGeR9qbBwGrhBc9ayWBvqxKVx1vvjSxnDdg9Ej9zjTuFUlbHyK84Fkuxso3v9zSE08adWJSuOfXCi4AqTmx/O8nAM7I4bo2i/1mreC6d7a1cpuiFtsWBI/taGDLgUPIcRCZDSkbtLngzXmWhZMFTQ/0cGcy7gXHSkYyx53Bw7VTEjV+nu8/O8S66loeRO7OTNJ3bJ8XPLeeMNlU833tDwoHqNz+aBAciToTluerlQA4QlETFnCBhy/PouXZEAN84UhgwqI9SFZu9JK62RtsQADcCkxYqgW5lp7qZ+VGL8j6/iwILiAaludFh92dQiv/ofQSdmEcm7iVeRN/nsNs2oUTXY9TvhFTWVtyBV5wSUTDikyxAdMs/3IapZeK9Mn415nGEokRe/L9YgMC4KLgCvwqXKFEq5uofOo0pmJ7yat2YtVUHDhFdNtBjyD0hueDMKi83i9mw2Ose+KdEn1sdzuRjQ0eQegPl8CE1XYvcRd+y1pTnvkU6jzS0A8ulAtC/8biacDcKJFH9hBrbAcnQvL6p7j/jPpkgT/cKpcFAV2t1CVLWX0LZTXP5ueZiv0nSU3/mElHx5TUAT94Jg1DWmpptBnKap67X+mhKyjFPnBJmLB+vupeEABXrhIGDROrb0b+cAEmbJLxk8Ts3wx0vs7PJ46xNDMZ0oy84boXhP5jVGkMWv7q/oqRzz4ktbSIENNDl2h87QN2H23HMZGSOuAHtxImM7cHDJAFMh8f48K7h7j68Xt5uAQriQTDn39E9xvNzF4f8k/DUo5rZHUzaIAEcJMJxr44Sd+bLzD367BveZ0bH6P7rZcYONVBaulOcRp6OzkTadu1vlFin9/0uqlhD5dPtDJ1pa/goIDyasXs7yOM/3COqtrH+aPvu6DrveB8/+LWvWk0WDycKHSSCatwIZ7n9ltNS//tEcGZtYczOD+82GUAyso2d1i4uIae35KNvNoJ1gC09MSTC+6GFsTZzDU+XM8j6cjBjmvzE0X/jnPS9fyWp11Xb4PzjMQOoegq4a7EjOCqpG/nhxe7OiE/RP4PJcqtHBJ5WF8AAAAASUVORK5CYII=",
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
        '"id":"./","scope":"./","lang":"pt-BR","background_color":"#f7f2ea","theme_color":"#efe3d3",'
        '"description":"Concursos, editais, pós-docs e artigos em ordem de afinidade",'
        '"icons":[{"src":"icone-192.png","sizes":"192x192","type":"image/png","purpose":"any"},'
        '{"src":"icone-512.png","sizes":"512x512","type":"image/png","purpose":"any"},'
        '{"src":"icone-180.png","sizes":"180x180","type":"image/png"}]}', encoding="utf-8")


# ---------------------------------------------------------------- ficha
