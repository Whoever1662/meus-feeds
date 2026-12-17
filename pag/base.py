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
        links.append(f"<a href='{raiz}{rota_area(aba)}' data-aba='{aba}'"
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


RODAPE = ("<footer class='rodape-site'><div><img src='{raiz}favicon.svg' alt='' width='22' height='22'>"
          "<b>Meus feeds</b> · gerado automaticamente a partir de páginas públicas · "
          "confira sempre o edital oficial</div><div>"
          "<a href='{inicio}'>Hoje</a> · <a href='{raiz}seguindo/agenda/'>Agenda</a> · "
          "<a href='{raiz}arquivo.html'>Arquivo</a> · <a href='{raiz}saude.html'>Saúde das fontes</a> · "
          "<a href='{raiz}feeds/'>Feed RSS</a> · <a href='#' class='ao-topo'>topo ↑</a></div></footer>")


# arquivos de site/ copiados para docs/ (o ?v= muda quando o conteudo muda)
ARQUIVOS_SITE = ("estilo.css", "comum.js", "index.js", "busca.js", "arquivo.js", "limpar.js", "sw.js", "icone-512.png")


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
    180: "iVBORw0KGgoAAAANSUhEUgAAALQAAAC0CAYAAAA9zQYyAAAjsklEQVR42u2deZQc1X3vv/dWdfXeI2k0kmYEEkKANrSAhACx2BHGcTAm4JgQL+DYsWP7xH5esLHfO3kg4+MkzvE77wQck8AxDifveX9O8l6OMRizCyQBAoRGu9DODNpm662qq+59f9yq6mW6enp6malq3TpndEY9PT21fOrW7/e9v9/3kr/4yxGO0o0DHOUvVf684ptqL1V/gVd5S+kr3Osn3OPzK97L69/v2rvKq3z2xMfm8Zue+17cpRr7XbIDvJFrMsGxVf/z9VwTzwta8dn1HZvn5eWTuSaA2gzMtc+TP2GufdL8CXPDA8w0wswncaO2CmaAlwDN6xkBJMwSZv/CDAC0zicHJiTLjzBPtN/TCTPqv+BTDjMmgHnC091GmCfYQ1XGzNMEM/dpzFzzMOq4Lu2GeYJ9VyXMMgGsO8zwOczglUmhhFnC7EeYJ05+XOZUqWbIBDCoCWC1a0IlzBLmToEZZSO0n6W5uk6ahPlch7n6CF07PZ+ekbkZSVFKcx0nzdV6RZUJ4DmYAAZcmqvFnCphlmpGENUMr4ulSpglzPXEzEGA2U4KpZohE8BgJoDVfkAlzBLmToHZQ+XwKcxSzZBqRh08qTJmhiw0CqCa4XVNVAmzVDM6BeYK2U7CLGEOjprhxZwqE0CZAAY1AawW+lEJs4S5U2AuUTmkmiHVjGCpGV5JOfUdzFyqGVLNaAxmoKqNgUwAA5UASpg9gJYwSzUjQGqG13GpEuYOhbkDCo0aCf1UqWZINSOIaobXRiXMEuZOgZlzXlmcJKU5Kc35X5qrdWyqjJmlNBdENaPyxPFylUPCLNWM4CWA1Y6NSpglzJ0Cc3nIIRNAmQAGLAGsqnJImCXMnQKzAFqqGVLNCKCa4Q10O2GWhUZSzWiTmuF1bKpMAGUC2Ckwux0rEmYJc9DUDK/9VjsNZkIASr1h5lx8EVL8m5xDFhoFMAGstt9qp6gZ1AZU1zkMg7u7yitOnKIQqGrxUEIhAkURe02oSCoc6N3DlWpGIGC2bQyC7c9MCEAApNMcmgYsujCEtZeHoYXJOKgIAY4dNXHkSAGhkHj93UELI6MWqAIYOgdjgKYRUAqoqoCd2OfABV3C7EuYiyN0QP2ZKQFMkyOfB276YAwbN8Zw4YUhTGY7dcrCyIgFRSF44408MmmOffsNDA9ZGB5iGBmxwDmHqhKEQgRqyA5XmPiS0tzUS3O1npZqUGNmQoBCgSMSofjUp5O48caY+w7L8t7l0hibc6CnR0FPjwIAWLSoeDMwBgwOmjh8qID+fh2nTpo4+HYBZ89asCyOkEoQDhNQSsC5GNmlNDd1aobXrpJP/vlpHkSYmQmAAPd/pxuLF4dgWeMTwrqeKyWxMnfj7OrvTacZ9u83sGe3gVdeyeHY0QLyeQZFASIRCkUVo3Yl3FLNaH1y64VQVaD9rmZQAmQyHJ/+dAofvDkO0wRUFS3fSpNDSsUNUzqCH9hv4NAhA6+9msfu3bobukQiRNx0rIPUDB9Jc7UQGgd0ENSMTIZjw4YI7v76zLbBPNFoXvkkOH3KwjNPZ/Dyy1kcPVqAYXBEo7aCwivjbZkAtgzmWjYGQSg0IhRgjOP666OucjFVGyHjR2ln9J7do+D2O1L4k9uTOHiwgN8+PobNL2YxNsYQDhNoIVL8HQlzW2Au87YLRKERAQwDmDtXxdJlWkMxcyu3sgkcNzQhuPhiDRdf3I2P3N6FrVuy+M1/jmFwwARVCaJRAoIq4YhUMyalZni9Tw1CzOz6lhEgq3NcfHEIySQFY9MLtNfo7SSFvb0qbr0thRvel8BbO/J4/PExvPlGHoQAsRipGopINaP+BLDaf9RA1mZw+HorlQU5B5JJig3XxLDhmhi2bcvhP/5tBG/tyAvpL0LBGB93TBLmycMsRugAFhpRBYHYnFG7tH5k/foo1q+P4rePj+GXPx/B4KCJaJRA0ygsi0s1A43DzHmtNVYqEkDfwEw5xsYYGJvahLBZsB3Zz0kkP/BHSTzwgz78xWdmIplSMDxsglCAkGlOAAMMM+AFtE/bphgHImGCvXsMDAyagQg/qoUjDtjxBMWHP9KFv/3ePLz/A0noeYZ8nkNRiFQzKn9eB8zVgfZzDyDjUBQgk2F443W9ZPIieBul4kJYFjBvnoqvfHU2/vreueibH8LIiDVewZHS3IQwe4/QPu4BZAyIRAiefCKD0VHmxqhB3AiBO/FiWRxr10Xx99/vxR/fmkI+z8VorRIpzdUJcznQHP7tASyp2eQcCIcJjhwp4MEHh8oUhaBuAmwCxoBEguJzX+jGvZvmoK8vhOGzFhSFFxsSpJpR43pzKKvX3LMpaG1TnItR+ugRE4wBK1eFQUixyq4yWXQSsameWWwEbGc/588P4fr3xjE4WMCB/QYUtTiNHng1o00wA4CyevU9m4IEc+mPQiGC17fnsGuXgcsujyAWI1WBdeSzaqALDZiUvdcPUp8IrSiuuz4BVSXY1Z+HrnOEw6RmHfa5IM3V2jsb6GCawAAc4QjBiRMmXnoph1OnLIRUgpmzFFcpsCzgwAED7w6ayOU5urqUCjmNuMpD6QjpyILTBbizL4xxrFwVxdJlYezq13H2rIVIhFadOj/XEsBqx0buuuskDyLMpbcgpUChAORyDKEQwfw+FapKAHBYFseJEyZMiyMapZg3T3SdWRbHihVhxBMEs2YpWLosjHCYYv58ddxJdHZnugC3LCHlZTIM9987iO3bc+juVtyJGAlz8dvqQAfQBMaRuTgTjbLOySUECGnF+mRDL75uGGKCRlFE/2AkQtDXF8KKlWF0z1Kw5rIIzj8/NC5MmQ64LUvsZzbL8OgjZ/Dbx0cRiwnjq/HNvOdGAljtW3LnXSd50GEed5eS8hNXesGLEHIbSuI2wDIL0A2OQoHbNRgECy8IYfFiDevXx7B0mYZIpCgMMQv27N7UQF2a1P7sJ0P4lx+dQddMRSS9TMLMxwEtTWDcuNoJV3SdwyyIJtnePhWr10Sw/soYli8PIxwu1jhP1YjtxNWKQvCznw7hRw+fQSqlQFFKJ5k6X83w+rYItIS56ntoSbJo6Bx5Q8A9b56CG9+fwLp1MSy8IFQWb09FSStjHJQS/PuvR/CT/3UWhsGhaQSMnRtqhhdaAmhpaVvfftujN+cchiHqLuIximuvi+HW27qwYGGoanjQ7mRx7+487v3rAeTzojuGMZ8ngG2CGeAgd955kkuYJ97vcScOAm7L4shkGOJxisWLNdx8SwobrolNWShimuKJsXdPHpv++wAMg7vJcSerGV7MKatXf2PTtCWAk4i9phTm2qe8eN3tb6NR0X0yMGDi+ecy2Lkzj8UXaZg5U3FnMNsVhlBKYJocc+aEMP88Db/9zShiMaVjajMmAzO4C7T0Z67vMKpD4frkaQSaRnDiRAHPPJ3GiRMmFi3SkEzRsqSzHVBbFseChRrCGsHmzRlEo7TkODtPzfC6Jsrq1V/fJBPAxmEue4fdSqVpYsTe1a9jy9YsLAtYuiwCSts3WlNK7LqWKDSNYuvLWURipBgenAMwV4Qc0p+5njCjnrjS+TYWo8jlGLa8nEP/zjwuXBxGd7fStqRRhDccq1ZHQQBs3ZJGPK6AWZ2ZAFb7Yy7QEuYaJ67BC+7YGsRiFO+cKODpp9MgBFiyNAxFIW0ZrQkR0t2lK6PY3Z/HkcM6olGl7Pg7FWYXaKlmNAZzvSYwnAmNmAN4aXMGR44YWL4igkSCtrw30pn9pJRgw7UJ7NyRw8BAwQ2DOkXN8Np3KmFuL8zOh1j2LF73bBVbt2Rx91fewY43c6C0WK/dSqg554jHKb74lTmIRGlFq1pnwsxRZVm3oEtzTpGS86UoxS9CuKcuPFX+zKbJkUxSZNIWvvWNAfz6V8OifBWthdpRPi68MIwvfnkOhkcs0c7VAdJcrb+lrFr1jU2dIM05Nc2mKSrS9Lyow3C/DKf/UMSYCrXd+QmAsr7E9lvaciaAC4WAV7dlcexoAVesj0MNkZYmiy7Ui8PI5RhefSWDRFyp3VgcEDVj/Kfw8mXdgpwAUgpks6KYqKdHxVVXR6FpZByE/Tt1GLpYS2XorOV+TxWCcBju8hOMeZ+7VpnAOJ8TTyj4/e/GMDrKcO+354mOlBZDzTlw1593Y9fOHA4eyCM6LgSZ/LH5BebKNXTIJz7xLg8qzIQI3TedZlh/ZRQ33BDHpSsjSKWqSwe6zmGZIuzYt8/A6CjDgQM6Duw3cPiwjrExBssEwhqBZrvzl9p0tcvRSFEJhocsrF0bw333z4Nm12O0SgFxPuvYUQP/5QtHQWjw1YxqMNtAD/KphLlVCSAhYhkIy+S4+UNJfPJTM8ouYLVdUWpYiJ09a2H3Lh379+t47dUcjh8THs/hMHEXIGIWbznMzq+pKsHwsIm162K47/5eV5Vo1UjtFDL9n18O4Z9+cBIzZqr1WY/5OAGsFtaWAx0wNcMwOO755mxceVXUrTCrVXBfpsWWdIFXJoqFAse+vQZe2ZbF9u05HHpbF05HcQqqYPxERYtMYFSVYHjIxNorYrj3271u5VyrRmrORL5wz93H0P9WHrEYKWvjCjrMAKCsWmVPfQdIzVAUYGyM4dbbUrj5Q0mYph3/TtA9Ugpvqd9caXMst0fLOXNUrLksihvfn8DChRpUleD4sQIyGSaWfVPKF+xsCOZxoQFHLE5x6KCB/ft0XHtdAqEWJ4qEAEuWRPDUEyN1LnHmTzXD6+cC6ICpGdksx5rLIvjq17phWa1ZkqJypHbCFkUhWLhQwzXXxrF2XQz5PMfRowVkMwxhez1DzltlAiP+btSBeq+Oa65LQLU72JuF2pkanzlLRShE8OLzacTiSnX4fK5meG3KqpVihA7KdDalQC7H8fE7Z+CCC0Jt6xCpBnd3t4IN18Sx7ooY9DzHkSO6iLMjdPypaMLRiFuiDuTgQR0HD+j4g/clK/ohmzkuMeJfsCiMbVsyGBoy7Q754MPsjtBBgZkAMJkwEL/rkzMQjdIp6eWrDEscsJctj+DgAQPHj4upZUVBa0xgIGYW43EFB/friEYpLl0ZhWVxu9+xuWNhjAvLhvM0PPnESPGGDJCa4ZUk0SAVGhEK5HMMS5eFMdPudp7qRYOcEIMxYNXqKP7+f/TiE3fNhKYRZDOlVrjN+zObJseMmQoefugUnnl6zC5oan46Ufjocay5PIY1l8WQSTMolAQeZqDMfbS1akY7q+YUdXotuxywGQOiUYo775qJb39nHhYsCGFs1AKlvGz/mjGBYYwjkRRQHzlsuKaOTSsedqh2x0dnlUy7N+/PPOUwl/hU8CLQwSg0cmeD4I+t1OP54kvC+J8Pzsd7NsaRzbLiz+tRBWo0tHIOhFSCobMWfvAPJ6HrHHXKExOO0pbFcfm6OG76UBdGR0z36eJ3aa6WXEqD1API7dFROCP5A2rH45kx0alyz7fm4nNf6MHYGEOhYCesdfQv1uoBtCzhyffG61k8+shpt0aj+RtSAHz7HbOQTFGYFg+ENFcF++Ix1T0y+6AHUHhDU+zepeP0adMdIf00WjMG3HxLCt/7fh9SKYpctnKJicZ8M0Q8reL//ccwXt+ebUk87SSI83pD2HhjCukxq3xffaxmlIYZGAd0QDpNhIUuMDxsYcebeVdS88vmxNZOG9T93+3FjBkKcjlmT7s3aQLDhaP/Dx88iVyWuYVHzcp44MCf3D4LqS4VpsmnNQFsBmYBdMDapoTkRPDkk2n35PvNvd8ZPRcs1PDdv+tF1wyKXJaV15I04GgkPKOBw4d0/PjR0y1ZY8ZZGaC3T8PS5RFxoxD/qxleu0H9rGZUPWQORCME/W/p+OeHhuz4lfsb6r/tw4yZCnI5DoWiKXsuywSSSQVP/GYEhw8Z4139G9iciaPbPjyzYpIqWDBXyHbBaZuyLDG58tSTaTz1u3SJuXl1sKcLdqcRVozUfZjRpUC3a7Abgdm9aBQoGBz/+MC7LWnfcp4c69YncNFFEeRyDJT6V5qrtRvUj2rGRPm/s2kRggcfOIsH/uGM68hZdL6HazNbOoXNWBH8qQBdUcQNeP4CDd/9Xh8IJTDNclvfycDsHEcsrmDHG1m89mpGaOJNJoicC+38vTekYBhMxNY+VjO8eFJWrSyd+g6WoxEhYp2V3bvz2PGmbvfrKUgmaVmx0elTJqIx6lbXUUqKa5lYxc9qpwJiWUKlSKUUbHkpbdc7N2ECQ8Q/Bw/oeO/GJLQwdWPiBqNpAMAFF4TxwvNjruLhVzXDiyc1yL4ZzuxWMkmxb6+O/rfySHVRLFkaRihERO2HBfTvzGHBQg3JJEUqpWD1mgguWRLG3LmqW5jDuT2at8nAXFGEB91NN6cwOFjA//7XM5g9W4VZ4JOHGWJfoxGKvbtz+M1/juBP/2yWW8TfaHJoWWJ127VXxPF/f30WKU0JFMwAQD72sQHeCY5GpU2y+Twra3qNRCgMg7u6LbMLnHp6VFx+eRRXXBnDylUR91MdA5hWg+2YlRcKHPffN4Dtr2WRSlZZK2USj2LL5Eh1qfjHhxcilVKaqp12PKdf25bGt75xDImEUuE37a8EsBpzyspL797k5wSwJsweHSjhsDBNDGmAFhJXV7ONFDWNuKtIDQ9Z2Lkjh2efSWPnzjwyaYbzz9cQDhfXZGm1CQxAEAoRXLI0gs3Pp13728nC7IQraojg9GkTS5dFsfCCcFMdLs7yHHPmaXj91QwGBwvQNDquzsOvMAOAsnJlDaADagLDeNE4sXSWsfRL9PEB4SgR3SjHC9i2NYctL2cADixaFIYaIm2B2rI4ZsxQ0Ts/hCceF/a3jE8eZufzGAOGhkzc+IddwnsEpOGCF8ZEx87QkIltW9O2i+n01WZMBmbwWkCfI45GzAbcGblHRy28+HwG/f15zJ6toG9+cbmJVvtlnDdfw769Oo4cNhCJ2EniJB2NOAe0MMXRowYuviSC8xeEwRgHabhuWjydEikFv39yBNNZaDRZmMfp0H6U5qbK0ciR80IqwaxuFfv25vHfvvkOHnv0DAoF3pJZucqRWlEJvvDFOUgkFZgmn3hQ9Tg2AgAMNoDN1eI5N21fn4bZs1X32P0kzdXAsArQQfZnboFvhigHZYhECLq6FPzsp8P4r998B6dOmm4NdEtH6fND+NOPzkR6zKrdjVLD0YhZwsdu+6sZHDuqN1Uz7YREmkawZm0cus5ASzVpn6gZXq1s1FdqxjTDXPqNMwmT6qLYt0fHX33+OLa/lnU15VZBzTlw001d6O0N2RMa1Y+NT8CDogCjwxZe2pyu73xMoEgTAlxzXRKqUuyXnOpCo8nCDPDK8lEf+zNPIcyl/7NMsYZKocBw/32D2P5atmVdI075ZjxB8aE/noGsXUFX97GV2ChwxhEKU2x9OdN076ETf1+6MmaHHawiyZx+NcOrxpyWJoBBMxvndcJMiJDGqEKg2F+uzlyHCYxliRlJSoH77xvAay0cqZ1R+o9unoHeXg26XhylJ+NoxLhQbA7sz+P4MaOpmL+0kXbxxRHkdV4yFe5fmAXQHapmEAIolIAQDsPgGB1jGB623K/0GBNmjQRFF9IaObGQswSA9987gAP7dbfZtNlRmnOORILilttmQM8LhaIRey6FEmTSFra+3HzY4ag6y5ZHhWpCWqhmtAlmoUNf+rVNnaZmKAqBnudIpy1QhWBebwhXb4jj6g0xrFoVxZrLopg7JwQ9zzEyYiKTZqAUCIWo0IM9zjS3tWvDgGsCo2nN1lAIi18AmN0TwhOPD4PXdZOMvyaEiCnxfI7jhhu73JqVZuQ7xjl+9/gINNsV1S9qhteIqHaSmuFcvJEhExcu1nDVhjiuujqGxReFq15YywL278tj65YsXtqcxpEjBaSStHzB+4qdsUwgHqPo35nDYz8+gy99uaepGgoRdognwJw5KjZcm8DvnhhBKqXAsiaWVCulx3CY4tDbOs6cNjGvN9Swfu78Ts+cEFIzKAo6r/k5fBrDjNJ7qfrUd0BWm6qEolDgKBgct9zahW98ay4uXxvFrG7VjSdZ2eyhMIaZ3SM87DbekEQmzbB7Vx6EiNky7qHHWwxIJETTak9PCJcsidiPZdLEKC0SOVUhePb3YyVTzvXB7LxAKUE6bWH5iiguWBR26zMaBTqZVPDi82M4+W4BoRDxXcxc+edpp8Cs6xyJuIIvf7UHf/n5bkQiQud1EiOxPEV5UuiMapat437pyz34qy/1uMVMlUXupSfOsjhiMYpf/WII6TRzLbYaj6XF7y9fEcXceaqQ8KqoGRNdY0LEm59/ZtT93EY3p2589ZoYDKOKAuMzmD10aP9Jc3wCmA2DI5VS8Hff78XG9yVgmUWjxYkKdRzQuW0XcNPNKfzN9/oQiRAUCiVKSMWJEx3oBMeO6XjM7u9rSvu1GxOSKQWrL4shn2egCiZtz8W5WPv71KlCS6brnZpzzuF7mMuBDnBthlng+OznZqGvT3QtN+KsJNQOUbO86EINn/pMt5DQvI8YlsWRTCh45qkxDA6YTXdhOzfEtdclxU3GyMTXpOIFJ44+ftzA4ECz8p34++vWJ+wKRe4bNcOrL5MGXc0YHrbw4Y904drr4jBNPt5Jc5Kbqgqo//ADKdz0wRRGRhjouISvZLF0hWAszfCrX5y14/PGiXYe6UuXRdHVZdd3kMn7M1NKkB5j2L0rhzrGgwm3aJROfmSupWagPTC7OnTQ1AxnRM3nGJYsCePjn5gJxtCU0lB5o3AOfPqzs7FgYflkR+V+M8YRjRJseSmDXI43NUq76wsmKBYtCou/S+u5xpXrMogE+fgxo/6BwyMc4xzoO09zzwMlaD7M4O2BuSTkCF6hESUE+TzDe94bR8juz2ulyz1jIum79vq4DWr1/RalpxSnT5t4+qlRF/JGN6ceeemyCCxLrCExWRdQbn/GyZNm0xo5AEQitGTxTt4czGgfzLYvRzALjZjFkEgQXL4uZic/re2XclSHK6+KIxItmRGs5rpvt4C98PxYWZd5M9uKldHqn1OHoxHnolpujx1yNOsp7X4G9zfMZUlhkAqNKOXI6xzzz9ewYIHmPh5buTm1HpcsiaB3rgrDqF6v7CgwkSjB/r15HD9u2MvBNRdHX7I0itk9WnkF3iTsuYTa0QoTGvEBV1yZgG7U0Np9ALMLdJAKjZy1GQomx7LlYTvOa4/BhpiUAJYsi6BQ5WLyEngUSpAes7B3T76+G3OCTdNKJEc+WZhtSfGojgP7cm4o0+z++EnN8Ho7DWLblHOBzjtPa0kWP5HAMv88DVahiol5ybFxLoqK3tqRK5O8GonfLUtUuq1YGRV6NCV1w+y8h9iJofCTbn5zTRw9rokfYObwtNMNRtuUYUyNx5dh8LJ64Grd2cIZleDAvjyyWdZ0HE0pEI8ptddsqbn2MkDtDvhWbLG4UiWs8w/M5SpHQNumPB+DLd40jVQ5FF5F7SAYGBBrGRLS/JND15lXzDGxoxFE8dWRI0bzySCAtesSiMdKPES4v2B29oYGtW2KEmBwoNASWarW4x8Qf4eqpMy8Bh6mkN72WZP/u2sui1WdUq/HnosQAsvkrtLRkjyDwHcw8wpCaNti5jbCzJmYEezfmW+LZFc6OnEO7O7PIaQRMM5r5gPO0sbbtqTLFIJGtzlzQ+Nu1sl6zbUuKOO+SwCrrelNp1qa42i+B1DUKxAcO2bg+HGj5RYDparAgf06BgZNd/LGkxAiuq8jUYpFi8NNJYbOVig0bmnLbLf/ZSuize0LLzlAn8Nsj9D+VTNqnThFAcZGLWx/tYWP1CpPkK1bMshmLdeo3PNpzAGLcUQiBPPnay0JhcpUlQZcQCkVNr6tGqG5H2Gu2CkaBDWj2hlymjifezYNy2rPTKGuM7z4/BgiETKh/7JzA3DeOvWF14zc6nM0MvTW7otf1AyvH9AgqBnVzhDnogqsvz+Pn/90SHRhm63TXCkFHnv0DA4e1BEJ09r3Yolvhuh2ac1N5XbN8MZgBoSZYys2x0zeL2qG18+p39WMWmfIsjhSSYqf/2QIr2zLQrFLP5uFWVUJnn1mDP/+b8Pj7G5rwawoBGOjYrbQsc5tZjTc8WYGzKqcoawPZkIITINj55uZpspaGRddK7t2ZpAp9Q3xIcwu0H5VM2qdISfhJkTkKw/94DTOnDbteubGkh8H5hMnCvjnh05CVSYIuSocjQjhsBjH5hfG7BUCSEMwC59rPt7pfxIjs6MEbX5hzH1yNMI0IWJkfuG5UYDb9dnTLM3V4o0G1dGoWI8MhCOifPOeu0/gpc0ZtyjHaxGhSoAsS8wEqirBM78fwze/fgzpUWbDVP+xOWt/v/5aVlgoNLAwqNPUevCAjkMHdYSjyviyzTqelowBkSjF/j05HD2i2xIkn+S+iMTy7FkTb76RQSxOwSx/qBleF1O5dMXXNvlZzagFcymUoRAwOsqw+cU0LBO4dGW0GPdxUeJZ2fXtrLNCKYFhcPz4R2fwo0dOwzDEWoheUmAtMFSVYGTYwuBAAdden4Rlhwz1DNaOocvoKMN37juOkRELIRUN+zNTSlAwOPbtyeM9G7vsBoj69oWXnK+/2XQMh97OIxymJVPx/oOZA6VABxNmV1KyaykUSvDKtiy2b88im2VIJhWkuhQXXOfLuaiHDxl48olRPPzQKTz37CgScVpztm+iUY4zIBIh6H8rh+7ZKpYtj5atLuAJs8VBFQJCCH74wLvY/EIaqVTFkhCTzGM4F0+vt9/Ow7Q4rrwq6TYv1AqHhMm78Br5xU9O4Zc/O42uGWrJ6DwN0hzqTMrvuP0Y97OaMakT54jrCkEuy6AbDKmUgvPOD2HFpRH09ITcx+jAOwXs3pXHsWMG0mkL4TBBNELrTgAnOjZCAKPA8Wcf68bH75pdsrRceRhESLFMdGjIxCMPncRTT44gkVDsjpXmrgm39ehs2sJNt8zEZz8/D4mkUn1f7HMHiEmdf3nkXfzy56cQCdOSp5V/EsBq14TccftR3hEwV5w4QkW9h2WJEkqzwMu0ZKoQKCpBOCwMZ9hE8fYkYC4F6cwZExs3pvDRO2fjoovCVRpuxSJHu/pzePiH72LP7jxmzVJbArP97HKbec+cLmDN5Ql85vNzsWx51F0KrlLl2bcnh8cefRcvPjeK7tmhkvPmb5jLgfaxmlHH9FTtTuAqigN3JCk2+WUg6oG5VL/NjFlQQwSLLgzj6g0JnHe+BsbFTbd7Zw6vbE3j+HEDCiWIxihMszUjc+VJUVWCbIaBQ8wgXnl1EkuWRkWIQYHDb+fx8uZRHD6kw7KEcU9RBvVnzIyqQDcRM/sd5oYWtaz32Oo0gXHUjnzeglngZessEhBoYfGk4Lbc1g6Yi4mieFnPcxR0Vi492qYykQgFAaY0zGgFzACgBjEBnPjYfQBzxVLGAEc0SkFiBJWnjTHekDQ3WZhRAmlYI4hElKrHXL5+eHBgFkBLmNsKc+kLDrTTvhC8XWjErIkefv5VM7yOjU6QhtUWKtuZAE4UZrQR5vpmQybvaOT90f5cCH4qEsC6eavj0N0ROshqRjtgnqyaUQ8U7YaZ+9A4sZ1qhhc4VMIsYe4UmCti6GBLc35QM6YaZr9a2k5VAjiupLgItEwAJczBh9keoSXMrVYzfAGzD01g2g2zAFrCLGEOmDRXS62hUpqT0pxvpLkmYS7ToaWaIdWMIKkZXruqSjXD/zDLBLA+mKsCLaU5CXNQYQZ4EWiZAAY0AZQwl/1HlTBLNSOIaobXsVGpZkg1Y8rVDKAtMAOAKtUMqWYEUc3wOrNqp8Is1YxzI2auvJyqVDMkzJ0CMzxHaFloJGEOIMzVgZZqhlQzAqBmeDFHpZoRcDUDUwuzX9QM7vELqlQzpJoRRDXD6xeohFnC3CkwixhaqhkyAQxoAljtPVTCLGHuFJhdHVqqGVLN6ASYAUCVMEuYgybN1bomVEpzAZDmOrxtqqmRuWKjUs2QakYQ1Qyvw1ADnwD6FGaZAE4NzJW/qUo1Q8LcKTCLEVomgBLmDoG5pHxUwizVDJ+rGXXAbCeFUs2QaoY/C40m/uPjX1SlmiHVjCCqGV77TSXMEuZOgdkdoaWaIRPAoMbM44CWbVMS5k6BuUK2k2rGOaNmdCjMvKxjRcIspbnphrkFeQyV0pyU5nwzMje43x42BlLNkGpGcNQMr2ui+krN8CnMMgH0b8xc+fP/D4SvFh5L36ZSAAAAAElFTkSuQmCC",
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
