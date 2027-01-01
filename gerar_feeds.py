#!/usr/bin/env python3
"""Gera feeds RSS a partir de paginas web usando seletores CSS.

Le a lista de paginas em feeds.yml, extrai os itens de cada uma e grava
um arquivo RSS por pagina em docs/, alem do site (docs/index.html e as fichas\nem docs/e/, feitas pelo paginas.py).
Guarda em docs/estado.json a data em que cada item foi visto pela primeira
vez, para que o leitor de RSS mostre os itens novos na ordem certa.
"""

import datetime
import email.utils
import hashlib
import json
import os
import re
import sys
import time
import unicodedata
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import parse_qs, urljoin, urlparse
from xml.sax.saxutils import escape, quoteattr

import requests
import yaml
from bs4 import BeautifulSoup

import arquivo
import cambio
import condicional
import documentos
import fichas
import limpeza
import pci_mcp
import paginas
import preparo
import previstos
import ajustes
import legivel
import google_noticias
import links
import repetidos
import recorrentes
import resumir

RAIZ = Path(__file__).resolve().parent
SAIDA = RAIZ / "docs"
ARQ_ESTADO = SAIDA / "estado.json"
MAX_ITENS = 60
MAX_NO_FEED = 100        # itens no arquivo de cada feed; os mais antigos sao apagados
HORAS_SEM_RELER = 6       # rodada manual nao rele feed lido ha menos disso (a agendada sempre le)
# v159: muda a cada versao que mexe na leitura; a 1a rodada depois de subir a versao rele todos os feeds
# (antes a rodada manual reaproveitava o .xml da versao anterior, com os defeitos dela)
VERSAO_LEITURA = "v159"
# v159: noticia do Google Noticias com mais que isso nao entra (a busca devolvia noticias de 2017 a 2020)
NOTICIA_DIAS_MAX = 45
FALHAS_PARA_ALERTA = 6   # execucoes seguidas sem dados antes de avisar (6 = 1 dia)
ARQ_ALERTA = RAIZ / "alerta.txt"   # fora de docs/: so serve para o workflow avisar
CABECALHOS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    ),
    "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.8",
}
DATA_RE = re.compile(r"\b\d{1,2}/\d{1,2}/\d{2,4}\b")


def sem_acento(texto):
    """Minusculas e sem acentos, para comparar 'Educação Física' com 'educacao fisica'."""
    nfkd = unicodedata.normalize("NFKD", texto or "")
    return "".join(c for c in nfkd if not unicodedata.combining(c)).lower()


def slugify(texto):
    return re.sub(r"[^a-z0-9]+", "-", sem_acento(texto)).strip("-") or "feed"


def limpar(texto):
    texto = (texto or "").replace("ơ", "ti").replace("Ɵ", "ti")   # v157: ligadura "ti" de PDF
    return re.sub(r"\s+", " ", texto).strip()


def como_lista(valor):
    if valor is None:
        return []
    return [valor] if isinstance(valor, str) else list(valor)


def resolver_link(href, base):
    """Junta links relativos e desfaz redirecionamentos do Google (google.com/url?q=...)."""
    link = urljoin(base, href)
    partes = urlparse(link)
    if partes.netloc.endswith("google.com") and partes.path == "/url":
        alvo = parse_qs(partes.query).get("q") or parse_qs(partes.query).get("url")
        if alvo:
            link = alvo[0]
    return link


DATA_COMPLETA_RE = re.compile(
    r"\b(\d{1,2})/(\d{1,2})/(\d{4})(?:\D{0,5}?(\d{1,2})[:h](\d{2}))?"
)
FUSO_BRASILIA = datetime.timezone(datetime.timedelta(hours=-3))


def data_no_texto(texto):
    """Primeira data dd/mm/aaaa (com hora opcional) do texto, como timestamp.

    Sem hora, usa meio-dia, para o dia nao mudar por causa de fuso no leitor.
    """
    for m in DATA_COMPLETA_RE.finditer(texto or ""):
        dia, mes, ano, hora, minuto = m.groups()
        try:
            quando = datetime.datetime(
                int(ano), int(mes), int(dia),
                int(hora) if hora else 12, int(minuto) if minuto else 0,
                tzinfo=FUSO_BRASILIA,
            )
        except ValueError:
            continue
        return quando.timestamp()
    return None


def texto_contexto(el, modo):
    """Texto usado nos filtros e na descricao.

    modo 'auto': sobe ate 4 niveis a partir do item e usa o primeiro bloco que
    contem uma data (dd/mm ou dd/mm/aaaa). Serve para listas em que o link fica
    num bloco junto com estado, vagas e datas, como no PCI Concursos.
    """
    if modo == "bloco":
        # o bloco do anuncio: o primeiro ancestral com mais texto que o link (tipo de
        # vaga, local, data), sem chegar a pegar a lista inteira
        proprio = limpar(el.get_text(" "))
        meus = {a.get("href") for a in ([el] if el.name == "a" else []) + el.find_all("a", href=True)}
        atual = el
        for _ in range(4):
            if atual.parent is None or atual.parent.name in ("body", "html", "[document]"):
                break
            atual = atual.parent
            # parou de ser o bloco deste anuncio se ja tem link de outro anuncio
            if len({a.get("href") for a in atual.find_all("a", href=True)} - meus) >= 2:
                break
            texto = limpar(atual.get_text(" "))
            if len(texto) > len(proprio) + 15:
                return texto if len(texto) < 1500 else proprio
        return proprio
    if modo != "auto":
        return limpar(el.get_text(" "))
    atual = el
    for _ in range(4):
        if atual.parent is None or atual.parent.name in ("body", "html", "[document]"):
            break
        atual = atual.parent
        texto = limpar(atual.get_text(" "))
        if DATA_RE.search(texto):
            # Evita pegar um bloco grande demais (a pagina inteira, por exemplo).
            return texto if len(texto) < 1500 else limpar(el.get_text(" "))
    return limpar(el.get_text(" "))


# ---- abrangencia: so concursos nacionais ou do Nordeste (feeds.yml: abrangencia: nordeste_ou_nacional)
_UFS_NE = {"al", "ba", "ce", "ma", "pb", "pe", "pi", "rn", "se"}
_UFS = _UFS_NE | {"ac", "am", "ap", "df", "es", "go", "mg", "ms", "mt", "pa", "pr", "rj", "ro", "rr", "rs",
                  "sc", "sp", "to"}
_UF_NO_TITULO = re.compile(r"(?:^|\s)[-–]\s*(" + "|".join(sorted(_UFS)) + r")\b(?!-)")
_ESCOPO_NACIONAL = re.compile(r"\bnacional\b|todo o (?:brasil|pais|territorio)|todos os estados|diversos estados|"
                              r"varios estados|todas as regioes|em todo o brasil|abrangencia nacional")
_ORGAO_NACIONAL = re.compile(r"\bebserh\b|\binss\b|\bibge\b|\banvisa\b|ministerio d|marinha do brasil|"
                             r"\bmarinha\b|\bexercito\b|aeronautica|forcas armadas|policia federal|receita federal|"
                             r"\bcorreios\b|petrobras|caixa economica|banco do brasil|fiocruz|\bfunasa\b|\bcnen\b|"
                             r"agencia nacional|conselho federal|tribunal superior|\bsenado\b|camara dos deputados|"
                             r"\bconab\b|\bembrapa\b|\bhemobras\b|\binca\b|ministerio da saude")
_NORDESTE = re.compile(r"nordeste|alagoas|bahia|baian|ceara|cearense|maranh|paraiba|paraiban|pernambuc|piaui|"
                       r"rio grande do norte|potiguar|sergipe|sergipan|recife|salvador|fortaleza|sao luis|"
                       r"joao pessoa|teresina|natal\b|aracaju|maceio|campina grande|caruaru|petrolina|juazeiro|"
                       r"feira de santana|mossoro|vitoria da conquista|imperatriz|garanhuns|sobral|crato|"
                       r"\bufpe\b|\bufrpe\b|\bufba\b|\bufc\b|\bufpb\b|\bufcg\b|\bufrn\b|\bufal\b|"
                       r"\bufs\b|\bufpi\b|\bufma\b|\bunivasf\b|\bufape\b|"
                       # v163: sigla de orgao estadual com a UF ("Seduc-CE", "SEC/BA") e UF entre parenteses ("(PE)")
                       r"\b(?:seduc|seduce|sedu|sec|see|seec|sead|sesa|sefaz|detran|tce|tj|dpe|pm|pc)[-/ ](?:al|ba|ce|ma|pb|pe|pi|rn|se)\b|"
                       r"\((?:al|ba|ce|ma|pb|pe|pi|rn|se)\)")


def abrange_nordeste_ou_nacional(t):
    """t: texto sem acento e minusculo, comecando pelo titulo."""
    if _ESCOPO_NACIONAL.search(t):
        return True                          # "em diversos estados", "concurso nacional"
    # unidade regional das Forcas Armadas: vale o numero (2o/3o Distrito Naval = Salvador/Natal;
    # 6a/7a/10a Regiao Militar = Salvador/Recife/Fortaleza)
    dn = re.search(r"(\d{1,2})\s*(?:o|a|º|ª)?\s+distrito naval", t)
    if dn:
        return dn.group(1) in ("2", "3")
    rm = re.search(r"(\d{1,2})\s*(?:o|a|º|ª)?\s+regiao militar", t)
    if rm:
        return rm.group(1) in ("6", "7", "10")
    uf = _UF_NO_TITULO.search(t[:160])       # "SEAD - MA abre concurso...", "5a Regiao Militar - PR:"
    if uf:
        return uf.group(1) in _UFS_NE
    if _ORGAO_NACIONAL.search(t):
        return True                          # EBSERH, Forcas Armadas, INSS... sem estado no titulo
    return bool(_NORDESTE.search(t))         # cita estado/cidade do Nordeste; senao, fora


def passa_filtros(texto, cfg):
    t = sem_acento(texto)
    contem = [sem_acento(p) for p in como_lista(cfg.get("contem"))]
    if contem and not any(p in t for p in contem):
        return False
    # Termos em "ignorar" sao apagados antes de aplicar "nao_contem"; assim
    # "pos-doutorado" nao e barrado por "doutorado".
    if any(sem_acento(p) in t for p in como_lista(cfg.get("sempre_manter"))):
        return _passa_ano(t, cfg)       # ex.: pos-doutorado entra mesmo citando mestrado
    t_excl = t
    for termo in como_lista(cfg.get("ignorar")):
        t_excl = t_excl.replace(sem_acento(termo), " ")
    # "manter_se_tiver": estes termos salvam o item de qualquer exclusao abaixo
    # (ex.: "pos-doutorado" num post que tambem fala de mestrado).
    salvo = any(sem_acento(p) in t for p in como_lista(cfg.get("manter_se_tiver")))
    if not salvo and any(sem_acento(p) in t_excl for p in como_lista(cfg.get("nao_contem"))):
        return False
    # "nao_contem_palavras": exclui so a palavra inteira ("curso" nao pega "concurso")
    if not salvo and any(re.search(r"(?<![a-z0-9])" + re.escape(sem_acento(p)) + r"(?![a-z0-9])", t_excl)
                         for p in como_lista(cfg.get("nao_contem_palavras"))):
        return False
    # "excluir_se_apenas": exclui o item so se, tirando o termo, nao sobrar
    # nenhuma das palavras de "salvo_se_tiver". Ex.: descarta "Educacao Fisica"
    # sozinha, mas mantem "Professor de Fisica e de Educacao Fisica".
    for regra in ([] if salvo else como_lista(cfg.get("excluir_se_apenas"))):
        termo = sem_acento(regra["termo"])
        if termo in t:
            resto = t.replace(termo, " ")
            if not any(sem_acento(s) in resto for s in como_lista(regra.get("salvo_se_tiver"))):
                return False
    if cfg.get("abrangencia") == "nordeste_ou_nacional" and not abrange_nordeste_ou_nacional(t.lower()):
        return False
    return _passa_ano(t, cfg)


def _passa_ano(t, cfg):
    if cfg.get("ano_atual_ou_seguinte"):
        hoje = datetime.date.today()
        anos = [hoje.year, hoje.year + 1] + ([hoje.year - 1] if hoje.month <= 2 else [])
        # Em janeiro e fevereiro ainda valem editais do ano anterior (ex.: edital
        # 52/2026 com inscricoes em janeiro de 2027).
        if not re.search(r"\b(" + "|".join(map(str, anos)) + r")\b", t):
            return False
    return True


def selecionar(sopa, cfg):
    """Aceita um seletor ou uma lista; usa o primeiro que encontrar algo."""
    for seletor in como_lista(cfg["item"]):
        blocos = sopa.select(seletor)
        if blocos:
            return blocos
    return []


# texto de botao que nao diz o que e o item
TITULO_GENERICO_RE = re.compile(r"^\W*(?:download|baixar|clique aqui|saiba mais|leia mais|acesse|ver mais|"
                                r"veja|edital|arquivo|pdf|link|aqui|mais informacoes|visualizar(?: concurso| edital| processo)?|detalhes|abrir)(?:\s+(?:o |do |aqui|edital|"
                                r"arquivo|pdf|mais))*\W*$", re.I)


def extrair_itens(html, cfg):
    """Devolve lista de dicts {titulo, link, descricao} segundo a configuracao."""
    sopa = BeautifulSoup(html, "html.parser")
    for lixo in sopa(["script", "style", "noscript"]):
        lixo.decompose()

    por_link = {}
    for bloco in selecionar(sopa, cfg):
        if cfg.get("link"):
            el_link = bloco.select_one(cfg["link"])
        elif bloco.name == "a":
            el_link = bloco
        else:
            el_link = bloco.find("a", href=True)
        href = el_link.get("href") if el_link else None
        if href and href.startswith(("#", "javascript:", "mailto:")):
            continue
        link = resolver_link(href, cfg["url"]) if href else cfg["url"]
        # "link_nao_contem": descarta links de compartilhar, PDFs soltos etc.
        if any(s.lower() in link.lower() for s in como_lista(cfg.get("link_nao_contem"))):
            continue

        titulo = ""
        if cfg.get("titulo"):
            el_tit = bloco.select_one(cfg["titulo"])
            titulo = limpar(el_tit.get_text(" ")) if el_tit else ""
        if not titulo and el_link is not None and cfg.get("titulo_atributo"):
            titulo = limpar(el_link.get(cfg["titulo_atributo"], ""))
            # "Baixar arquivo EDITAL DE ABERTURA" (SIGRH e afins): fica só o nome do documento
            titulo = re.sub(r"^(?:baixar(?: o)? arquivo(?: de| do| da)?|download(?: do arquivo)?)\s*[:\-–]?\s*", "", titulo, flags=re.I)
        if not titulo:
            titulo = limpar((el_link or bloco).get_text(" "))
        if re.match(r"https?://|www\.", titulo or ""):
            # v169: link cujo texto e o proprio endereco (Professor Superior): o titulo e o negrito/titulo de antes
            anterior = (el_link or bloco).find_previous(["h1", "h2", "h3", "h4", "h5", "h6", "strong", "b"])
            achado = limpar(anterior.get_text(" ")) if anterior else ""
            titulo = achado if len(achado) >= 6 and not re.match(r"https?://", achado) else ""
        if TITULO_GENERICO_RE.match(sem_acento(titulo)):
            # v174: botao numa linha de tabela (IFPB: "Visualizar concurso" na coluna Acoes): o titulo e a 1a celula
            linha = (el_link or bloco).find_parent("tr")
            celula = linha.find(["td", "th"]) if linha else None
            achado = limpar(celula.get_text(" ")) if celula else ""
            if len(achado) >= 8 and not TITULO_GENERICO_RE.match(sem_acento(achado)):
                titulo = achado
        if TITULO_GENERICO_RE.match(sem_acento(titulo)):
            # botao "Download EDITAL", "Saiba mais"...: usa o titulo escrito antes do botao
            anterior = (el_link or bloco).find_previous(["h1", "h2", "h3", "h4", "h5", "h6"])
            achado = limpar(anterior.get_text(" ")) if anterior else ""
            if len(achado) >= 8 and not TITULO_GENERICO_RE.match(sem_acento(achado)):
                titulo = achado

        contexto = texto_contexto(bloco, cfg.get("contexto"))
        if cfg.get("descricao"):
            el_desc = bloco.select_one(cfg["descricao"])
            descricao = limpar(el_desc.get_text(" ")) if el_desc else ""
        elif cfg.get("contexto") in ("auto", "bloco") and contexto != titulo:
            descricao = resumir.sem_enfeites(contexto)
            if sem_acento(descricao).startswith(sem_acento(titulo)):
                descricao = descricao[len(titulo):].strip(" -–:|")   # nao repete o titulo
        else:
            descricao = ""

        # "titulo_regex": o titulo tem de casar (ex.: FAPESP, so bolsa de pos-doc em area proxima)
        if cfg.get("titulo_regex") and not re.search(cfg["titulo_regex"], sem_acento(titulo).lower()):
            continue
        if not titulo or len(titulo) < 4:
            # Links sem texto (imagens) so servem se outro link igual trouxer o titulo.
            titulo = ""
        if not passa_filtros(f"{titulo} {contexto} {descricao}", cfg):
            continue
        # "titulo_deve_ter": o titulo precisa de um destes trechos (ex.: "nº"), para
        # descartar links soltos como "Chamada" (o PDF) ou "Territórios Priorizados"
        if cfg.get("titulo_deve_ter") and not any(sem_acento(p) in sem_acento(titulo)
                                                   for p in como_lista(cfg["titulo_deve_ter"])):
            continue
        if any(sem_acento(p) in sem_acento(titulo) for p in como_lista(cfg.get("titulo_nao_contem"))):
            continue

        chave = normalizar_link(link)
        anterior = por_link.get(chave)
        if anterior is None or len(titulo) > len(anterior["titulo"]):
            data = data_no_texto(contexto) if cfg.get("data_no_texto") else None
            por_link[chave] = {"titulo": titulo, "link": link, "descricao": descricao, "data": data}

    itens = [it for it in por_link.values() if it["titulo"]]
    return itens[:MAX_ITENS]


def id_item(it):
    """Identificador antigo (link + titulo). Mantido so para reconhecer itens ja publicados."""
    return hashlib.sha1(f'{it["link"]}|{it["titulo"]}'.encode()).hexdigest()[:16]


def normalizar_link(link):
    """Mesma pagina, mesmo texto: sem www, sempre https, sem #ancora, sem
    parametros de rastreamento (utm_*, fbclid...) e sem barra final."""
    from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
    partes = urlsplit((link or "").strip())
    host = partes.netloc.lower().removeprefix("www.")
    consulta = urlencode([(k, v) for k, v in parse_qsl(partes.query, keep_blank_values=True)
                          if not k.lower().startswith(("utm_", "fbclid", "gclid", "mc_"))])
    caminho = partes.path.rstrip("/") or "/"
    return urlunsplit(("https", host, caminho, consulta, ""))


def atribuir_guids(itens, slug, estado):
    """Da a cada item um identificador fixo, ligado so ao link (normalizado).

    Assim, se o site mudar o titulo de uma noticia ja publicada, o leitor de
    RSS nao recebe o item de novo. Itens publicados com o identificador antigo
    (link + titulo) continuam com ele, para nao gerar duplicatas na troca.
    Devolve o conjunto de links que o feed ainda nao conhecia.
    """
    mapa = estado.setdefault("_guids", {}).setdefault(slug, {})
    vistos = estado.get(slug, {})
    novos = set()
    for it in itens:
        # Em feeds que juntam fontes rotuladas, o mesmo edital pode vir ora do
        # DOU, ora da pagina da universidade: o identificador segue o edital,
        # nao o link, para o leitor nao receber o mesmo concurso duas vezes.
        chave = chave_edital(it) or normalizar_link(it["link"])
        guid = mapa.get(chave)
        if guid is None:
            antigo = id_item(it)
            if antigo in vistos:
                guid = antigo                       # ja publicado antes da mudanca
            else:
                guid = hashlib.sha1(chave.encode()).hexdigest()[:16]
                if vistos or mapa:
                    novos.add(it["link"])
            mapa[chave] = guid
        it["guid"] = guid
    return novos


# Caracteres que o XML 1.0 nao aceita (bytes de controle, vindos de arquivo
# binario ou de PDF mal convertido). Um so deles invalida o feed inteiro.
_XML_INVALIDO = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")


def xml_seguro(texto):
    return _XML_INVALIDO.sub("", texto)


# Tudo o que apareceu nesta execucao (fontes, feeds, artigos, site): o resto sai do estado no fim.
PRESENTES = {"links": set(), "guids": set()}


def marcar_presentes(itens):
    for it in itens or []:
        link = it.get("link")
        if link:
            PRESENTES["links"].update((link, normalizar_link(link)))
        if it.get("guid"):
            PRESENTES["guids"].add(it["guid"])


def montar_rss(cfg, itens, estado_feed):
    agora = time.time()
    entradas = []
    for ordem, it in enumerate(itens):
        guid = it.get("guid") or id_item(it)
        PRESENTES["guids"].add(guid)
        # Itens novos na mesma execucao recebem segundos decrescentes, para o
        # leitor manter a ordem da pagina (o primeiro da pagina e o mais novo).
        primeira_vez = estado_feed.setdefault(guid, agora - ordem)
        if it.get("data"):
            # data publicada no proprio site; nao pode ser no futuro
            primeira_vez = min(it["data"], agora)
        entradas.append((primeira_vez, guid, it))
    entradas.sort(key=lambda e: e[0], reverse=True)
    # So os mais novos ficam no arquivo; os antigos saem (o leitor guarda o que ja recebeu).
    entradas = entradas[: cfg.get("max_no_feed", MAX_NO_FEED)]

    partes = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<rss version="2.0"><channel>',
        f"<title>{escape(cfg['nome'])}</title>",
        f"<link>{escape(endereco_principal(cfg))}</link>",
        f"<description>{escape(cfg.get('descricao_feed', 'Feed gerado de ' + endereco_principal(cfg)))}</description>",
        f"<lastBuildDate>{email.utils.formatdate(agora, usegmt=True)}</lastBuildDate>",
    ]
    for quando, guid, it in entradas:
        partes += [
            "<item>",
            f"<title>{escape(legivel.texto(it['titulo']))}</title>",   # v156: sem LaTeX cru no leitor
            # v142: so link http(s) vai para o leitor (nada de javascript: vindo de pagina raspada)
            f"<link>{escape(it['link'] if re.match(r'https?://', it.get('link') or '') else endereco_principal(cfg))}</link>",
            f'<guid isPermaLink="false">{guid}</guid>',
            f"<pubDate>{email.utils.formatdate(quando, usegmt=True)}</pubDate>",
        ]
        if it.get("descricao_html"):
            desc = re.sub(r"(/e/[0-9a-f]{16})\.html", r"\1/", it["descricao_html"])   # v157: ficha sem .html
            partes.append(f"<description>{escape(desc)}</description>")
        elif it["descricao"]:
            partes.append(f"<description>{escape(it['descricao'])}</description>")
        partes.append("</item>")
    partes.append("</channel></rss>")
    return "\n".join(partes) + "\n"


def endereco_do_site(config):
    """Endereco publico do site, usado no OPML.

    Usa 'site_url' do feeds.yml, se existir; senao, deduz o endereco do
    GitHub Pages a partir das variaveis que o GitHub Actions fornece.
    """
    if config.get("site_url"):
        return config["site_url"].rstrip("/") + "/"
    repo = os.environ.get("GITHUB_REPOSITORY", "")  # ex.: usuario/meus-feeds
    if "/" in repo:
        dono, nome = repo.split("/", 1)
        if nome.lower() == f"{dono.lower()}.github.io":
            return f"https://{dono.lower()}.github.io/"
        return f"https://{dono.lower()}.github.io/{nome}/"
    return ""


def agrupar(gerados):
    """Junta os feeds por grupo, mantendo a ordem em que aparecem no feeds.yml."""
    grupos = {}
    for nome, slug, url, grupo in gerados:
        grupos.setdefault(grupo, []).append((nome, slug, url))
    return grupos


VERSAO_ENDERECO = {"sufixo": ""}   # "?v=N" vindo de versao_feeds no feeds.yml


def escrever_opml(gerados, base):
    """Grava docs/feeds.opml com todos os feeds, uma pasta por grupo."""
    blocos = []
    for grupo, feeds in agrupar(gerados).items():
        linhas = [
            f'      <outline type="rss" text={quoteattr(nome)} title={quoteattr(nome)} '
            f'xmlUrl={quoteattr(base + slug + ".xml" + VERSAO_ENDERECO["sufixo"])} '
            f'htmlUrl={quoteattr(url)}/>'
            for nome, slug, url in feeds
        ]
        blocos.append(
            f"    <outline text={quoteattr(grupo)} title={quoteattr(grupo)}>\n"
            + "\n".join(linhas)
            + "\n    </outline>"
        )
    (SAIDA / "feeds.opml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n<opml version="2.0">\n'
        "  <head><title>Meus feeds</title></head>\n  <body>\n"
        + "\n".join(blocos)
        + "\n  </body>\n</opml>\n",
        encoding="utf-8",
    )

def repo_url():
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    return f"https://github.com/{repo}" if repo else ""


# detalhes por feed para a pagina saude.html (ultima leitura boa, itens, ultimo erro)
SAUDE_DET = {}
SAUDE_PARCIAL = {}        # paginas de um feed com varias fontes que falharam nesta execucao
LEITURA_ORIGEM = {}       # {rotulo: (itens achados, erro)} de cada pagina de feed com varias fontes


def registrar_saude(cfg, slug, problema, saude, avisos, novos_alertas, n=None):
    """Conta execucoes seguidas com problema e gera avisos na hora certa.

    Avisa uma vez quando o feed chega a FALHAS_PARA_ALERTA execucoes seguidas
    com problema, e de novo quando ele volta a funcionar.
    """
    agora = time.time()
    falhas = saude.get(slug, 0)
    det = SAUDE_DET.setdefault(slug, {})
    # v157: na Saude das fontes, a secao do site onde a fonte entra (o "grupo" do feeds.yml e "Oportunidades" para quase todas)
    _sec = {"concursos": "Física", "farmacia": "Farmácia", "oportunidades": "Oportunidades", "acompanhando": "Seguindo",
            "posdocs": "Pós-docs", "artigos": "Artigos"}.get(cfg.get("aba") or "", cfg.get("grupo", "Outros"))
    # v158: feeds que so alimentam outro (concursos-fisica, posdoc-fisica) tambem pela secao certa
    _sec = {"concursos-fisica": "Física", "posdoc-fisica": "Pós-docs"}.get(cfg.get("arquivo") or "", _sec)
    # v158: feed de varias paginas nao aponta so para a primeira (ex.: "Pós-doc em Física" para o feed da SBPMat)
    _n_urls = len(como_lista(cfg.get("urls"))) if not cfg.get("url") else 1
    det.update({"nome": cfg["nome"], "url": endereco_principal(cfg) if _n_urls <= 1 else "",
                "n_paginas": _n_urls, "grupo": _sec,
                "lido": round(agora)})
    if problema:
        det.update({"erro": problema[:200], "erro_q": round(agora)})
    else:
        det["ok"] = round(agora)
        if n is not None:
            det["n"] = n
    det["parciais"] = [str(f)[:160] for f in SAUDE_PARCIAL.get(slug, [])]
    if problema:
        falhas += 1
        saude[slug] = falhas
        if falhas == FALHAS_PARA_ALERTA:
            msg = (f"{cfg['nome']}: {FALHAS_PARA_ALERTA} execuções seguidas sem dados; "
                   f"{problema}.")
            avisos.append({"quando": agora, "titulo": f"Problema: {cfg['nome']}",
                           "descricao": msg + f" Página: {endereco_principal(cfg)}", "link": endereco_principal(cfg)})
            novos_alertas.append(msg)
    else:
        if falhas >= FALHAS_PARA_ALERTA:
            avisos.append({"quando": agora, "titulo": f"Voltou a funcionar: {cfg['nome']}",
                           "descricao": f"{cfg['nome']} voltou a trazer dados normalmente.",
                           "link": endereco_principal(cfg)})
        saude[slug] = 0


# ============================ Diario Oficial da Uniao ============================
# Le o indice publico do DOU (in.gov.br/leiturajornal), que traz embutida no HTML
# a lista de todos os atos da secao do dia, sem precisar de cadastro.

# A leitura do jornal esta migrando para o gov.br; tenta os enderecos conhecidos,
# na ordem, e guarda o primeiro que trouxer a lista de atos.
DOU_INDICES = [
    "https://www.in.gov.br/leiturajornal?data={data}&secao={secao}",
    "https://in.gov.br/leiturajornal?data={data}&secao={secao}",
    "https://imprensanacional.gov.br/leiturajornal?data={data}&secao={secao}",
    "https://www.imprensanacional.gov.br/leiturajornal?data={data}&secao={secao}",
    "https://www.in.gov.br/web/dou/leiturajornal?data={data}&secao={secao}",
]
DOU_ATO = "https://www.in.gov.br/web/dou/-/{url_title}"
# Feriados nacionais fixos (dd-mm): sem edicao normal do DOU.
FERIADOS_FIXOS = {"01-01", "21-04", "01-05", "07-09", "12-10", "02-11", "15-11", "20-11", "25-12"}
DOU_ORGAOS = ["universidade", "instituto federal", "centro federal de educacao tecnologica",
              "colegio pedro ii", "instituto nacional de educacao de surdos",
              "instituto benjamin constant"]
# Expressoes com "fisica" que nao tem nada a ver com a area de Fisica.
DOU_FISICA_FALSA = [
    "educacao fisica", "ed. fisica", "pessoa fisica", "pessoas fisicas", "deficiencia fisica",
    "deficiencias fisicas", "aptidao fisica", "integridade fisica", "condicao fisica",
    "condicoes fisicas", "capacidade fisica", "atividade fisica", "atividades fisicas",
    "presenca fisica", "saude fisica", "avaliacao fisica", "forma fisica", "estrutura fisica",
    "via fisica", "midia fisica", "entrega fisica", "limitacao fisica", "mobilidade fisica",
    "acessibilidade fisica", "agressao fisica", "violencia fisica",
]


def extrair_json_array(html_pagina):
    """Devolve a lista de atos embutida na pagina do DOU, ou None se nao achar.

    Primeiro tenta o formato conhecido (script com "jsonArray"). Se a pagina
    mudou, procura qualquer lista JSON de objetos com "urlTitle", inclusive
    com aspas escapadas (&quot; ou \\").
    """
    sopa = BeautifulSoup(html_pagina, "html.parser")
    for script in sopa.find_all("script"):
        texto = script.string or script.get_text() or ""
        if "jsonArray" not in texto:
            continue
        try:
            dados = json.loads(texto)
            if isinstance(dados, dict) and isinstance(dados.get("jsonArray"), list):
                return dados["jsonArray"]
        except ValueError:
            pass
        inicio = texto.find("[", texto.find('"jsonArray"'))
        try:
            lista, _ = json.JSONDecoder().raw_decode(texto[inicio:])
            if isinstance(lista, list):
                return lista
        except ValueError:
            pass
    # Plano B: procurar listas de atos em qualquer lugar da pagina.
    import html as _html
    candidatos = [_html.unescape(html_pagina)]
    candidatos.append(candidatos[0].replace('\\"', '"'))
    decodificador = json.JSONDecoder()
    for texto in candidatos:
        pos = texto.find('"urlTitle"')
        tentativas = 0
        while pos != -1 and tentativas < 20:
            tentativas += 1
            # volta ate o "[" que abre a lista que contem este ato
            inicio = texto.rfind("[", 0, pos)
            for _ in range(8):
                if inicio == -1:
                    break
                try:
                    lista, _ = decodificador.raw_decode(texto[inicio:])
                    if (isinstance(lista, list) and lista and isinstance(lista[0], dict)
                            and "urlTitle" in lista[0]):
                        return lista
                except ValueError:
                    pass
                inicio = texto.rfind("[", 0, inicio)
            pos = texto.find('"urlTitle"', pos + 10)
    return None


def salvar_amostra_dou(pagina, dia, secao):
    """Guarda a pagina do DOU que nao foi entendida, para diagnostico."""
    try:
        destino = SAIDA / "diagnostico"
        destino.mkdir(exist_ok=True)
        (destino / f"dou-{secao}-{dia}.html").write_text(pagina[:600000], encoding="utf-8")
    except Exception:
        pass


def orgao_do_ato(hierarquia):
    partes = [p.strip() for p in (hierarquia or "").split("/") if p.strip()]
    for parte in partes:
        if any(k in sem_acento(parte) for k in DOU_ORGAOS):
            return parte
    return partes[-1] if partes else ""


def trecho_fisica(texto_original):
    """Procura um trecho sobre a area de Fisica que aceite licenciatura.

    Para cada mencao a "Fisica" (fora de expressoes como "pessoa fisica"),
    olha 300 caracteres antes e depois. O trecho vale se citar licenciatura
    ou se nao citar bacharelado. Devolve (trecho, cita_licenciatura) ou None.
    """
    original = unicodedata.normalize("NFC", limpar(texto_original))
    norm = sem_acento(original)
    alinhado = len(norm) == len(original)
    t = norm
    for falsa in DOU_FISICA_FALSA:
        t = t.replace(falsa, " " * len(falsa))
    for m in re.finditer(r"\bfisica\b", t):
        janela = t[max(0, m.start() - 300): m.end() + 300]
        cita_lic = "licenciatura" in janela
        if cita_lic or "bachar" not in janela:
            ini, fim = max(0, m.start() - 160), m.end() + 160
            base = original if alinhado else norm
            return "..." + base[ini:fim].strip() + "...", cita_lic
    return None


def avaliar_ato(ato, dou):
    """Aplica os filtros a um ato do indice; devolve o item do feed ou None."""
    url_title = ato.get("urlTitle")
    if not url_title or url_title in dou["vistos"]:
        return None
    previa = sem_acento(" ".join(str(ato.get(k, "")) for k in
                                 ("title", "titulo", "subTitulo", "content", "artType")))
    if not any(k in sem_acento(ato.get("hierarchyStr", "")) for k in DOU_ORGAOS):
        dou["vistos"][url_title] = time.time()
        return None
    if "edital" not in sem_acento(ato.get("artType", "")) and not any(
            k in previa for k in ("concurso", "seletivo", "professor", "magisterio", "docente")):
        dou["vistos"][url_title] = time.time()
        return None

    # Candidato: abre o texto completo do ato.
    link = DOU_ATO.format(url_title=url_title)
    time.sleep(1)
    resp = requests.get(link, headers=CABECALHOS, timeout=40)
    resp.raise_for_status()   # erro: o ato nao e marcado como visto e volta na proxima execucao
    resp.encoding = resp.apparent_encoding or resp.encoding
    sopa = BeautifulSoup(resp.text, "html.parser")
    for lixo in sopa(["script", "style", "noscript"]):
        lixo.decompose()
    corpo = sopa.select_one(".texto-dou") or sopa.select_one("article") or sopa
    texto = corpo.get_text(" ")
    dou["vistos"][url_title] = time.time()

    t = sem_acento(texto)
    if not any(k in t for k in ("concurso", "processo seletivo", "selecao publica")):
        return None
    if not any(k in t for k in ("professor", "magisterio", "docente")):
        return None
    achado = trecho_fisica(texto)
    if achado is None:
        return None
    trecho, cita_lic = achado
    formacao = ("Cita licenciatura." if cita_lic
                else "Não exige bacharelado no trecho sobre Física.")
    orgao = orgao_do_ato(ato.get("hierarchyStr"))
    titulo = limpar(ato.get("title") or ato.get("titulo") or "Ato do DOU")
    return {
        "titulo": f"{titulo} - {orgao}" if orgao else titulo,
        "link": link,
        "descricao": f"{orgao}. {formacao} Trecho: {trecho}",
        "data": data_no_texto(str(ato.get("pubDate", ""))) or time.time(),
        **({} if data_no_texto(str(ato.get("pubDate", ""))) else {"_data_falsa": True}),
    }


def diagnostico_dou(html_pagina):
    """Resumo do que veio na pagina do DOU, para o log."""
    titulo = re.search(r"<title[^>]*>(.*?)</title>", html_pagina or "", re.S | re.I)
    return (f"{len(html_pagina or '')} caracteres, título {limpar(titulo.group(1))[:80]!r}"
            if titulo else f"{len(html_pagina or '')} caracteres, sem título")


# Endereco que funcionou nesta execucao e os que falharam (nao sao tentados de novo).
DOU_ENDERECO = {"indice": None, "falhos": set()}


def baixar_indice_dou(dia, secao):
    """Tenta os enderecos do indice; devolve (atos, pagina, descricao do caminho)."""
    ordem = ([DOU_ENDERECO["indice"]] if DOU_ENDERECO["indice"] is not None else []) + \
        [i for i in range(len(DOU_INDICES)) if i != DOU_ENDERECO["indice"]]
    tentados, pagina_ultima = [], ""
    for i in ordem:
        if i in DOU_ENDERECO["falhos"]:
            continue          # ja falhou nesta execucao: nao perde tempo de novo
        url = DOU_INDICES[i].format(data=dia, secao=secao)
        try:
            resp = requests.get(url, headers=CABECALHOS, timeout=20)
        except Exception as exc:
            tentados.append(f"{url} -> erro {str(exc)[:80]}")
            DOU_ENDERECO["falhos"].add(i)
            continue
        final = getattr(resp, "url", url)
        caminho = url if final == url else f"{url} -> {final}"
        if getattr(resp, "status_code", 200) >= 400:
            tentados.append(f"{caminho} (HTTP {resp.status_code})")
            DOU_ENDERECO["falhos"].add(i)
            continue
        atos = extrair_json_array(resp.text)
        if atos is not None:
            if DOU_ENDERECO["indice"] != i:
                print(f"[DOU] usando o endereço {DOU_INDICES[i].split('?')[0]}")
            DOU_ENDERECO["indice"] = i
            return atos, resp.text, caminho
        tentados.append(caminho)
        DOU_ENDERECO["falhos"].add(i)
        pagina_ultima = resp.text
        time.sleep(1)
    if not tentados:
        tentados = ["todos os endereços já tinham falhado nesta execução"]
    return None, pagina_ultima, "\n      " + "\n      ".join(tentados)


def processar_dou(cfg, estado):
    """Le as edicoes recentes da Secao 3 e devolve (itens, problema)."""
    dou = estado.setdefault("_dou", {"datas": [], "vistos": {}, "itens": []})
    contagem = dou.setdefault("contagem", {})
    # Dias uteis marcados como lidos sem nenhum ato (defeito da versao anterior): reler.
    for dia in list(dou["datas"]):
        d = datetime.datetime.strptime(dia, "%d-%m-%Y")
        if d.weekday() < 5 and dia[:5] not in FERIADOS_FIXOS and contagem.get(dia, 0) == 0:
            dou["datas"].remove(dia)
    agora = datetime.datetime.now(FUSO_BRASILIA)
    problema = None
    for atras in range(3, -1, -1):           # hoje e os 3 dias anteriores, se faltarem
        data_dia = agora - datetime.timedelta(days=atras)
        dia = data_dia.strftime("%d-%m-%Y")
        dia_util = data_dia.weekday() < 5 and dia[:5] not in FERIADOS_FIXOS
        if dia in dou["datas"] or (atras == 0 and agora.hour < 7):
            continue
        total, completo = 0, True
        # Normal: "do3" (nome atual) e "dou3" (nome antigo), se o primeiro vier vazio.
        # Extra: "do3e", so lida no dia seguinte, porque sai ao longo do dia.
        grupos = [["do3", "dou3"]] + ([] if atras == 0 else [["do3e"]])
        for nomes in grupos:
            for secao in nomes:
                atos, pagina, url = baixar_indice_dou(dia, secao)
                if atos:
                    break
                if dia_util and secao in ("do3", "dou3"):
                    print(f"[DOU] {dia} {secao}: {'lista vazia' if atos == [] else 'sem lista de atos'}"
                          f" em {url} ({diagnostico_dou(pagina)}); cópia em docs/diagnostico/")
                    salvar_amostra_dou(pagina, dia, secao)
                time.sleep(2)
            if not atos:
                continue
            total += len(atos)
            for ato in atos:
                try:
                    item = avaliar_ato(ato, dou)
                except Exception as exc:
                    print(f"[AVISO] DOU: não consegui abrir um ato ({exc}); tento de novo depois")
                    completo = False
                    continue
                if item:
                    dou["itens"].append(item)
                    print(f"[DOU] {item['titulo']}")
            time.sleep(2)
        contagem[dia] = total
        if dia_util and total == 0:
            if atras > 0:   # hoje pode ainda nao ter saido; dia util passado sem atos e suspeito
                problema = "o DOU veio sem nenhum ato num dia útil (a página pode ter mudado)"
            completo = False
        if completo:
            dou["datas"].append(dia)
        print(f"[DOU] {dia}: {total} atos lidos")
    dou["datas"] = dou["datas"][-20:]
    for dia in list(contagem):
        if dia not in dou["datas"] and len(contagem) > 30:
            del contagem[dia]
    limite = time.time() - 60 * 86400
    dou["itens"] = [i for i in dou["itens"] if i["data"] > limite]
    dou["vistos"] = {k: v for k, v in dou["vistos"].items() if v > time.time() - 10 * 86400}
    itens = sorted(dou["itens"], key=lambda i: i["data"], reverse=True)
    return [dict(i) for i in itens], problema


MAX_ITENS_COMBINADO = 120   # teto de itens de um feed que junta varias paginas


_ULTIMO_ACESSO = {}
_TRAVAS_SITE = {}
_TRAVA_GERAL = __import__("threading").Lock()
INTERVALO_MESMO_SITE = 1.0   # segundos entre pedidos ao MESMO site


def esperar_vez(url):
    """Espera INTERVALO_MESMO_SITE entre pedidos ao mesmo site; sites diferentes
    nao esperam uns pelos outros (as paginas de um feed sao baixadas em paralelo)."""
    from urllib.parse import urlsplit
    host = urlsplit(url).netloc.lower().removeprefix("www.")
    with _TRAVA_GERAL:
        trava = _TRAVAS_SITE.setdefault(host, __import__("threading").Lock())
    with trava:
        intervalo = SITES_LENTOS.get(host, INTERVALO_MESMO_SITE)
        falta = intervalo - (time.time() - _ULTIMO_ACESSO.get(host, 0))
        if falta > 0:
            time.sleep(falta)
        _ULTIMO_ACESSO[host] = time.time()


_RESPOSTAS = {}   # paginas de listagem ja baixadas nesta execucao (feeds que dividem fontes)


SITES_SO_LEITOR_RSS = ("substack.com", "conectaprofessores.com")   # v170: Conecta recusa (403) o servidor do GitHub   # v156: so respondem a leitor de RSS (nao a "navegador" falso)
# v156: sites que falham muito a partir do GitHub (bloqueio de servidor de fora do Brasil, Cloudflare,
# limite de pedidos). Nesses, uma segunda tentativa com mais paciencia e, se tudo falhar, a ultima
# leitura boa (ate 30 dias) segue no site.
SITES_INSTAVEIS = ("substack.com", "uema.br", "uepb.edu.br", "sbfisica.org.br", "fade.org.br",
                   "serrapilheira.org", "fapesq.rpp.br", "ufape.edu.br", "upe.br", "urca.br", "uern.br", "uespi.br", "uece.br",
                   "fapema.br", "fapeal.br", "ba.gov.br", "fapitec.se.gov.br")


class _RespostaFeita:
    """Resposta montada aqui (RSS refeito a partir do espelho rss2json), com o que o resto do codigo usa."""
    def __init__(self, url, conteudo):
        self.url, self.content, self.status_code, self.headers = url, conteudo, 200, {}
        self.text, self.encoding, self.apparent_encoding = conteudo.decode("utf-8"), "utf-8", "utf-8"

    def raise_for_status(self):
        return None

    def json(self):
        return json.loads(self.text)


def _espelho_rss2json(url):
    """v156: o feed do Substack lido pelo servico gratuito rss2json (sem conta), quando o Substack
    recusa o servidor do GitHub. Devolve um RSS simples com os mesmos titulos, links, datas e textos."""
    from urllib.parse import quote
    from xml.sax.saxutils import escape as esc_xml
    r = resumir.baixar("https://api.rss2json.com/v1/api.json?rss_url=" + quote(url, safe=""),
                       headers={"User-Agent": CABECALHOS["User-Agent"]}, timeout=(10, 40))
    r.raise_for_status()
    dados = r.json()
    if dados.get("status") != "ok":
        raise RuntimeError(f"espelho rss2json: {str(dados.get('message') or dados.get('status'))[:80]}")
    partes = ["<?xml version='1.0' encoding='UTF-8'?><rss version='2.0'><channel>",
              f"<title>{esc_xml((dados.get('feed') or {}).get('title') or '')}</title><link>{esc_xml(url)}</link>"]
    for it in dados.get("items") or []:
        try:
            quando = email.utils.format_datetime(datetime.datetime.strptime(
                it.get("pubDate") or "", "%Y-%m-%d %H:%M:%S").replace(tzinfo=datetime.timezone.utc))
        except ValueError:
            quando = ""
        partes.append(f"<item><title>{esc_xml(it.get('title') or '')}</title><link>{esc_xml(it.get('link') or '')}</link>"
                      f"<guid>{esc_xml(it.get('guid') or it.get('link') or '')}</guid><pubDate>{quando}</pubDate>"
                      f"<description>{esc_xml(it.get('description') or it.get('content') or '')}</description></item>")
    partes.append("</channel></rss>")
    print(f"[AVISO] {url[:60]}: o site recusou; li pelo espelho rss2json ({len(dados.get('items') or [])} itens)")
    return _RespostaFeita(url, "".join(partes).encode("utf-8"))


def _host_de(url):
    from urllib.parse import urlsplit
    return (urlsplit(url).hostname or "").lower()


SITES_LENTOS = {"fade.org.br": 12.0}   # v157: 6 s ainda dava 429 de vez em quando   # respondem 429 a pedidos seguidos: mais calma
_ERROS_DOWNLOAD = {}   # falha de rede ja vista nesta execucao (nao tenta de novo)
SITES_AO_MESMO_TEMPO = 10


def baixar_uma_vez(url, aceita_304=False):
    """Baixa a listagem uma vez por execucao: os dois feeds de artigos e o de
    pos-doc usam as mesmas paginas de outros feeds.
    v137: a pagina pode vir como 304 (nada mudou desde a ultima rodada, ver condicional.py);
    so ler_paginas sabe usar os itens guardados, os outros recebem a pagina inteira."""
    if url in _ERROS_DOWNLOAD:
        raise _ERROS_DOWNLOAD[url]
    if url in _RESPOSTAS:
        resp = _RESPOSTAS[url]
    else:
        esperar_vez(url)
        try:
            resp = baixar_listagem(url)
        except Exception as exc:
            _ERROS_DOWNLOAD[url] = exc
            raise
        _RESPOSTAS[url] = resp
    if resp.status_code == 304 and not aceita_304:
        esperar_vez(url)
        resp = _RESPOSTAS[url] = baixar_listagem(url, condicional_ok=False)
    resp.raise_for_status()
    return resp


def baixar_tudo_antes(feeds):
    """Baixa de uma vez as paginas de listagem de TODOS os feeds desta rodada,
    SITES_AO_MESMO_TEMPO por vez (o mesmo site continua com intervalo entre
    pedidos). Depois, cada feed so le o que ja esta na memoria."""
    from concurrent.futures import ThreadPoolExecutor
    enderecos = []
    assinaturas = {}                     # v137: configuracoes que leem cada pagina (pedido condicional)
    pci_ok = bool(PCI["cliente"]) and PCI["cliente"].ok is not False
    for cfg in feeds:
        for e in como_lista(cfg.get("urls")) or [cfg.get("url")]:
            if isinstance(e, dict) and (e.get("pci") or e.get("so_sem_pci")) and pci_ok:
                continue                 # vem do servico oficial do PCI; a pagina so e reserva
            url = e["url"] if isinstance(e, dict) else e
            if url and url not in enderecos:
                enderecos.append(url)
            if url:
                assinaturas.setdefault(url, set()).add(assinatura_pagina(cfg, e))
    for url, ass in assinaturas.items():
        condicional.marcar(url, ass)
    # o mesmo site espera entre um pedido e outro: intercala os sites para os
    # 10 processos nao ficarem parados na fila de um site so
    from urllib.parse import urlsplit
    por_site = {}
    for url in enderecos:
        por_site.setdefault(urlsplit(url).netloc, []).append(url)
    ordem = [u for grupo in zip(*[l + [None] * (max(map(len, por_site.values())) - len(l))
                                  for l in por_site.values()]) for u in grupo if u]
    inicio = time.time()

    def tentar(url):
        try:
            baixar_uma_vez(url, aceita_304=True)   # 304: os feeds usam os itens guardados (v137)
        except Exception:
            pass                    # o erro aparece depois, no feed dono da pagina
    with ThreadPoolExecutor(max_workers=SITES_AO_MESMO_TEMPO) as pool:
        list(pool.map(tentar, ordem))
    print(f"[DOWNLOAD] {len(ordem)} páginas de {len(por_site)} sites em {time.time() - inicio:.0f} s "
          f"({SITES_AO_MESMO_TEMPO} ao mesmo tempo)")


def chave_edital(it):
    """(instituicao, numero, ano) do edital, para achar o mesmo edital vindo de
    fontes diferentes (ex.: DOU e pagina da propria universidade). None se nao
    der para saber com seguranca."""
    titulo = sem_acento(re.sub(r"^\[[^\]]*\]\s*", "", it.get("titulo", "")))
    origem = sem_acento(it.get("_inst", ""))
    if origem:
        inst = origem                                  # rotulo da pagina oficial
    else:
        m = re.match(r"\s*([a-z0-9\-]{2,15})\s*\u00b7", titulo)   # "ufc · universidade..."
        if not m:
            return None
        inst = m.group(1)
    m = re.search(r"edital\s*(?:n[o\u00ba\u00b0.]*\s*)?(\d{1,4})\s*(?:/|,? de [^/]{0,40}?)\s*(20\d\d)", titulo)
    if not m:
        return None
    return f"{inst}|{int(m.group(1))}|{m.group(2)}"


def baixar_listagem(url, condicional_ok=True):
    """Baixa a pagina de listagem.
    - desiste em 10 s se o site nem responde (sites que bloqueiam acesso de
      fora do Brasil travavam 40 s cada);
    - se o site pedir calma (HTTP 429, comum no Google Noticias), espera 30 s
      e tenta uma segunda vez;
    - v137: se a pagina mandou ETag/Last-Modified da ultima vez, pergunta se mudou (304 = nao mudou)."""
    cab = condicional.cabecalhos(url, CABECALHOS) if condicional_ok else dict(CABECALHOS)
    if _host_de(url).endswith(SITES_SO_LEITOR_RSS):
        # v156: o Substack devolve 403 a quem diz ser o Chrome sem ser (servidor do GitHub); a leitores
        # de RSS ele responde. Tentativa: se der 403 de novo, o aviso continua na pagina Saude.
        cab.update({"User-Agent": "Mozilla/5.0 (compatible; meus-feeds RSS reader; +https://github.com/)",
                    "Accept": "application/rss+xml, application/xml;q=0.9, */*;q=0.5"})
    instavel = _host_de(url).endswith(SITES_INSTAVEIS)
    try:
        resp = resumir.baixar(url, headers=cab, timeout=(10, 40))
    except requests.exceptions.RequestException:
        if not instavel:
            raise
        # v156: site instavel que nao respondeu: espera e tenta de novo, com mais paciencia
        print(f"[AVISO] {url[:70]}... não respondeu; nova tentativa em 20 s")
        time.sleep(20)
        try:
            resp = resumir.baixar(url, headers=cab, timeout=(30, 60))
        except requests.exceptions.RequestException:
            if _host_de(url).endswith(SITES_SO_LEITOR_RSS):
                return _espelho_rss2json(url)
            raise
    if resp.status_code in (403, 429, 503) and _host_de(url).endswith(SITES_SO_LEITOR_RSS):
        return _espelho_rss2json(url)        # v156: Substack recusou o servidor do GitHub
    if resp.status_code == 429:
        ra = str(resp.headers.get("Retry-After") or "").strip()
        espera = min(int(ra), 90) if ra.isdigit() and int(ra) > 30 else 30   # v157: respeita o Retry-After do site
        print(f"[AVISO] {url[:70]}... pediu para esperar (429); nova tentativa em {espera} s")
        time.sleep(espera)
        resp = resumir.baixar(url, headers=cab, timeout=(10, 40))
    condicional.anotar(url, resp)
    return resp


def assinatura_pagina(cfg, entrada):
    """Identifica a configuracao com que uma pagina e lida (mudou o feeds.yml, os itens guardados nao valem)."""
    ajustes = dict(entrada) if isinstance(entrada, dict) else {"url": entrada}
    ajustes.pop("rotulo", None) or ajustes.pop("nome", None)
    return assinatura_cfg(dict(cfg, **ajustes))


def _local(tag):
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def _filhos(el, nome):
    return [f for f in el if _local(f.tag) == nome]


def _texto_filho(el, *nomes):
    for nome in nomes:
        for f in _filhos(el, nome):
            txt = "".join(f.itertext()).strip()
            if txt:
                return txt
    return ""


def _data_rss(el):
    import email.utils
    for nome in ("pubDate", "date", "published", "updated", "issued"):
        txt = _texto_filho(el, nome)
        if not txt:
            continue
        try:
            return email.utils.parsedate_to_datetime(txt).timestamp()
        except Exception:
            pass
        try:
            return datetime.datetime.fromisoformat(txt.replace("Z", "+00:00")).timestamp()
        except Exception:
            pass
    return None


SECAO_OPORT = re.compile(r"oportunidade|bolsa|edita|chamada|vaga", re.I)
TIPO_OPORT = [("pós-doc", r"pos-?doc|pos doutorado|pos-doutorado"), ("escola", r"\b(escola|school|curso de verao|summer)\b"),
              ("bolsa", r"\bbolsas?\b"), ("concurso", r"\bconcurso"),
              ("chamada", r"\b(chamada|edital|call)\b"), ("evento", r"\b(workshop|congresso|simposio|conferencia|evento)\b")]


def oportunidades_do_post(html, link_post, data):
    """Acha no post a secao de oportunidades (titulo h2/h3/h4 com "oportunidade",
    "bolsa"...) e devolve um item por <li> dela: titulo (tipo + 1a frase), link do
    proprio item (ou do post) e o texto todo como descricao (de onde sai o prazo)."""
    sopa = BeautifulSoup(html or "", "html.parser")
    itens = []
    for cab in sopa.find_all(["h1", "h2", "h3", "h4"]):
        if not SECAO_OPORT.search(sem_acento(cab.get_text(" "))):
            continue
        for irmao in cab.find_next_siblings():
            if irmao.name in ("h1", "h2", "h3", "h4"):
                break
            if irmao.name not in ("ul", "ol"):
                continue
            for n, li in enumerate(irmao.find_all("li", recursive=False)):
                texto = legivel.texto(limpar(li.get_text(" ")))
                if len(texto) < 15:
                    continue
                a = li.find("a", href=True)
                href = (a["href"] if a and a["href"].startswith("http") else "") or link_post
                frase = re.split(r"(?<=[.!?;:])\s", texto, maxsplit=1)[0]
                if len(frase) > 160:
                    frase = frase[:160].rsplit(" ", 1)[0] + "…"
                tipo = next((t for t, rx in TIPO_OPORT if re.search(rx, sem_acento(texto), re.I)), "")
                titulo = f"{tipo.capitalize()}: {frase}" if tipo and not sem_acento(frase).lower().startswith(sem_acento(tipo).lower()) else frase
                if href == link_post:
                    href = f"{link_post}#oportunidade-{len(itens) + 1}"
                itens.append({"titulo": titulo, "link": href, "descricao": texto[:600], "data": data,
                              "_tipo_oport": tipo})
    return itens


def itens_de_rss(conteudo, cfg):
    """Le um feed RSS 2.0, RSS 1.0 (RDF: Nature, APS, arXiv) ou Atom e aplica os
    filtros. Com "artigos: true", monta titulo, autores e abstract."""
    import xml.etree.ElementTree as ET
    try:
        raiz = ET.fromstring(conteudo)
    except ET.ParseError:
        # feed com "&" solto ou caractere de controle (ex.: SBF): conserta e tenta de novo
        texto = conteudo.decode("utf-8", "replace") if isinstance(conteudo, bytes) else conteudo
        texto = re.sub(r"&(?!(?:[a-zA-Z][a-zA-Z0-9]{1,31}|#[0-9]{1,7}|#x[0-9a-fA-F]{1,6});)", "&amp;", texto)
        texto = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", " ", texto)
        raiz = ET.fromstring(texto.encode("utf-8"))
    itens = []
    for el in raiz.iter():
        if _local(el.tag) not in ("item", "entry"):
            continue
        titulo = legivel.texto(limpar(BeautifulSoup(legivel.indices_html(_texto_filho(el, "title")), "html.parser").get_text(" ")))  # v157: SiO<sub>2</sub> -> SiO₂
        link = _texto_filho(el, "link")
        # v158: Google Noticias poe " - Nome do jornal" no fim do titulo (ex.: " - Paraíba dia a dia")
        if "news.google." in (cfg.get("url") or "") or "news.google." in (link or ""):
            fonte_gn = _texto_filho(el, "source")
            if fonte_gn and titulo.endswith(" - " + fonte_gn.strip()):
                titulo = titulo[: -len(" - " + fonte_gn.strip())].rstrip()
            else:
                titulo = re.sub(r"\s+[-–]\s+[^-–]{2,60}$", "", titulo)
        if not link:
            for f in _filhos(el, "link"):
                if f.get("href") and f.get("rel", "alternate") == "alternate":
                    link = f.get("href")
                    break
        if not link:
            link = (el.get("{http://www.w3.org/1999/02/22-rdf-syntax-ns#}about") or "").strip()
        bruto = _texto_filho(el, "description", "summary", "encoded", "content")
        descricao = limpar(BeautifulSoup(bruto, "html.parser").get_text(" "))
        if not titulo or not link:
            continue
        if cfg.get("secao_oportunidades"):
            # v149: boletim (ex.: Substack do INCT NeuroComp): cada item da secao
            # "Bolsas e oportunidades" do post vira um item proprio
            for item in oportunidades_do_post(_texto_filho(el, "encoded", "content", "description"),
                                               link.strip(), _data_rss(el)):
                if passa_filtros(f"{item['titulo']} {item['descricao']}", cfg):
                    itens.append(item)
            continue
        if cfg.get("artigos"):
            item = artigo_de_rss(el, titulo, link.strip(), bruto, cfg)
            if item:
                itens.append(item)
            continue
        categorias = [limpar("".join(c.itertext())) for c in _filhos(el, "category")]
        # "excluir_categorias": ex.: "Finalizados" no feed da FADE
        if any(sem_acento(c) == sem_acento(x) for c in categorias for x in como_lista(cfg.get("excluir_categorias"))):
            continue
        # "filtrar_no_texto": os filtros olham titulo + categorias + resumo, nao so o titulo
        alvo = (f"{titulo} {' '.join(categorias)} {descricao}" if cfg.get("filtrar_no_texto")
                else f"{titulo} {' '.join(categorias)}" if cfg.get("filtrar_com_categorias") else titulo)
        if not passa_filtros(alvo, cfg):
            continue
        # v159: "titulo_regex" valia so para pagina HTML; no RSS (Google Noticias da FAPESQ) passava tudo
        if cfg.get("titulo_regex") and not re.search(cfg["titulo_regex"], sem_acento(titulo).lower()):
            continue
        if any(sem_acento(p) in sem_acento(titulo) for p in como_lista(cfg.get("titulo_nao_contem"))):
            continue
        itens.append({"titulo": titulo, "link": link.strip(), "descricao": descricao[:300],
                      "data": _data_rss(el), **({"_gn": True} if "news.google." in (cfg.get("url") or "") + (link or "") else {})})
    return itens[:cfg.get("max_por_pagina", MAX_ITENS)]


# Restos que as revistas poem no texto do RSS e nao sao o abstract.
_LIXO_ABSTRACT = [
    r"^.*?Published online:?\s*[\d\w ,]+;\s*doi:\s*\S+\s*",           # Nature
    r"^\s*Author\(s\):.*?(?=[A-Z][a-z]+ [a-z]+ [a-z]+)",                 # APS: "Author(s): ..."
    r"\[[^\]]*(?:Phys\.|Rev\.)[^\]]*\]\s*Published.*$",                  # APS: "[Phys. Rev. B ...] Published ..."
    r"^\s*arXiv:\S+\s+Announce Type:\s*\w+(?:-\w+)?\s*Abstract:\s*",      # arXiv
    r"^\s*Publication date:.*?(?:Author\(s\):[^.]*\.?)?\s*",              # Elsevier
]


def _norm_tema(texto):
    return " " + re.sub(r"[\s\-\u2010-\u2015/]+", " ", sem_acento(texto)) + " "


def _tem_tema(texto_n, termos):
    for termo in termos:
        t = _norm_tema(termo).strip()
        # inicio de palavra; termos curtos (FMR, GMI, YIG) tambem pedem fim de palavra
        fim = r"(?![a-z0-9])" if len(t) <= 4 else ""
        if re.search(r"(?<![a-z0-9])" + re.escape(t) + fim, texto_n):
            return True
    return False


def _arxiv_velho(link, meses_max=2):
    """arXiv com numero de mais de 2 meses atras (2607.x em dezembro): versao nova de artigo antigo."""
    m = re.search(r"arxiv\.org/(?:abs|pdf)/(\d{2})(\d{2})\.\d+", link or "")
    if not m:
        return False
    hoje = datetime.datetime.utcnow()
    return (hoje.year % 100 - int(m.group(1))) * 12 + hoje.month - int(m.group(2)) > meses_max


def artigo_de_rss(el, titulo, link, bruto, cfg):
    """Item de revista: so entra se o titulo ou o abstract tocar nos temas."""
    # v159: o arXiv repete no RSS as versoes revistas de artigos antigos ("Announce Type: replace");
    # um artigo de julho nao e novidade de hoje. So entram os anuncios novos e de ate 2 meses.
    if re.search(r"Announce Type:\s*replace", bruto or "", flags=re.I):
        return None
    if _arxiv_velho(link):
        return None
    autores = [limpar("".join(f.itertext())) for f in _filhos(el, "creator")]
    for a in _filhos(el, "author"):
        nome = _texto_filho(a, "name") or "".join(a.itertext())
        if limpar(nome) and "@" not in nome:
            autores.append(limpar(nome))
    # APS e Elsevier poem "Author(s): Fulano, Beltrano<br/>abstract" no texto
    m = re.search(r"Author\(s\):\s*(.*?)\s*<br\s*/?>", bruto or "", flags=re.I | re.S)
    if m:
        if not autores:
            autores = [limpar(BeautifulSoup(m.group(1), "html.parser").get_text(" "))]
        bruto = (bruto[:m.start()] + " " + bruto[m.end():])
    palavras = [limpar("".join(f.itertext())) for nome in ("category", "subject", "keyword")
                for f in _filhos(el, nome)]
    PALAVRAS_DO_FEED[link] = [p for p in palavras if 2 < len(p) < 80][:15]
    abstract = limpar(BeautifulSoup(bruto or "", "html.parser").get_text(" "))
    for padrao in _LIXO_ABSTRACT:
        abstract = re.sub(padrao, "", abstract, flags=re.S).strip()
    if len(autores) == 1 and ("," in autores[0] or " and " in autores[0]):
        autores = [x.strip() for x in re.split(r",\s*(?:and\s+)?|\s+and\s+", autores[0]) if x.strip()]
    return _montar_artigo(titulo, link, autores, abstract, _data_rss(el), cfg)


def _achados(texto, termos):
    return [t for t in termos if _tem_tema(texto, [t])]




# todo artigo lido das revistas nesta execucao, antes de qualquer filtro (para "Temas mais recorrentes")
ARTIGOS_PUXADOS = []
PALAVRAS_DO_FEED = {}   # palavras-chave que a revista manda no proprio RSS (category, dc:subject)
# autores cujos artigos sempre entram, com destaque (lista em criterios.yml)
SEGUIDOS = {"obj": ajustes.Seguidos([])}
PONTOS_GRUPO_SEGUIDO = 12


def _montar_artigo(titulo, link, autores, abstract, data, cfg):
    """Item de revista com a pontuacao de afinidade com os seus temas.

    Pontos: tema central ("temas_fortes") 10, combinacao ("temas_juntos") 8,
    tema geral ("temas") 3; cada termo conta uma vez e vale o dobro se estiver
    no titulo. Revistas de maior alcance ganham um pouco ("revista_bonus")."""
    titulo, abstract = legivel.texto(titulo), legivel.texto(abstract)   # v149: sem &deg; nem LaTeX cru
    ARTIGOS_PUXADOS.append({"link": link, "titulo": titulo, "descricao": (abstract or "")[:1500],
                            "palavras": PALAVRAS_DO_FEED.pop(link, []),
                            "revista": cfg.get("rotulo") or cfg.get("revista") or "", "estrelas": 1, "pontos": 0})
    t_tit = _norm_tema(titulo)
    texto = _norm_tema(titulo + " " + abstract)
    seguidos = SEGUIDOS["obj"].quem(autores) if SEGUIDOS["obj"] else []
    if not seguidos and _tem_tema(texto, como_lista(cfg.get("nao_temas"))):
        return None
    pontos, temas_vistos = 0, []
    for lista, peso in ((como_lista(cfg.get("temas_fortes")), 10), (como_lista(cfg.get("temas")), 3)):
        for termo in _achados(texto, lista):
            pontos += peso * (2 if _tem_tema(t_tit, [termo]) else 1)
            temas_vistos.append(termo)
    for grupo in como_lista(cfg.get("temas_juntos")):
        if all(_tem_tema(texto, [t]) for t in grupo):
            pontos += 8 * (2 if all(_tem_tema(t_tit, [t]) for t in grupo) else 1)
            temas_vistos.append(" + ".join(grupo))
    if seguidos:                          # grupo seguido: entra sempre, com bonus
        pontos += PONTOS_GRUPO_SEGUIDO
        temas_vistos.insert(0, "grupo seguido")
    if not temas_vistos:
        return None                       # nao toca em nenhum tema seu
    pontos += cfg.get("revista_bonus", 0)
    ARTIGOS_PUXADOS[-1].update(pontos=pontos,     # estrelas tambem para as listas "da semana" de cada tema
                               estrelas=next(n for limite, n, _ in FAIXAS_ARTIGOS if pontos >= limite))
    lista_aut = legivel.texto(", ".join(autores[:12])) + (f" e mais {len(autores) - 12}" if len(autores) > 12 else "")
    partes = []
    if lista_aut:
        partes.append(f"<p><b>Autores:</b> {escape(lista_aut)}</p>")
    if abstract:
        partes.append(f"<p>{escape(cortar_texto(abstract, 8000))}</p>")   # v149: resumo inteiro
    else:
        partes.append("<p><i>A revista não divulga o abstract fora do site; abra o link.</i></p>")
    revista = cfg.get("revista") or ""
    if revista:
        partes.append(f"<p><i>{escape(revista)}</i></p>")
    return {"titulo": titulo, "link": link, "descricao": cortar_texto(abstract, 300),
            "descricao_html": "\n".join(partes), "data": data,
            "_pontos": pontos, "_temas": temas_vistos[:6], "_temas_todos": temas_vistos,
            "_seguido": bool(seguidos)}


# ------------------------------------------------- ranking de concursos

# (pontos minimos, estrelas, nome); a primeira faixa que couber vale
FAIXAS_AFINIDADE = [(22, 5, "alta"), (15, 4, "boa"), (9, 3, "média"),
                    (4, 2, "baixa"), (float("-inf"), 1, "muito baixa")]


SITE = {"base": "", "entradas": []}    # endereco do site e itens das abas (preenchidos no main)


def _aba_do_item(cfg, it):
    """Aba do site (concursos, editais, posdocs) e etiqueta do item."""
    fonte = it.get("_fonte")
    aba = (cfg.get("aba_por_fonte") or {}).get(fonte) or cfg.get("aba", "concursos")
    titulo_n = _norm_tema(it.get("_titulo_base") or it.get("titulo") or "")
    for outra, termos in (cfg.get("aba_se_tiver") or {}).items():
        if _tem_tema(titulo_n, como_lista(termos)):
            aba = outra
            break
    etiqueta = (cfg.get("etiqueta_por_fonte") or {}).get(fonte) or cfg.get("etiqueta") or cfg["nome"]
    # "etiqueta_se_tiver": tipo do item pelo titulo (a primeira regra que casar vale)
    for outra, termos in (cfg.get("etiqueta_se_tiver") or {}).items():
        if _tem_tema(titulo_n, como_lista(termos)):
            etiqueta = outra
            break
    # "etiqueta_da_origem": o filtro e o nome da pagina de onde veio (ex.: cada concurso acompanhado)
    if cfg.get("etiqueta_da_origem"):
        m = re.match(r"^\[([^\]]{1,60})\]", it.get("_titulo_base") or it.get("titulo") or "")
        etiqueta = it.get("_origem") or (m.group(1) if m else etiqueta)
    aba = (cfg.get("aba_por_etiqueta") or {}).get(etiqueta) or aba
    return aba, etiqueta


def assinatura_cfg(cfg):
    return hashlib.sha1(json.dumps([VERSAO_LEITURA, cfg], sort_keys=True, ensure_ascii=False,
                                   default=str).encode()).hexdigest()[:10]


def noticia_velha(it, dias=None):
    """v159: item do Google Noticias publicado ha mais de NOTICIA_DIAS_MAX dias.
    Com "dias_max" dado na fonte, vale para qualquer RSS com data (ex.: FAPEMA, FAPEAL)."""
    if not dias and "news.google." not in (it.get("link") or ""):
        return False
    data = it.get("data") or it.get("publicado")
    return bool(data) and time.time() - data > (dias or NOTICIA_DIAS_MAX) * 86400


def pode_pular(cfg, slug, estado):
    """Rodada manual (botao "Run workflow") nao rele um feed lido ha menos de
    HORAS_SEM_RELER horas, a menos que a configuracao dele no feeds.yml tenha
    mudado ou que se marque "Reler todas as paginas". A rodada agendada sempre le."""
    if os.environ.get("GITHUB_EVENT_NAME") != "workflow_dispatch":
        return None
    if os.environ.get("FORCAR", "").lower() == "true":
        return None
    ultima = estado.get("_ultima_leitura", {}).get(slug) or {}
    idade = time.time() - ultima.get("quando", 0)
    if (idade < HORAS_SEM_RELER * 3600 and ultima.get("cfg") == assinatura_cfg(cfg)
            and (SAIDA / f"{slug}.xml").exists()):
        return idade
    return None


# v134: avisos dos concursos previstos tem feed proprio por aba (aba-<aba>-previstos.xml, ver
# escrever_feeds_juntos); nao entram mais nos feeds de editais, na lista de editais abertos nem no Hoje
# (no Hoje, aparecem numa linha "Radar" propria). Esta regex reconhece os avisos das versoes ate a v133
# e os de agora, para tira-los de qualquer .xml antigo de editais.
PREVISTO_NO_TITULO = re.compile(r"^(?:[★☆]{5}\s+)?(?:\[(?:Novo )?previsto\]|"
                                r"(?:Novo previsto|Previsto avan[cç]ou|Previsto virou edital):)", re.I)
# avisos de "nova noticia" das versoes antigas: saem de vez, inclusive dos .xml ja publicados
PREVISTO_VELHO = re.compile(r"\[Novo previsto\]|\[Previsto\].*:\s*nova not[ií]cia\s*$|"
                            r"\[Previsto\] \d+ atualiza[cç][oõ]es nos previstos", re.I)


def reaproveitar(cfg, slug, estado):
    """Feed pulado: usa os itens do .xml anterior (as estrelas sao refeitas,
    para valer qualquer mudanca nos criterios do ranking)."""
    itens = ler_feed_gerado(slug)               # (sem os avisos de previstos: ver ler_feed_gerado)
    itens = [it for it in itens if not noticia_velha(it)]   # v159: noticia antiga nao fica pela porta dos fundos
    marcar_presentes(itens)
    for it in itens:
        it["titulo"] = re.sub(r"^[★☆]{5}\s+", "", it["titulo"])
        it["descricao_html"] = re.sub(r"^<p><b>[^<]+</b> \(-?\d+ pontos\).*?</p>", "",
                                      it["descricao_html"], flags=re.S)
    if cfg.get("ranking") and itens and not cfg.get("oculto"):
        pontuar_itens(itens, cfg["ranking"], cfg.get("ranking_nome", "Afinidade"))
        itens = cortar_afinidade(cfg, itens)
        guardar_para_site(cfg, itens, estado)
        itens = [i for i in itens if not i.get("_lixo")]   # v165
        (SAIDA / f"{slug}.xml").write_text(xml_seguro(montar_rss(cfg, itens, estado.setdefault(slug, {}))),
                                           encoding="utf-8")


DIAS_SEM_PRAZO = 7      # item sem prazo conhecido sai do site 1 semana depois de aparecer (menos Acompanhando)
FECHADO_NO_TITULO = re.compile(r"resultado (?:final|homologad)|homologacao do resultado|inscricoes encerradas|"
                               r"\bencerrad[oa]s?\b|\bfinalizad[oa]s?\b|\bcancelad[oa]\b")
PRAZO_NO_TEXTO = re.compile(r"(?:inscri\w*|envio d[eo]s? \w+|submiss\w+(?: d[eo]s? \w+)?|candidaturas?|propostas?|prazo)\s+(?:abertas?\s+)?(?:ate|encerra\w*(?:\s+em)?|vao ate|seguem ate)\s+"
                            r"(?:o dia\s+)?(\d{1,2}/\d{1,2}(?:/\d{2,4})?|\d{1,2}(?:o)?\s+de\s+[a-z]+(?:\s+de\s+\d{4})?)")


# Nao e edital novo: documento de acompanhamento de um edital ja aberto, ou noticia de
# site de cursinho repetindo um edital. Fica so na aba Acompanhando (la e o que importa).
RESIDENCIA = re.compile(r"\bresidencia|\bresidentes?\b|multiprofissional|uniprofissional")
NAO_E_EDITAL = re.compile(
    r"criterios? de avaliacao|barema|\bgabarito|resultado|homologa|convocacao|convoca\b|lista de inscri|"
    r"cronograma|retifica|errata|interposicao de recurso|resultado (?:do|dos) recursos?|local de prova|locais de prova|ensalamento|sorteio d[oe] ponto|"
    r"composicao da banca|banca examinadora|espelho|cartao de informacao|"
    r"blog gran|gran cursos|estrategia concursos|direcao concursos|folha dirigida|qconcursos|"
    r"provas em (?:janeiro|fevereiro|marco|abril|maio|junho|julho|agosto|setembro|outubro|novembro|dezembro)|"
    r"comissao formada|banca definida|edital (?:em breve|previsto|iminente)|autorizad[oa]|previsao|"
    r"inscricoes? prorrogad|^veja |\b\d+ concursos|concursos (?:publicos )?(?:com inscricoes abertas|abertos|previstos)|"
    r"ache concursos|nova concursos|jc concursos|concursos no brasil|apostila")


def prazo_no_texto(texto, referencia=None):
    """ "Inscricoes ate 07/09/2026" no titulo ou na listagem, quando o resumo nao achou."""
    m = PRAZO_NO_TEXTO.search(sem_acento(texto or ""))
    return resumir.fim_das_inscricoes("ate " + m.group(1), referencia) if m else None


# ---- datas oficiais do PCI (servidor MCP publico do proprio PCI) ----
PCI = {"cliente": None, "mapa": {}, "extras": 0}
CAMBIO = {"reais": {}}                # quanto vale cada moeda em reais (para salarios do exterior)
PCI_BUSCAS_POR_ITEM = 15
ESTADO_ATUAL = {}
PREVISTOS = {"lista": []}                # o estado da execucao (para as fontes "pci:" gravarem as datas)          # buscas extras por execucao, para itens do PCI fora das buscas gerais


def preparar_pci(config, estado):
    """Uma rodada de buscas gerais no PCI (feeds.yml: pci_oficial.buscas)."""
    cfg = config.get("pci_oficial") or {}
    if cfg.get("desligado"):
        return
    PCI["cliente"] = pci_mcp.Cliente()
    PCI["cliente"]._iniciar()             # ja sabe se o servico responde (as fontes "pci:" dependem disso)
    buscas = [(b.get("tipo", "cargo"), b["valor"]) for b in cfg.get("buscas") or [] if b.get("valor")]
    PCI["mapa"] = pci_mcp.datas_dos_concursos(PCI["cliente"], buscas) if buscas else {}
    if PCI["mapa"]:
        print(f"[PCI] datas oficiais de {len(PCI['mapa'])} concursos")
    cache = estado.setdefault("_pci", {})
    for link, d in PCI["mapa"].items():
        cache[link] = {"i": d["inicio"], "f": d["fim"], "q": round(time.time())}


def datas_oficiais_pci(link, titulo, estado):
    """(inicio, fim) oficiais de uma noticia do PCI, ou None."""
    if "pciconcursos.com.br/noticias/" not in (link or ""):
        return None
    link = link.split("#")[0]
    cache = estado.setdefault("_pci", {})
    reg = cache.get(link)
    if reg and time.time() - reg["q"] < 20 * 3600:
        return (reg["i"], reg["f"]) if reg.get("f") else None
    cli = PCI["cliente"]
    if cli and cli.ok is not False and PCI["extras"] < PCI_BUSCAS_POR_ITEM:
        # busca pelo orgao do titulo ("UFRN - RN abre ..." -> "UFRN", uf rn)
        m = re.match(r"\s*(?:[★☆]{5}\s*)?(?:\[[^\]]*\]\s*)?(.+?)\s+[-–]\s+([A-Z]{2})\b", titulo or "")
        if m:
            PCI["extras"] += 1
            orgao = re.sub(r"\s+", " ", m.group(1))[:60]
            achados = pci_mcp.datas_dos_concursos(cli, [("termo", orgao)], uf=m.group(2).lower())
            for l2, d in achados.items():
                cache[l2] = {"i": d["inicio"], "f": d["fim"], "q": round(time.time())}
            if link not in achados:
                cache[link] = {"i": None, "f": None, "q": round(time.time())}
            reg = cache.get(link)
    if reg and reg.get("f"):
        return reg["i"], reg["f"]
    return None


_RABICHO_SITUACAO = re.compile(r"\s+(?:inscri[cç][oõ]es (?:abertas|encerradas|em breve)|em andamento|encerrad[oa]|"
                               r"previsto|aberto|suspenso)\s*$", re.I)
_RABICHO_EDITAL = re.compile(r"^(.*?\bedital(?: n[ºo°.]*)? ?\d+/\d{4})\s+(?:\d[\d.]*\s+vagas?\b|cadastro de reserva\b|"
                             r"at[eé] R\$|n[ií]vel\b|inscri[cç][oõ]es\b).*$", re.I)


def titulo_sem_rabicho(t):
    """v156: tira do titulo o que o site de origem pos junto no mesmo link: a situacao no fim
    ("... Inscrições abertas") e os detalhes depois do numero do edital ("edital 50/2026 1.330 vagas · ...")."""
    t0 = t or ""
    t = _RABICHO_SITUACAO.sub("", t0).strip()
    t = _RABICHO_EDITAL.sub(r"\1", t).strip()
    return t if len(t) >= 12 else t0


def _data_br_iso(txt):
    try:
        return time.strftime("%d/%m/%Y", time.strptime(txt, "%Y-%m-%d"))
    except (TypeError, ValueError):
        return ""


def _cargos_do_cache(cfg, pci_info):
    """v156: cargos guardados do PCI que valem para este feed (a busca de cargo do proprio feed)."""
    if not pci_info:
        return []
    buscas = [e["pci"]["cargo"] for e in como_lista(cfg.get("urls")) if isinstance(e, dict) and (e.get("pci") or {}).get("cargo")]
    cc = pci_info.get("cc")
    if cc is not None:
        return [x for b in buscas for x in cc.get(b) or []]
    # registro antigo (sem "cc"): so serve se o cargo casar com o filtro de cargo do proprio feed
    filtros = [e["pci"] for e in como_lista(cfg.get("urls")) if isinstance(e, dict) and e.get("pci")]
    if not filtros:
        return []
    out = []
    for x in pci_info.get("c") or []:
        for f in filtros:
            sim = re.compile(f.get("cargo_sim") or ".", re.I)
            nao = re.compile(f["cargo_nao"], re.I) if f.get("cargo_nao") else None
            if sim.search(x) and not (nao and nao.search(x)):
                out.append(x)
                break
    return out


# v157: filtro "cargo_nao" de cada busca de cargo do PCI ("física", "farmac"), para tirar do site um
# item guardado antes do filtro existir (ex.: "Geografia física" que entrou como Física)
_PCI_FILTROS = {}


def _so_cargos_barrados(pci_info, descricao=""):
    cc = (pci_info or {}).get("cc") or {}
    vistos = [(b, xs) for b, xs in cc.items() if _PCI_FILTROS.get(b) and xs]
    if vistos:
        return all(all(_PCI_FILTROS[b].search(x) for x in xs) for b, xs in vistos)
    # sem registro do PCI: os cargos que ficaram escritos na descricao do item ("Cargos: A; B. ...")
    m = re.match(r"Cargos: (.+?)(?: \(e mais \d+\))?\. ", str(descricao or "") + " ")
    cargos = [x.strip() for x in m.group(1).split(";") if x.strip()] if m else []
    return bool(cargos) and any(all(f.search(x) for x in cargos) for f in _PCI_FILTROS.values() if f)


def itens_do_pci(sub, estado=None):
    """Itens de uma fonte "pci:" (servico oficial do PCI), ja filtrados pelo CARGO.

    feeds.yml:  pci: {cargo: "física", cargo_sim: "regex", cargo_nao: "regex",
                      orgao_nao: "regex", regioes: [nordeste, ...]}
    Devolve None se o servico nao respondeu (o leitor usa a pagina "url" como reserva)."""
    p = sub.get("pci") or {}
    cli = PCI["cliente"]
    if not cli or cli.ok is False or not p.get("cargo"):
        return None
    r = cli.chamar("buscar_por_cargo", cargo=p["cargo"])
    if r is None or "data" not in r:
        return None
    sim = re.compile(p.get("cargo_sim") or ".", re.I)
    nao = re.compile(p["cargo_nao"], re.I) if p.get("cargo_nao") else None
    _PCI_FILTROS[p["cargo"]] = nao
    orgao_nao = re.compile(p["orgao_nao"], re.I) if p.get("orgao_nao") else None
    regioes = {x.upper() for x in como_lista(p.get("regioes"))}
    cache = estado.setdefault("_pci", {}) if estado is not None else {}
    itens = []
    for c in r.get("data") or []:
        cargos = [x for x in c.get("cargos") or [] if sim.search(x) and not (nao and nao.search(x))]
        noticia = c.get("noticia") or {}
        link = (noticia.get("link") or "").split("#")[0]
        if not cargos or not link:
            continue
        if orgao_nao and (orgao_nao.search(c.get("titulo") or "") or orgao_nao.search(noticia.get("titulo") or "")):
            continue
        if regioes and (c.get("regiao") or "").upper() not in regioes and not \
                abrange_nordeste_ou_nacional(sem_acento(noticia.get("titulo") or "").lower()):
            continue
        d = c.get("datas") or {}
        inicio, fim = pci_mcp._data(d.get("inicio")), pci_mcp._data(d.get("fim"))
        # guardado junto com as datas: o feed juntado (que relê o .xml) também mostra o cargo
        # v156: os cargos ficam guardados por busca ("física", "farmac"): a mesma noticia do PCI pode estar
        # nas duas e um item de Fisica nao pode mostrar o cargo de Farmacia (e vice-versa)
        por_busca = dict((cache.get(link) or {}).get("cc") or {})
        por_busca[p["cargo"]] = cargos[:12]
        cache[link] = {"i": inicio, "f": fim, "q": round(time.time()), "c": cargos[:12], "cc": por_busca,
                       "v": c.get("vagas_salario") or "", "fo": c.get("formacao") or "",
                       "uf": c.get("uf") or ""}
        situacao = ("abre em " + _data_br_iso(d.get("inicio"))) if d.get("em_breve") else (
            "inscrições abertas" if d.get("aberto") else "")
        partes = [f"Cargos: {'; '.join(cargos[:8])}" + (f" (e mais {len(cargos) - 8})" if len(cargos) > 8 else ""),
                  c.get("vagas_salario") or "", f"Formação: {c['formacao']}" if c.get("formacao") else "",
                  f"Inscrições de {_data_br_iso(d.get('inicio'))} a {_data_br_iso(d.get('fim'))}"
                  if d.get("inicio") and d.get("fim") else "", situacao, (d.get("texto") or "").lower(),
                  f"{c.get('uf') or ''} · {(c.get('regiao') or '').title()}"]
        descricao = ". ".join(x for x in partes if x)
        itens.append({"titulo": noticia.get("titulo") or c.get("titulo") or "", "link": link,
                      "descricao": descricao, "data": inicio if inicio and inicio < time.time() else time.time(),
                      "_cargos_pci": cargos, **({} if inicio and inicio < time.time() else {"_data_falsa": True})})
    return itens


_EDITAL_ANO = re.compile(r"\b(?:edital|chamada|concurso)[^/]{0,40}?\b\d{1,4}\s*/\s*(20\d\d)\b", re.I)


def _edital_velho(titulo):
    """v151: titulo com o ano do edital dois ou mais anos atras (ex.: "Edital 32/2024" em 2026)."""
    m = _EDITAL_ANO.search(sem_acento(titulo or ""))
    return bool(m) and int(m.group(1)) <= datetime.date.today().year - 2


def _rotulo_inst(titulo):
    """'[UFS] Edital nº 010/2026' -> 'UFS', se UFS for rotulo de pagina oficial de instituicao."""
    m = re.match(r"^\[([^\]]{1,60})\]", titulo or "")
    return m.group(1) if m and m.group(1) in (SITE.get("rotulos_inst") or ()) else ""


_MINUSCULAS = {"de", "da", "do", "das", "dos", "e", "a", "o", "as", "os", "ao", "aos", "à", "às", "em", "no", "na",
               "nos", "nas", "para", "por", "com", "contra", "sobre", "entre", "of", "and", "the", "for", "in"}
_SIGLAS_LONGAS = {"FAPESB", "FAPITEC", "FAPEMA", "FAPEAL", "FACEPE", "FUNCAP", "FAPESQ", "FAPERN", "FAPEPI", "FAPESP",
                  "FAPEMIG", "FAPERJ", "CAPES", "SECTI", "SECTIES", "FINEP", "EMBRAPA", "FIOCRUZ", "SEMAC"}
_PROPRIOS = {"brasil": "Brasil", "nordeste": "Nordeste", "amazônia": "Amazônia", "brasileira": "brasileira"}


def _sem_corte(titulo):
    """v158: titulo cortado pela fonte ("... - D...") perde o pedaco solto do fim."""
    t = re.sub(r"\s+[-–|:]\s+\S{0,3}(\.\.\.|…)\s*$", "", titulo or "")
    return re.sub(r"\s+\S{1,3}(\.\.\.|…)\s*$", "…", t)


def _sem_caixa_alta(titulo):
    """v158: "CHAMADA CNPq N° 38/2026 - CIÊNCIA, TECNOLOGIA E INOVAÇÃO..." -> "Chamada CNPq N° 38/2026 - Ciência,
    tecnologia e inovação...". Siglas curtas (CNPq, MCTI, UFPE) ficam como estao."""
    letras = [c for c in titulo or "" if c.isalpha()]
    if len(letras) < 25 or sum(c.isupper() for c in letras) / len(letras) < 0.7:
        return titulo
    saida, inicio = [], True
    for tok in re.split(r"(\s+)", titulo):
        if not tok.strip():
            saida.append(tok)
            continue
        nucleo = re.sub(r"[^\w]", "", tok)
        # v159: "FAPITEC/SE/SEMAC" e siglas longas de agencia (FAPESB, FUNCAP) nao viram "fapitec/se/semac"
        partes = [re.sub(r"[^\w]", "", p) for p in tok.split("/")]
        if (len(partes) > 1 and all(p and p.isupper() and len(p) <= 8 for p in partes)) or nucleo in _SIGLAS_LONGAS:
            saida.append(tok)
            inicio = False
            continue
        sigla = (nucleo and (not nucleo.isupper() or len(nucleo) <= 4 or re.search(r"\d", nucleo))
                 and nucleo.lower() not in _MINUSCULAS and not (nucleo.isupper() and len(nucleo) <= 4 and
                                                                re.fullmatch(r"[A-ZÀ-Ú]{2,4}", nucleo) and
                                                                nucleo.lower() in {"para", "com", "sem", "ano", "dia", "lato", "pela", "pelo", "ou", "um", "uma", "que",
                                                                                    "mais", "novo", "nova", "fase", "etapa", "via"}))  # v162: "LATO sensu"
        if sigla:
            novo = tok
        else:
            baixo = tok.lower()
            novo = _PROPRIOS.get(re.sub(r"[^\w]", "", baixo), None)
            novo = tok.replace(nucleo, novo) if novo else baixo
            if inicio:
                novo = novo[:1].upper() + novo[1:]
        saida.append(novo)
        inicio = tok.rstrip().endswith((".", ":", "-", "–"))
    return "".join(saida)


def _com_instituicao(titulo, inst):
    """v151: "Edital nº 010/2026", vindo da pagina da UFS, vira "UFS: Edital nº 010/2026"."""
    if not inst or re.search(r"\b" + re.escape(sem_acento(inst)) + r"\b", sem_acento(titulo)):
        return titulo
    return f"{inst}: {titulo}"


_SAUDE_ORGAO = re.compile(r"(?i)\bSES\b|secretaria (?:de estado )?d[ae] sa[uú]de|especialistas? em sa[uú]de|"
                          r"\bhospital|\bsa[uú]de da fam[ií]lia|agentes? (?:comunit[aá]rios?|de sa[uú]de)")
_OUTRA_DISCIPLINA = re.compile(
    r"(?i)(?:licenciatura|bacharelado|curso|professor(?:es)?(?: \w+)?|docentes?) (?:em|de|na [aá]rea de) "
    r"(?:matem[aá]tica|qu[ií]mica|biologia|ci[eê]ncias biol[oó]gicas|letras|portugu[eê]s|hist[oó]ria|geografia|"
    r"pedagogia|computa[cç][aã]o|inform[aá]tica|direito|enfermagem|medicina|administra[cç][aã]o|artes|m[uú]sica|"
    r"educa[cç][aã]o f[ií]sica|filosofia|sociologia)\b")


def _fora_de_fisica(titulo):
    """v158: item que caiu em Fisica > Editais sem ser de Fisica: orgao de saude ou curso de outra disciplina."""
    t = re.sub(r"^[★☆]{5}\s+", "", titulo or "")
    sem_ed = re.sub(r"(?i)educa[cç][aã]o f[ií]sica", " ", t)
    if re.search(r"(?i)f[ií]sic[ao]", sem_ed):
        return False                 # o titulo cita Fisica: fica
    return bool(_SAUDE_ORGAO.search(t) or _OUTRA_DISCIPLINA.search(t))


# v166: itens velhos que chegavam como "novo hoje". O Google Noticias poe na noticia a data em que a reindexou
# (concurso do IFB de 2019 apareceu como novo em 22/12/2026) e o link dele nao abre, entao nao ha resumo nem prazo
# para conferir. E pagina monitorada devolve edital antigo ("Edital 30/2024") como se fosse novo.
def _noticia_antiga(it, aba, fim, reg):
    """Motivo (texto curto) para tirar o item do site e do feed, ou None."""
    hoje_ano = datetime.date.today().year
    em_aberto = bool(fim) and fim[0] > time.time()
    titulo = re.sub(r"^(?:[★☆]{5}\s+)?(?:\[[^\]]{1,60}\]\s*)?", "", it.get("_titulo_base") or it.get("titulo") or "")
    anos = [int(a) for a in re.findall(r"(?<!\d)(20\d\d)(?!\d)", titulo)]
    if anos and max(anos) < hoje_ano and not em_aberto:
        return f"título de {max(anos)}, sem inscrição aberta"
    if aba in ("concursos", "farmacia") and not fim and not reg and "news.google." in (it.get("link") or ""):
        return "notícia sem prazo nem resumo (a data do Google pode ser de anos atrás)"
    return None


# v165: lixo em Fisica > Editais que o titulo nao entrega: so o resumo diz que e Medicina, ensino fundamental,
# militar, tecnico-administrativo ou bolsista de projeto. Se o titulo ou o resumo citam Fisica, o item fica.
_LIXO_FIS = [
    (re.compile(r"(?i)\b(?:medicina|enfermagem|odontologia|fisioterapia|nutri[cç][aã]o|farm[aá]cia)\b|centro de ci[eê]ncias da sa[uú]de"),
     "vagas de outra área (saúde)"),
    (re.compile(r"(?i)ensino fundamental|n[ií]veis? (?:m[eé]dio|t[eé]cnico)|ensino m[eé]dio|t[eé]cnicos?[- ]administrativ|"
                r"diferentes [aá]reas profissionais|agentes? universit[aá]rios?"),
     "cargos de nível médio/técnico, não de professor"),
    (re.compile(r"(?i)comando da (?:marinha|aeron[aá]utica|ex[eé]rcito)|\bmilitar(?:es)? da ativa"), "concurso militar"),
    (re.compile(r"(?i)professor(?:es)? bolsistas?|bolsa de r\$ ?\d+ por hora"), "bolsa de projeto, não é concurso"),
]
_PROFESSOR = re.compile(r"(?i)professor|docente|magist[eé]rio")


def _lixo_de_fisica(titulo, reg=None):
    """Motivo (texto curto) para tirar um item de Fisica > Editais, ou None."""
    t = re.sub(r"^(?:[★☆]{5}\s+)?(?:\[[^\]]{1,60}\]\s*)?", "", titulo or "")
    campos = dict((reg or {}).get("campos") or []) if isinstance(reg, dict) else {}
    resumo = " ".join(str(campos.get(k) or "") for k in ("Do que se trata", "Cargo e vagas", "Titulação exigida"))
    tudo = re.sub(r"(?i)educa[cç][aã]o f[ií]sica", " ", t + " " + resumo)
    if re.search(r"(?i)f[ií]sic[ao]", tudo):
        return None
    cargo = str(campos.get("Cargo e vagas") or "")
    for rx, motivo in _LIXO_FIS:
        # saude: so pelo titulo ou pelo cargo (concurso de varias areas cita Medicina no meio do resumo)
        if rx.search(t + " " + cargo if motivo.startswith("vagas de outra") else t + " " + resumo):
            # nivel medio/tecnico so derruba quando nao ha vaga de professor no titulo
            if motivo.startswith("cargos de nível") and _PROFESSOR.search(t):
                continue
            return motivo
    return None


# v161: limpeza de Fisica > Oportunidades. As regras ficam no feeds.yml (bloco filtro_oportunidades):
#   noticia        noticia de resultado/conquista/evento (nao e chamada aberta)
#   fora_do_perfil assunto de outra area (feminicidio, clima, museus, biodiversidade...)
#   salvo_se       termos de Fisica/exatas que seguram o item mesmo com assunto de fora
FILTRO_OPORT = {}


def lixo_de_oportunidade(titulo):
    """Motivo para tirar a oportunidade do site e do feed (texto curto) ou None. So olha o titulo."""
    if not FILTRO_OPORT:
        return None
    t = " " + sem_acento(re.sub(r"^(?:[★☆]{5}\s+)?(?:\[[^\]]{1,60}\]\s*)?", "", titulo or "")).lower() + " "
    if FILTRO_OPORT.get("noticia") and FILTRO_OPORT["noticia"].search(t):
        return "notícia, não é chamada aberta"
    salvo = FILTRO_OPORT.get("salvo_se")
    if FILTRO_OPORT.get("fora_do_perfil") and FILTRO_OPORT["fora_do_perfil"].search(t) and not (salvo and salvo.search(t)):
        return "assunto fora do seu perfil"
    return None


def guardar_para_site(cfg, itens, estado):
    """Separa os itens pontuados para as abas do site (sem os encerrados)."""
    cache = estado.get("_resumos", {})
    acompanhando = cfg.get("aba") == "acompanhando"
    livre = bool(cfg.get("sem_filtro"))   # v169: fonte sem filtro nenhum (FACEPE, pedido do Diego)
    for it in itens:
        reg = cache.get(it["link"])
        if "_pontos" not in it:
            continue
        # v134: aviso de previsto nao e edital aberto: fica fora da lista e do Hoje (tem subpagina e feed proprios)
        if it.get("_previsto") or PREVISTO_NO_TITULO.search(re.sub(r"^[★☆]{5}\s+", "", it.get("titulo") or "")):
            continue
        novo_prev = False
        if not livre and noticia_velha(it):
            continue                 # v159: noticia de 2019 da busca do Google Noticias (Farmacia)
        if cfg.get("abrangencia") == "nordeste_ou_nacional" and "news.google." in (it.get("link") or "") and \
                not abrange_nordeste_ou_nacional(sem_acento(re.sub(r"\s+[-–]\s+[^-–]{2,60}$", "",
                                                                   re.sub(r"^(?:[★☆]{5}\s+)?(?:\[[^\]]+\]\s*)?", "", it.get("titulo") or ""))).lower()):
            continue                 # v159: "CRF Roraima ... - Click Sergipe": o nome do jornal nao conta como estado
        if cfg.get("aba") == "concursos" and _fora_de_fisica(it.get("titulo") or ""):
            continue                 # v158: orgao de saude (SES-DF) ou curso de outra disciplina (UESC Matematica)
        if cfg.get("aba") == "concursos":
            motivo = _lixo_de_fisica(it.get("_titulo_base") or it.get("titulo") or "", reg)
            if motivo:
                _anotar_corte(cfg, it, motivo)     # v165: aparece em "O que o filtro tirou"
                it["_lixo"] = True                 # v165: sai tambem do feed (ver chamadas de guardar_para_site)
                continue
        if not acompanhando and not livre and resumir.encerrado(reg):
            continue                 # Acompanhando: os documentos do concurso nunca saem
        fim, inicio = resumir.prazo(reg), None
        oficial = datas_oficiais_pci(it.get("link"), it.get("titulo"), estado)
        pci_info = (estado.get("_pci") or {}).get((it.get("link") or "").split("#")[0])
        if not acompanhando and _so_cargos_barrados(pci_info, it.get("descricao")):
            continue                 # v157: todos os cargos dele saem pelo filtro de cargo (ex.: Geografia física)
        if oficial:                  # datas do proprio PCI: valem mais que as lidas do texto
            inicio, fim = oficial[0], (oficial[1], True)
        elif fim and not fim[1]:
            # data solta ("Inscricoes: 11 de dezembro de 2026"), sem "ate" nem periodo:
            # quase sempre e o INICIO. Nao vira prazo final (nem tira o item do site).
            inicio, fim = fim[0], None
        fim = fim or prazo_no_texto(f"{it.get('titulo', '')} {it.get('descricao', '')}", it.get("data"))
        titulo_n = sem_acento(it.get("_titulo_base") or it["titulo"])
        if not acompanhando and not novo_prev and not livre and (FECHADO_NO_TITULO.search(titulo_n) or NAO_E_EDITAL.search(titulo_n)):
            continue                 # encerrado, documento de edital antigo ou noticia de cursinho
        if not livre and any(sem_acento(t) in titulo_n for t in SITE.get("ocultar", [])):
            continue                 # lista "ocultar" do feeds.yml
        hoje_br = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=-3))).date()
        if not acompanhando and not livre and fim and \
                datetime.datetime.fromtimestamp(fim[0], datetime.timezone(datetime.timedelta(hours=-3))).date() < hoje_br:
            continue                 # no site, prazo vencido sai na hora (o feed da 1 dia de folga)
        aba, etiqueta = _aba_do_item(cfg, it)
        motivo = None if (novo_prev or livre) else _noticia_antiga(it, aba, fim, reg)
        if motivo:
            _anotar_corte(cfg, it, motivo)     # v166: aparece em "O que o filtro tirou"
            it["_lixo"] = True                 # e sai tambem do feed
            continue
        if not novo_prev and not livre and _edital_velho(it.get("_titulo_base") or it["titulo"]):
            continue                 # v151: "Edital 32/2024" em dezembro de 2026: documento de concurso antigo
        if aba == "oportunidades" and not livre and not recorrentes.e_posdoc({"etiqueta": etiqueta, "titulo": it.get("_titulo_base") or it["titulo"]}):
            motivo = lixo_de_oportunidade(it.get("_titulo_base") or it["titulo"])
            if motivo:
                _anotar_corte(cfg, it, motivo)     # v161: aparece em "O que o filtro tirou"
                continue
        if aba == "concursos" and RESIDENCIA.search(titulo_n):
            continue                 # selecao de residentes nao e concurso de professor de Fisica
        if aba == "concursos" and not novo_prev and previstos.policial_ou_militar(titulo_n):
            continue                 # concurso policial ou militar nao interessa na aba Fisica
        SITE["entradas"].append({
            "aba": aba, "etiqueta": etiqueta, "feed": cfg["nome"], "guid": it["guid"],
            # v171: de qual fonte do feed veio ([PCI], [Professor Superior]...): o mesmo concurso de duas fontes vira um item
            "fonte": (re.match(r"^\[([^\]]{1,60})\]", it.get("_titulo_base") or it["titulo"]) or [None, None])[1],
            "titulo": _sem_corte(_sem_caixa_alta(re.sub(r"^[★☆]{5}\s+", "", it["titulo"]) if novo_prev
                       else _com_instituicao(re.sub(r"^\[[^\]]{1,60}\]\s*", "", it.get("_titulo_base") or it["titulo"]),
                                             it.get("_inst") or _rotulo_inst(it.get("_titulo_base") or it["titulo"])))),
            "link": it["link"], "pontos": it["_pontos"], "estrelas": it["_estrelas"],
            "nivel": it["_nivel"], "motivos": it["_motivos"], "ranking_nome": it["_ranking_nome"],
            "fim": fim[0] if fim else None, "inicio": inicio, "registro": reg,
            "cargos": it.get("_cargos_pci") or _cargos_do_cache(cfg, pci_info),
            "pci_vagas": (pci_info or {}).get("v") or "",
            "pci_formacao": (pci_info or {}).get("fo") or "",
            "salario_brl": (cambio.salario_em_reais(dict(resumir.campos_do_registro(reg)).get("Remuneração"),
                                                     CAMBIO["reais"]) if cfg.get("aba") == "oportunidades" else None),
            "descricao_html": it.get("descricao_html"), "publicado": None if it.get("_data_falsa") else it.get("data"),
            **({"sem_filtro": True} if livre else {}),   # v170: rotulos de categoria do site nao viram temas
            # sem prazo: sai em 1 semana; Acompanhando: nunca sai
            # v159: feed de lista oficial de editais abertos (FAPs do NE): fica enquanto a fonte listar
            "dias_sem_prazo": 0 if (acompanhando or cfg.get("fica_enquanto_listado") or livre) else DIAS_SEM_PRAZO})


def pontuar_itens(itens, criterios, nome="Afinidade"):
    """Da a cada item uma pontuacao de afinidade, sem tirar nenhum do feed.

    Cada criterio ("motivo", "pontos", "termos") soma seus pontos uma vez se
    qualquer termo aparecer no titulo, na listagem ou no resumo do edital.
    A pontuacao vira um rotulo no titulo (estrelas) e uma linha no topo do resumo."""
    if not isinstance(criterios, list):      # "ranking: criterios" sem criterios.yml: sem estrelas por tema
        criterios = ajustes.RANKING_NEUTRO
    for it in itens:
        resumo = BeautifulSoup(it.get("descricao_html") or "", "html.parser").get_text(" ")
        texto = _norm_tema(" ".join((it.get("titulo") or "", it.get("descricao") or "", resumo)))
        pontos, motivos = 0, []
        for c in criterios:
            if _tem_tema(texto, como_lista(c.get("termos"))):
                pontos += c.get("pontos", 0)
                motivos.append(f"{c.get('motivo', '?')} ({c.get('pontos', 0):+d})")
        n, nivel = next((n, nome) for limite, n, nome in FAIXAS_AFINIDADE if pontos >= limite)
        if n == 5:   # com 5 estrelas, "tema principal" so repete o obvio: sai da lista de motivos
            motivos = [m for m in motivos if not re.match(r"(?:o seu tema|tema principal)\b",
                                                          sem_acento(m).lower())]
        estrelas = "★" * n + "☆" * (5 - n)
        it["_pontos"], it["_motivos"], it["_nivel"], it["_estrelas"] = pontos, motivos, nivel, n
        it["_ranking_nome"] = nome
        it["titulo"] = titulo_sem_rabicho(it["titulo"])
        it["_titulo_base"] = it["titulo"]
        it["titulo"] = f"{estrelas} {it['titulo']}"
        ficha = (f' · <a href="{escape(SITE["base"])}e/{it["guid"]}/">ficha completa</a>'
                 if SITE.get("base") and it.get("guid") else "")
        cabeca = (f"<p><b>{escape(nome)} {nivel}</b> ({pontos} pontos)"
                  + (f" · {escape('; '.join(motivos))}" if motivos else "") + ficha + "</p>")
        if it.get("descricao_html"):
            it["descricao_html"] = cabeca + it["descricao_html"]
        else:
            it["descricao_html"] = cabeca + (f"<p>{escape(it['descricao'])}</p>" if it.get("descricao") else "")


_DATA_NO_LINK = re.compile(r"/(20\d\d)/(0[1-9]|1[0-2])/")


CORTADOS = []   # v149: o que o filtro de afinidade tirou nesta rodada (vai para cortados.html)
DIAS_CORTADOS = 14


def registrar_cortados(estado, hoje_iso):
    """Guarda no estado, por dia, o que o filtro tirou (sem repetir link); some depois de DIAS_CORTADOS dias."""
    todos = estado.setdefault("_cortados", {})
    dia = todos.setdefault(hoje_iso, [])
    vistos = {c["link"] for d in todos.values() for c in d}
    for c in CORTADOS:
        if c["link"] and c["link"] not in vistos:
            vistos.add(c["link"])
            dia.append(c)
    del dia[300:]
    limite = (datetime.date.fromisoformat(hoje_iso) - datetime.timedelta(days=DIAS_CORTADOS)).isoformat()
    for d in [d for d in todos if d < limite or not todos[d]]:
        del todos[d]
    return todos


def _anotar_corte(cfg, it, motivo):
    CORTADOS.append({"feed": cfg.get("nome", ""), "titulo": re.sub(r"^[★☆]+\s*", "", it.get("titulo") or "")[:200],
                     "link": it.get("link") or "", "motivo": motivo})


def cortar_afinidade(cfg, itens):
    """v148: menos falsos positivos. Dois cortes opcionais por feed (em criterios.yml):
      estrelas_minimas: 2       tira os itens de afinidade 1 (nenhum tema seu apareceu)
      link_mais_antigo_dias: 180  tira posts cujo endereco traz um mes velho (/2025/11/)
    Itens de autores ou concursos seguidos nao passam por aqui (so feeds com ranking)."""
    if cfg.get("sem_filtro"):
        return itens                 # v169: fonte sem filtro (FACEPE)
    minimo = int(cfg.get("estrelas_minimas") or 1)
    dias = cfg.get("link_mais_antigo_dias")
    hoje_ = datetime.date.today()
    fica = []
    for it in itens:
        if it.get("_estrelas", 5) < minimo:
            _anotar_corte(cfg, it, "sem tema seu")
            continue
        m = _DATA_NO_LINK.search(it.get("link") or "") if dias else None
        if m and (hoje_ - datetime.date(int(m.group(1)), int(m.group(2)), 28)).days > int(dias):
            _anotar_corte(cfg, it, "post antigo")
            continue
        fica.append(it)
    if len(fica) != len(itens):
        print(f"[AFINIDADE] {cfg.get('nome', '')}: {len(itens) - len(fica)} itens sem tema seu ou antigos saíram")
    return fica


def ler_feed_gerado(slug):
    """Le de volta um .xml ja gerado em docs/ (itens com guid, data e resumo)."""
    arq = SAIDA / f"{slug}.xml"
    if not arq.exists():
        return []
    itens = []
    for el in ET.parse(arq).getroot().iter("item"):
        if PREVISTO_VELHO.search(el.findtext("title") or ""):
            continue
        if not slug.endswith("-previstos") and PREVISTO_NO_TITULO.search(el.findtext("title") or ""):
            continue                        # aviso de previsto em feed de editais (ate a v133): sai
        quando = el.findtext("pubDate")
        try:
            data = email.utils.parsedate_to_datetime(quando).timestamp() if quando else None
        except (TypeError, ValueError):
            data = None
        itens.append({"titulo": el.findtext("title") or "", "link": el.findtext("link") or "",
                      "guid": el.findtext("guid") or None, "data": data,
                      "descricao": "", "descricao_html": el.findtext("description") or ""})
    return itens


def montar_juntado(cfg, estado):
    """Feed que junta outros feeds ja prontos ("juntar": lista de arquivos).

    Cada fonte passa antes por todas as suas regras (checagem de Fisica, resumo,
    descarte de encerrados). Se uma fonte falhar nesta execucao, entra o que ela
    tinha da vez anterior, porque o juntado le o .xml de cada fonte."""
    slug = cfg.get("arquivo") or slugify(cfg["nome"])
    itens, vistos = [], set()
    for fonte in como_lista(cfg["juntar"]):
        for it in ler_feed_gerado(fonte):
            chaves = {it["guid"], normalizar_link(it["link"])} - {None}
            if chaves & vistos:
                continue                  # o mesmo edital em duas fontes: fica uma vez
            vistos |= chaves
            it["_fonte"] = fonte
            itens.append(it)
    cache = estado.get("_resumos", {})
    itens = [it for it in itens if not resumir.encerrado(cache.get(it["link"]))]
    if cfg.get("ranking") and itens:
        pontuar_itens(itens, cfg["ranking"], cfg.get("ranking_nome", "Afinidade"))
        itens = cortar_afinidade(cfg, itens)
        guardar_para_site(cfg, itens, estado)
        itens = [i for i in itens if not i.get("_lixo")]   # v165
    estado_feed = estado.setdefault(slug, {})
    (SAIDA / f"{slug}.xml").write_text(xml_seguro(montar_rss(cfg, itens, estado_feed)), encoding="utf-8")
    atuais = {it["guid"] for it in itens if it["guid"]}
    limite = time.time() - 90 * 86400
    estado[slug] = {k: v for k, v in estado_feed.items() if k in atuais or v > limite}
    print(f"[OK] {cfg['nome']}: {len(itens)} itens de {len(como_lista(cfg['juntar']))} fontes -> docs/{slug}.xml")
    return (cfg["nome"], slug, endereco_principal(cfg), cfg.get("grupo", "Outros"))


# ------------------------------------------------------- artigos do dia

# Faixas de afinidade dos artigos (pontos minimos, estrelas, nome). Escala
# propria: tema central vale 10 (20 no titulo), tema geral 3, combinacao 8.
FAIXAS_ARTIGOS = [(30, 5, "alta"), (20, 4, "boa"), (12, 3, "média"),
                  (6, 2, "baixa"), (float("-inf"), 1, "muito baixa")]

DIAS_ARTIGOS_SITE = 30       # v146: o site mostra os 5 de cada dia dos ultimos 30 dias


def artigos_para_site(estado, agora=None):
    """Os artigos do dia publicados nos ultimos DIAS_ARTIGOS_SITE dias (mais novos primeiro), com as estrelas."""
    limite = (agora or time.time()) - DIAS_ARTIGOS_SITE * 86400
    saida = []
    for a in (estado.get("_artigos_dia") or {}).get("publicados", []):
        if (a.get("data") or 0) < limite:
            continue
        m = re.search(r"\((-?\d+) pontos\)", a.get("descricao_html") or "")
        n = next(n for limite_, n, _ in FAIXAS_ARTIGOS if int(m.group(1)) >= limite_) if m else 0
        saida.append(dict(a, _estrelas=n))
    return saida[:5 * (DIAS_ARTIGOS_SITE + 2)]


def artigos_do_dia(cfg, itens, estado):
    """Junta os artigos encontrados em todas as execucoes e, so na ultima
    execucao da noite (0h de Brasilia), publica os N de maior
    afinidade. Nas outras execucoes o feed fica como esta.

    Quem nao entra no dia continua na fila e concorre de novo nos dias
    seguintes, por ate "dias_na_fila" dias; depois disso e descartado."""
    dados = estado.setdefault("_artigos_dia", {"fila": {}, "publicados": [], "vistos": {},
                                                "ultimo_dia": None, "ultima_vez": 0})
    agora = time.time()
    agora_br = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=-3)))
    for it in itens:
        link = normalizar_link(it["link"])
        if link in dados["vistos"] or link in dados["fila"]:
            continue
        dados["fila"][link] = {k: it.get(k) for k in ("titulo", "link", "descricao", "descricao_html",
                                                       "_pontos", "_temas", "_seguido")}
        dados["fila"][link]["chegou"] = agora
    # quem esta na fila ha mais de DIAS_NA_FILA dias sai (e nao volta)
    dias = cfg.get("dias_na_fila", 7)
    for link in [k for k, v in dados["fila"].items() if agora - v.get("chegou", agora) > dias * 86400]:
        dados["vistos"][link] = agora
        del dados["fila"][link]
    # fila nao cresce sem fim: fica com os 800 de maior pontuacao
    if len(dados["fila"]) > 800:
        ordem = sorted(dados["fila"].items(), key=lambda kv: -kv[1]["_pontos"])
        for link, _ in ordem[800:]:
            dados["vistos"][link] = agora
        dados["fila"] = dict(ordem[:800])
    # A execucao da 0h pode atrasar (o GitHub as vezes demora): das 22h as 6h
    # conta como a noite do mesmo dia.
    ref = agora_br - datetime.timedelta(hours=6)
    hoje = ref.date().isoformat()
    noite = agora_br.hour >= 22 or agora_br.hour < 6
    # se a execucao da noite nao acontecer, a primeira depois de 30 h publica
    # v169 (Diego, 24/12/2026): sabado e domingo nao sai lote; o que chega no fim de semana fica na fila e
    # disputa com os de segunda as mesmas 5 vagas. A rodada das 22h-23h59 conta como a do dia seguinte.
    dia_pub = (agora_br + datetime.timedelta(hours=2)).date()
    fim_de_semana = dia_pub.weekday() >= 5
    hora_de_publicar = not fim_de_semana and dados["ultimo_dia"] != hoje and (
        noite or (dados["ultima_vez"] and agora - dados["ultima_vez"] > 30 * 3600)
        # feed ainda vazio (primeira vez): publica ja, para nao esperar ate a noite
        or not dados["publicados"])
    # v163: versao nova de arXiv antigo que entrou na fila antes do filtro da v159 (ou por outra fonte) sai da
    # fila antes de escolher os 5 do dia; senao o site esconde o artigo e o dia fica com menos de 5
    for link in [k for k, v in dados["fila"].items() if _arxiv_velho(v.get("link") or k)]:
        dados["vistos"][link] = agora
        del dados["fila"][link]
    if hora_de_publicar and dados["fila"]:
        maximo = cfg.get("max_por_dia", 5)
        # maior pontuacao primeiro; empate: o mais recente
        ranking = sorted(dados["fila"].values(), key=lambda a: (-a["_pontos"], -a.get("chegou", 0)))[:maximo]
        lote = []
        for pos, art in enumerate(ranking, 1):
            n, nivel = next((n, nome) for limite, n, nome in FAIXAS_ARTIGOS if art["_pontos"] >= limite)
            estrelas = "★" * n + "☆" * (5 - n)
            topo = (f"<p><b>{pos}º de {len(ranking)} do dia</b> · afinidade {nivel} "
                    f"({art['_pontos']} pontos) · {escape(', '.join(art['_temas']))}</p>")
            lote.append({"titulo": f"{estrelas} {pos}. {art['titulo']}", "link": art["link"],
                         "descricao": art["descricao"], "descricao_html": topo + (art["descricao_html"] or ""),
                         # o 1o do dia fica no topo do leitor
                         "data": agora - pos, "guid": hashlib.sha1(art["link"].encode()).hexdigest()[:16],
                         "_seguido": bool(art.get("_seguido"))})
        # so os publicados saem da fila; os outros concorrem de novo amanha
        # (ate completar DIAS_NA_FILA dias na fila)
        publicados_links = {a["link"] for a in ranking}
        for link in [k for k, v in dados["fila"].items() if v["link"] in publicados_links]:
            dados["vistos"][link] = agora
            del dados["fila"][link]
        # v146: guarda os publicados dos ultimos 31 dias (o site mostra 30); o feed continua com os 100 mais novos
        guardar_ate = agora - (DIAS_ARTIGOS_SITE + 1) * 86400
        dados["publicados"] = [a for a in lote + dados["publicados"] if (a.get("data") or agora) >= guardar_ate][:5 * 40]
        # a primeira publicacao fora do horario nao conta como "a do dia": a das
        # 0h ainda sai, com o que chegar ate la
        dados["ultimo_dia"] = hoje if noite or dados["ultima_vez"] else None
        dados["ultima_vez"] = agora
        print(f"[ARTIGOS] {cfg['nome']}: publicados os {len(lote)} de maior afinidade do dia")
    else:
        print(f"[ARTIGOS] {cfg['nome']}: {len(dados['fila'])} artigos na fila; "
              f"a seleção do dia sai na execução da 0h")
    limite = agora - 120 * 86400
    dados["vistos"] = {k: v for k, v in dados["vistos"].items() if v > limite}
    return [dict(p) for p in dados["publicados"][:100]]


def itens_de_crossref(dados, cfg):
    """Artigos recentes de uma revista pela API publica do Crossref (registro de
    DOIs). Serve para revistas cujo RSS bloqueia robos (IOP, IEEE, AIP)."""
    itens = []
    for w in (dados.get("message") or {}).get("items", []):
        titulo = limpar(BeautifulSoup(" ".join(w.get("title") or []), "html.parser").get_text(""))
        link = w.get("URL") or (f"https://doi.org/{w['DOI']}" if w.get("DOI") else "")
        if not titulo or not link:
            continue
        autores = []
        for a in w.get("author") or []:
            nome = " ".join(x for x in (a.get("given"), a.get("family")) if x) or a.get("name", "")
            if nome:
                autores.append(nome)
        partes = (w.get("published-online") or w.get("published-print") or w.get("issued")
                  or w.get("created") or {}).get("date-parts") or [[None]]
        data = None
        try:
            ano, mes, dia = (partes[0] + [1, 1])[:3]
            data = datetime.datetime(int(ano), int(mes or 1), int(dia or 1)).timestamp()
        except Exception:
            pass
        criado = (w.get("created") or {}).get("timestamp")
        if criado:
            data = criado / 1000          # quando o DOI foi registrado: mais exato
        # o abstract vem em JATS (<jats:p>...): vira texto
        abstract = limpar(BeautifulSoup(w.get("abstract") or "", "html.parser").get_text(" "))
        abstract = re.sub(r"^\s*(Abstract|ABSTRACT)\s*", "", abstract)
        item = _montar_artigo(titulo, link, autores, abstract, data, cfg)
        if item:
            itens.append(item)
    return itens


def cortar_texto(texto, limite):
    texto = limpar(texto or "")
    return texto if len(texto) <= limite else texto[:limite].rsplit(" ", 1)[0] + "..."


def endereco_principal(cfg):
    if cfg.get("url"):
        return cfg["url"]
    primeira = como_lista(cfg.get("urls"))[0]
    return primeira["url"] if isinstance(primeira, dict) else primeira


def ler_paginas(cfg):
    """Le a pagina do feed ou, com "urls", varias paginas, e junta os itens.

    Com varias paginas, os itens sao intercalados (1o de cada pagina, depois o
    2o de cada...), para nenhuma pagina dominar o topo do feed, e os repetidos
    (mesmo link) aparecem uma vez so. Uma pagina com erro nao derruba as outras;
    so da erro se todas falharem.
    """
    urls = como_lista(cfg.get("urls")) or [cfg["url"]]
    listas, brutos, falhas = [], 0, []
    # Baixa todas as paginas do feed em paralelo (sites diferentes ao mesmo tempo;
    # o mesmo site continua com intervalo entre pedidos).
    # fontes "pci:" usam o servico oficial; a pagina "url" so e baixada se ele falhar,
    # e as paginas marcadas "so_sem_pci" (reserva) so entram quando ele falha
    pci_ok = bool(PCI["cliente"]) and PCI["cliente"].ok is not False
    if pci_ok:
        urls = [e for e in urls if not (isinstance(e, dict) and e.get("so_sem_pci"))]
    enderecos = [None if (isinstance(e, dict) and e.get("pci") and pci_ok) else (e["url"] if isinstance(e, dict) else e)
                 for e in urls]
    from concurrent.futures import ThreadPoolExecutor

    def baixar(url):
        if url is None:
            return None, None
        try:
            return baixar_uma_vez(url, aceita_304=True), None
        except Exception as exc:
            return None, exc
    with ThreadPoolExecutor(max_workers=8) as pool:
        baixadas = list(pool.map(baixar, enderecos))
    for entrada, (resp, erro) in zip(urls, baixadas):
        # Cada pagina pode ser so o endereco ou um bloco com "url", "rotulo"
        # (vai no inicio do titulo, ex.: [UFC]) e ajustes proprios (item, contem...).
        ajustes = dict(entrada) if isinstance(entrada, dict) else {"url": entrada}
        url = ajustes["url"]
        rotulo = ajustes.pop("rotulo", None) or ajustes.pop("nome", None)
        sub = dict(cfg, **ajustes)
        assin = assinatura_pagina(cfg, entrada)
        n_brutos = None
        try:
            do_pci = itens_do_pci(sub, ESTADO_ATUAL.get("estado")) if sub.get("pci") else None
            if sub.get("pci") and do_pci is None and resp is None and erro is None:
                resp = baixar_uma_vez(url)        # servico do PCI falhou: pagina de reserva
            if do_pci is not None:
                achados = do_pci
                for it in achados:
                    it["_sem_checagem"] = True    # o cargo ja diz que e da area: nao precisa abrir a noticia
            elif erro is not None:
                raise erro
            if resp is not None and resp.status_code == 304 and do_pci is None:
                guardado = condicional.itens_guardados(url, assin)
                if guardado is None:              # (raro) sem itens guardados: baixa inteira
                    esperar_vez(url)
                    resp = _RESPOSTAS[url] = baixar_listagem(url, condicional_ok=False)
                    resp.raise_for_status()
                else:
                    achados, n_brutos = guardado
            if do_pci is not None or n_brutos is not None:
                pass
            elif sub.get("crossref"):
                achados = itens_de_crossref(resp.json(), sub)
            elif sub.get("rss"):
                achados = itens_de_rss(resp.content, sub)
            else:
                resp.encoding = resp.apparent_encoding or resp.encoding
                achados = extrair_itens(resp.text, sub)
            if n_brutos is None and do_pci is None:
                n_brutos = (len(achados) or 1) if (sub.get("rss") or sub.get("crossref")) else \
                    len(selecionar(BeautifulSoup(resp.text, "html.parser"), sub))
                condicional.guardar_itens(url, assin, achados, n_brutos)
                if _host_de(url).endswith(SITES_INSTAVEIS) and achados:
                    condicional.guardar_boa(url, assin, achados, n_brutos)   # v156: reserva de 30 dias
            achados = [it for it in achados if not noticia_velha(it, sub.get("dias_max"))]   # v159
            for it in achados:
                it["_origem"] = rotulo or ""
                # rotulo que e o nome da instituicao (ex.: UFC); "PCI" ou "AC" nao sao
                it["_inst"] = (rotulo or "") if sub.get("rotulo_e_instituicao") else ""
                it["_exigir"] = sub.get("exigir")
                it["_sem_checagem"] = it.get("_sem_checagem") or sub.get("checar") is False
                # link do Google Noticias nao abre sem navegador; feed de site comum ("resumir_links") abre
                it["_sem_resumo"] = bool(sub.get("rss")) and not sub.get("resumir_links")
                if "news.google." in url and not it.get("_gn"):   # v158: leitura guardada de antes, com " - Jornal" no fim
                    it["titulo"] = re.sub(r"\s+[-–]\s+[^-–]{2,60}$", "", it["titulo"])
                if rotulo:
                    it["titulo"] = f"[{rotulo}] {it['titulo']}"
            listas.append(achados)
            LEITURA_ORIGEM[rotulo or url] = (len(achados), "")
            brutos += (len(achados) or 1) if do_pci is not None else n_brutos
        except Exception as exc:
            falhas.append(f"{url}: {exc}")
            # v156: falha passageira (429, site fora do ar, tempo esgotado): os itens da ultima leitura boa
            # (ate 3 dias) seguem no site, em vez de sumirem nesta rodada e voltarem como novos na outra
            guardado = None if sub.get("pci") else condicional.itens_recentes(url, assin)
            if guardado and guardado[0]:
                achados = [it for it in guardado[0] if not noticia_velha(it, sub.get("dias_max"))]   # v159
                for it in achados:
                    it["_origem"] = rotulo or ""
                    it["_inst"] = (rotulo or "") if sub.get("rotulo_e_instituicao") else ""
                    it["_exigir"] = sub.get("exigir")
                    it["_sem_checagem"] = it.get("_sem_checagem") or sub.get("checar") is False
                    it["_sem_resumo"] = bool(sub.get("rss")) and not sub.get("resumir_links")
                    if "news.google." in url and not it.get("_gn"):
                        it["titulo"] = re.sub(r"\s+[-–]\s+[^-–]{2,60}$", "", it["titulo"])
                    if rotulo:
                        it["titulo"] = f"[{rotulo}] {it['titulo']}"
                listas.append(achados)
                brutos += guardado[1] or len(achados)
                LEITURA_ORIGEM[rotulo or url] = (len(achados), ("falhou, usei a última leitura: " + str(exc))[:140])
                print(f"[AVISO] {cfg['nome']} ({url}): {exc}; usando {len(achados)} itens da última leitura",
                      file=sys.stderr)
                continue
            LEITURA_ORIGEM[rotulo or url] = (0, str(exc)[:140])
            print(f"[ERRO] {cfg['nome']} ({url}): {exc}", file=sys.stderr)
    SAUDE_PARCIAL[cfg.get("arquivo") or slugify(cfg["nome"])] = falhas[:6]
    if len(falhas) == len(urls) and not any(listas):
        raise RuntimeError("; ".join(falhas)[:300])
    itens, vistos = [], set()
    for posicao in range(max((len(l) for l in listas), default=0)):
        for lista in listas:
            if posicao < len(lista):
                it = lista[posicao]
                chaves = {normalizar_link(it["link"])} | ({chave_edital(it)} - {None})
                if not chaves & vistos:     # mesmo link ou mesmo edital de outra fonte
                    vistos |= chaves
                    itens.append(it)
    teto = cfg.get("max_itens") or (MAX_ITENS_COMBINADO if len(urls) > 1 else MAX_ITENS)
    return itens[:teto], brutos


# v138: feeds juntos. As vagas de Fisica e Farmacia (editais, pos-docs, bolsas e previstos) vao num feed
# so, com o tipo no comeco do titulo de cada item. O feed de artigos continua separado. Os feeds antigos
# de cada aba continuam sendo gerados (os enderecos antigos seguem funcionando), mas saem do OPML.
# Um feed por area (vagas-fisica.xml e vagas-farmacia.xml). Para juntar as duas areas num feed so, ponha
# no feeds.yml:
#   feeds_juntos:
#     vagas: {nome: "Vagas de Física e Farmácia", abas: [concursos, oportunidades, farmacia]}
FEEDS_JUNTOS_PADRAO = {"vagas-fisica": {"nome": "Vagas de Física", "abas": ["concursos", "oportunidades", "especializacoes"]},
                       "vagas-farmacia": {"nome": "Vagas de Farmácia", "abas": ["farmacia"]}}
ROTULO_TIPO = {"edital": "EDITAL", "previsto": "PREVISTO", "posdoc": "PÓS-DOC", "bolsa": "BOLSA",
               "oportunidade": "OPORTUNIDADE", "especializacao": "ESPECIALIZAÇÃO"}
AREA_DA_ABA = {"concursos": "Física", "oportunidades": "Física", "especializacoes": "Física", "farmacia": "Farmácia"}
_POSDOC = re.compile(r"pos[ -]?doc|postdoc|post-doc|pos[ -]?doutor|postdoctoral|research fellow|research associate")
_BOLSA = re.compile(r"\bbolsas?\b|fellowship|scholarship|grant\b")


def tipo_do_item(e):
    """Tipo do item para o prefixo do titulo no feed juntado."""
    if e.get("aba") == "especializacoes":         # v161: edital de especializacao (pagina oficial)
        return "especializacao"
    if e.get("aba") == "oportunidades":
        t = sem_acento(f"{e.get('titulo') or ''} {e.get('etiqueta') or ''}").lower()
        return "posdoc" if _POSDOC.search(t) else "bolsa" if _BOLSA.search(t) else "oportunidade"
    return "edital"


def _titulo_previsto(t):
    """'Novo previsto: X · banca' -> 'X · banca (novo)'; 'Previsto virou edital: X · ...' -> 'X virou edital · ...'."""
    m = re.match(r"^(Novo previsto|Previsto avan[cç]ou|Previsto virou edital):\s*(.*)$", t or "")
    if not m:
        return t
    tipo, resto = m.group(1).lower(), m.group(2)
    if tipo.startswith("novo"):
        return f"{resto} (novo)"
    if "edital" in tipo:
        nome, _, depois = resto.partition(" · ")
        return f"{nome} virou edital" + (f" · {depois}" if depois else "")
    return resto


def _desc_esp(e):
    """v163: texto do item de especializacao da lista no feed: os campos da ficha."""
    linhas = [f"<li><b>{escape(str(r))}:</b> {escape(str(v))}</li>" for r, v in (e.get("registro") or {}).get("campos") or []]
    en = e.get("edital_novo") or {}
    topo = (f"<p><b>Edital novo:</b> <a href={quoteattr(en.get('link') or '')}>{escape(en.get('titulo') or '')}</a></p>"
            if en else "")
    return topo + ("<ul>" + "".join(linhas) + "</ul>" if linhas else "")


def escrever_feeds_juntos(estado, base, juntos=None):
    """v138: um feed com as vagas de varias abas, cada item com [EDITAL], [PÓS-DOC]... e, v140, os previstos
    com a etapa do funil ([ANUNCIADO], [AUTORIZADO], [BANCA DEFINIDA], [CARGOS LIBERADOS], [EDITAL PUBLICADO])."""
    juntos = juntos or FEEDS_JUNTOS_PADRAO
    lista = []
    for slug, regra in juntos.items():
        if not isinstance(regra, dict) or not re.fullmatch(r"[a-z0-9-]+", str(slug)):
            continue
        abas = [a for a in regra.get("abas") or [] if a in paginas.SECOES + ("especializacoes",)]   # v161
        areas = {AREA_DA_ABA.get(a, a) for a in abas}
        varias = len(areas) > 1
        itens, vistos = [], set()
        for e in sorted((e for e in SITE["entradas"] if e["aba"] in abas), key=lambda e: -(e.get("visto") or 0)):
            if e["guid"] in vistos:
                continue
            # v164: todas as especializacoes (lista conferida e editais) entram no feed Vagas de Fisica
            vistos.add(e["guid"])
            estrela = "" if e["aba"] == "especializacoes" else "★" * e["estrelas"] + "☆" * (5 - e["estrelas"])
            area = f" · {AREA_DA_ABA.get(e['aba'], '')}" if varias else ""
            rot = e.get("_inst") if e.get("_esp") and e.get("_inst") else e["etiqueta"]   # v163: curso da lista leva a sigla
            itens.append({"titulo": re.sub(r"\s+", " ", f"[{ROTULO_TIPO[tipo_do_item(e)]}] {estrela} {e['titulo']} · {rot}{area}"),
                          "link": e["link"], "guid": e["guid"], "data": e.get("visto") or None, "descricao": "",
                          # v161: edital de especializacao nao tem afinidade: sai a linha "Afinidade muito baixa (0 pontos)"
                          "descricao_html": _desc_esp(e) if e.get("_esp") else (re.sub(r"^\s*<p><b>[^<]*</b> \(-?\d+ pontos\).*?</p>", "", e.get("descricao_html") or "",
                                                    count=1, flags=re.S) if e["aba"] == "especializacoes"
                                             else e.get("descricao_html") or "")})
        for aba in abas:
            if aba not in ABAS_COM_PREVISTOS:
                continue
            # v142: so vai para o feed o previsto que o site mostra
            for it in previstos.itens_de_aviso(estado, aba, base, previstos.visivel_no_site(PREVISTOS["lista"], aba)):
                area = f" · {AREA_DA_ABA.get(aba, '')}" if varias else ""
                tit = _titulo_previsto(it["titulo"])
                # v140: o previsto leva a etapa do funil, nao [PREVISTO]: [ANUNCIADO], [AUTORIZADO], [BANCA DEFINIDA]...
                rot = previstos.rotulo_situacao(it.get("situacao")).upper()
                itens.append({**it, "titulo": f"[{rot}] {tit}{area}"})
        nome = str(regra.get("nome") or slug)
        cfg = {"nome": f"Meus feeds · {nome}", "url": f"{base or './'}{paginas.rota_area(abas[0]).lstrip('./') if abas else ''}",
               "max_no_feed": 300,
               "descricao_feed": f"{nome}: editais, previstos, pós-docs e bolsas numa lista só. O tipo vem no "
                                 "começo do título ([EDITAL], [PÓS-DOC], [BOLSA]; os previstos trazem a etapa: [ANUNCIADO], "
                                 "[AUTORIZADO], [BANCA DEFINIDA]...). Artigos têm feed próprio."}
        estado_feed = estado.setdefault(slug, {})
        (SAIDA / f"{slug}.xml").write_text(xml_seguro(montar_rss(cfg, itens, estado_feed)), encoding="utf-8")
        atuais = {it["guid"] for it in itens}
        estado[slug] = {k: v for k, v in estado_feed.items() if k in atuais or v > time.time() - 90 * 86400}
        lista.append((cfg["nome"], slug, cfg["url"], "Meus feeds"))
    return lista


# abas com previstos: os avisos deles entram nos feeds juntos (vagas-fisica, vagas-farmacia)
ABAS_COM_PREVISTOS = ("concursos", "farmacia")


# v142: feeds que deixaram de existir (avisos.xml, aba-*.xml): os avisos vao para o feed de artigos
FEEDS_RETIRADOS = ("avisos.xml", "aba-*.xml", "especializacoes.xml")   # v164: feed proprio de especializacoes saiu


def apagar_feeds_retirados(estado):
    for padrao in FEEDS_RETIRADOS:
        for arq in SAIDA.glob(padrao):
            arq.unlink()
            print(f"[OK] feed retirado: {arq.name}")
    for slug in [k for k in estado if k == "avisos" or k.startswith("aba-")]:
        estado.pop(slug, None)


def avisos_nos_artigos(avisos, slug="artigos-do-dia"):
    """v142: os avisos do sistema (fonte parou ou voltou) entram no feed de artigos com [AVISO] no titulo.
    Reescreve so os itens [AVISO]: os artigos do arquivo ficam como estao."""
    arq = SAIDA / f"{slug}.xml"
    if not arq.exists():
        return
    texto = arq.read_text(encoding="utf-8")
    texto = re.sub(r"<item>(?:(?!</item>).)*?<title>\[AVISO\](?:(?!</item>).)*</item>\n?", "", texto, flags=re.S)
    novos = []
    for av in sorted(avisos, key=lambda a: a["quando"], reverse=True):
        guid = "aviso-" + hashlib.sha1(f'{av["titulo"]}|{av["quando"]}'.encode()).hexdigest()[:16]
        link = av.get("link") or ""
        if not re.match(r"https?://", link):
            link = repo_url() or ""
        novos.append("<item>\n"
                     f"<title>{escape('[AVISO] ' + av['titulo'])}</title>\n"
                     f"<link>{escape(link)}</link>\n"
                     f'<guid isPermaLink="false">{guid}</guid>\n'
                     f"<pubDate>{email.utils.formatdate(av['quando'], usegmt=True)}</pubDate>\n"
                     f"<description>{escape(av.get('descricao') or '')}</description>\n"
                     "</item>\n")
    i = texto.find("<item>")
    if i < 0:
        i = texto.rfind("</channel>")
    if i < 0:
        return
    arq.write_text(xml_seguro(texto[:i] + "".join(novos) + texto[i:]), encoding="utf-8")
    if novos:
        print(f"[AVISOS] {len(novos)} aviso(s) do sistema no feed {slug}.xml")


def resumo_da_rodada():
    """v137: linhas da pagina de saude sobre a rodada (pedidos condicionais, OCR, lista seguindo)."""
    import ocr
    linhas = [f"Pedidos condicionais: {condicional.resumo()}.", ocr.resumo() + "."]
    if links.RESUMO["linha"]:
        linhas.append(links.RESUMO["linha"])
    seg = fichas.ESTADO_SEGUINDO
    if seg.get("regras"):
        linhas.append(f"Lista seguindo fixa: {seg['regras']} entrada(s), {seg['fixos']} concurso(s) seguidos sempre"
                      + (f", {seg['sem']} entrada(s) sem concurso achado" if seg.get("sem") else "") + ".")
    return linhas


def apagar_feeds_antigos(config):
    """Apaga de docs/ os .xml de feeds que sairam do feeds.yml."""
    ativos = {cfg.get("arquivo") or slugify(cfg["nome"]) for cfg in config["feeds"]} | {"avisos"}
    ativos |= set(config.get("feeds_juntos") or FEEDS_JUNTOS_PADRAO)   # v156: vagas-*.xml nao e feed velho
    for arq_xml in SAIDA.glob("*.xml"):
        if arq_xml.stem not in ativos and not arq_xml.stem.startswith("aba-"):
            arq_xml.unlink()
            print(f"[OK] feed removido do site: {arq_xml.name}")


def limpar_diagnostico():
    """Apaga as copias de diagnostico da execucao anterior.

    So reaparecem se algo falhar nesta execucao; quando tudo funciona, a pasta
    some do site e do repositorio no proximo commit.
    """
    import shutil
    pasta = SAIDA / "diagnostico"
    if pasta.exists():
        shutil.rmtree(pasta, ignore_errors=True)


def main():
    config = yaml.safe_load((RAIZ / "feeds.yml").read_text(encoding="utf-8"))
    dados_ajustes = ajustes.carregar()                 # criterios.yml e fontes.yml
    ajustes.aplicar(config, dados_ajustes, slugify)
    SEGUIDOS["obj"] = ajustes.Seguidos(dados_ajustes.get("autores_seguidos"))
    recorrentes.configurar(dados_ajustes.get("assuntos"), dados_ajustes.get("assuntos_gerais"))
    limpar_diagnostico()
    estado = json.loads(ARQ_ESTADO.read_text()) if ARQ_ESTADO.exists() else {}
    SAIDA.mkdir(exist_ok=True)
    gerados, erros = [], 0
    SITE["base"], SITE["entradas"] = endereco_do_site(config), []
    # v156: rotulos que sao o nome da instituicao (ex.: [UFS]); o titulo do site os usa quando o item
    # foi reaproveitado da rodada anterior e perdeu a marca _inst
    SITE["rotulos_inst"] = {str(e.get("rotulo")) for c in config.get("feeds") or [] for e in como_lista(c.get("urls"))
                            if isinstance(e, dict) and e.get("rotulo_e_instituicao") and e.get("rotulo")}
    SITE["ocultar"] = [str(t) for t in config.get("ocultar") or []]
    FILTRO_OPORT.clear()                                 # v161: lixo das oportunidades
    for chave, valor in (config.get("filtro_oportunidades") or {}).items():
        if chave in ("noticia", "fora_do_perfil", "salvo_se") and valor:
            FILTRO_OPORT[chave] = re.compile(str(valor))
    # v157: filtros de cargo do PCI ja no comeco (servem tambem quando o PCI nao responde)
    for c in config.get("feeds") or []:
        for e in como_lista(c.get("urls")):
            pci = (e.get("pci") or {}) if isinstance(e, dict) else {}
            if pci.get("cargo") and pci.get("cargo_nao"):
                _PCI_FILTROS[pci["cargo"]] = re.compile(pci["cargo_nao"], re.I)

    saude = estado.setdefault("_saude", {})
    SAUDE_DET.clear()
    SAUDE_DET.update(estado.setdefault("_saude_det", {}))
    avisos = estado.setdefault("_avisos", [])
    novos_alertas = []

    ESTADO_ATUAL["estado"] = estado
    condicional.carregar(estado)         # v137: ETag/Last-Modified das paginas (pedidos condicionais)
    google_noticias.carregar(estado)     # v169: enderecos de verdade das noticias do Google Noticias
    try:
        CAMBIO["reais"] = cambio.taxas(estado)
    except Exception as exc:
        print(f"[CAMBIO] {exc}")
    try:
        preparar_pci(config, estado)
    except Exception as exc:
        print(f"[PCI] {exc}")
    try:
        buscar, motivo = previstos.busca_do_dia(estado, config)      # v138: uma busca por dia
        if buscar:
            t0 = time.time()
            PREVISTOS["lista"] = previstos.montar(config, estado, PCI["cliente"], baixar_uma_vez,
                                                  regiao_ok=abrange_nordeste_ou_nacional)
            previstos.guardar_busca(estado, config, PREVISTOS["lista"])
            print(f"[PREVISTOS] busca feita ({motivo}) em {time.time() - t0:.0f} s")
        else:
            PREVISTOS["lista"] = previstos.lista_guardada(estado)
            print(f"[PREVISTOS] lista reaproveitada: {motivo}")
        n = len(estado.get("_previstos_avisos") or [])
        lst = PREVISTOS["lista"]
        print(f"[PREVISTOS] {sum(1 for x in lst if not x.get('saiu') and not x.get('observacao'))} concursos previstos, "
              f"{sum(1 for x in lst if x.get('observacao'))} em observação; {n} avisos dos últimos dias nos feeds")
    except Exception as exc:              # previstos nunca derrubam a rodada
        print(f"[PREVISTOS] falhou: {exc}")
    baixar_tudo_antes([cfg for cfg in config["feeds"]
                       if not cfg.get("juntar") and cfg.get("tipo") != "dou"
                       and pode_pular(cfg, cfg.get("arquivo") or slugify(cfg["nome"]), estado) is None])
    for cfg in config["feeds"]:
        slug = cfg.get("arquivo") or slugify(cfg["nome"])
        if cfg.get("juntar"):
            continue                    # montado depois, com os feeds que ele junta
        idade = pode_pular(cfg, slug, estado)
        if idade is not None:
            print(f"[PULADO] {cfg['nome']}: lido há {idade / 3600:.1f} h; usando a leitura anterior "
                  f"(marque \"Reler todas as páginas\" para forçar)")
            try:
                reaproveitar(cfg, slug, estado)
            except Exception as exc:
                print(f"[PULADO] {cfg['nome']}: não consegui reaproveitar ({exc})")
            gerados.append((cfg["nome"], slug, endereco_principal(cfg), cfg.get("grupo", "Outros")))
            continue
        try:
            if cfg.get("tipo") == "dou":
                itens, problema = processar_dou(cfg, estado)
            else:
                itens, brutos = ler_paginas(cfg)
                # (v134: os avisos de previstos sairam daqui; tem feed proprio, ver escrever_feeds_juntos)
                # Quantos elementos o seletor achou ANTES dos filtros. Zero aqui
                # indica que o site mudou ou bloqueou; zero depois dos filtros e normal.
                problema = None if brutos else "a página não tem mais os itens esperados (o site pode ter mudado de layout)"
        except Exception as exc:  # uma pagina com problema nao derruba as outras
            print(f"[ERRO] {cfg['nome']}: {exc}", file=sys.stderr)
            erros += 1
            itens, problema = None, f"erro ao acessar a página ({str(exc)[:150]})"

        registrar_saude(cfg, slug, problema, saude, avisos, novos_alertas,
                        n=(brutos if cfg.get("tipo") != "dou" and itens is not None and isinstance(brutos, int)
                           else (len(itens) if itens is not None else None)))

        if itens is None:
            if (SAIDA / f"{slug}.xml").exists():
                gerados.append((cfg["nome"], slug, endereco_principal(cfg), cfg.get("grupo", "Outros")))  # mantem o feed anterior
            continue

        if not itens and cfg.get("tipo") == "dou":
            print(f"[OK] {cfg['nome']}: nenhum edital de Física encontrado até agora (normal)")
        elif not itens:
            print(f"[AVISO] {cfg['nome']}: nenhum item passou pelos filtros; "
                  f"confira o seletor {cfg.get('item')!r} e os filtros")
        marcar_presentes(itens)
        if cfg.get("diario"):
            itens = artigos_do_dia(cfg, itens, estado)
            estado_feed = estado.setdefault(slug, {})
            (SAIDA / f"{slug}.xml").write_text(xml_seguro(montar_rss(cfg, itens, estado_feed)), encoding="utf-8")
            gerados.append((cfg["nome"], slug, endereco_principal(cfg), cfg.get("grupo", "Outros")))
            print(f"[OK] {cfg['nome']}: {len(itens)} itens -> docs/{slug}.xml")
            estado.setdefault("_ultima_leitura", {})[slug] = {"quando": time.time(), "cfg": assinatura_cfg(cfg)}
            continue
        if cfg.get("verificar_conteudo") and itens:
            try:
                antes_v = itens
                if cfg.get("aba_por_etiqueta"):
                    # v169: so o que vai para Editais (concurso) passa pela leitura da pagina; pos-doc e bolsa nao
                    for it in itens:
                        if _aba_do_item(cfg, it)[0] != cfg.get("aba"):
                            it["_sem_checagem"] = True
                itens = resumir.verificar_conteudo(itens, cfg, estado)
                ficou = {id(i) for i in itens}
                for it in antes_v:            # v169: o que a leitura da pagina inteira tirou vai para "O que o filtro tirou"
                    res = (estado.get("_conteudo") or {}).get(it["link"])
                    area = "Física" if cfg["verificar_conteudo"].get("fisica") else "Farmácia"
                    if id(it) not in ficou and res and not res.get("ok"):
                        _anotar_corte(cfg, it, "a página inteira não cita " + area)
                    elif id(it) not in ficou and it.get("_nao_abriu"):
                        _anotar_corte(cfg, it, f"a página não abriu nesta rodada e o título não cita {area}; nova tentativa na próxima")
            except Exception as exc:
                # Sem a checagem, o feed encheria de editais sem Fisica (e o leitor
                # nunca os apagaria). Mantem o feed anterior e conta como falha.
                print(f"[CONTEUDO] falhou em {cfg['nome']}: {exc}; feed anterior mantido")
                registrar_saude(cfg, slug, f"não consegui conferir os editais ({str(exc)[:120]})",
                                saude, avisos, novos_alertas)
                if (SAIDA / f"{slug}.xml").exists():
                    gerados.append((cfg["nome"], slug, endereco_principal(cfg), cfg.get("grupo", "Outros")))
                continue
        primeira_vez = not estado.get(slug) and not estado.get("_guids", {}).get(slug)
        novos = atribuir_guids(itens, slug, estado)
        if cfg.get("resumir") and itens:
            try:
                # Itens que este feed ainda nao tinha vem primeiro na fila do resumo.
                resumir.enriquecer(itens, cfg, estado, novos, primeira_vez)
                if cfg.get("local_no_titulo"):           # vaga no exterior: cidade e pais no titulo
                    cache = estado.get("_resumos", {})
                    for it in itens:
                        local = dict(resumir.campos_do_registro(cache.get(it["link"]))).get("Local")
                        if isinstance(local, str) and local and local.lower() not in it["titulo"].lower():
                            it["titulo"] = f"{it['titulo']} · {local}"
                if cfg.get("instituicao_nao_contem"):
                    proibidos = [sem_acento(t) for t in cfg["instituicao_nao_contem"]]
                    cache = estado.get("_resumos", {})

                    def municipal(it):
                        inst = dict(resumir.campos_do_registro(cache.get(it["link"]))).get("Instituição") or ""
                        texto = sem_acento(f"{inst} {it['titulo']}")
                        return any(t in texto for t in proibidos)
                    antes = len(itens)
                    itens = [it for it in itens if not municipal(it)]
                    if antes != len(itens):
                        print(f"[ORGAO] {cfg['nome']}: {antes - len(itens)} itens de órgão municipal saíram do feed")
                if cfg.get("descartar_encerrados"):
                    antes = len(itens)
                    cache = estado.get("_resumos", {})
                    itens = [it for it in itens if not resumir.encerrado(cache.get(it["link"]))]
                    if antes != len(itens):
                        print(f"[ENCERRADOS] {cfg['nome']}: {antes - len(itens)} itens com inscrições "
                              f"já encerradas saíram do feed")
            except Exception as exc:  # resumo nunca derruba o feed
                print(f"[RESUMO] falhou em {cfg['nome']}: {exc}")
        if cfg.get("ranking") and itens:
            try:
                pontuar_itens(itens, cfg["ranking"], cfg.get("ranking_nome", "Afinidade"))
                itens = cortar_afinidade(cfg, itens)
                if not cfg.get("oculto"):
                    guardar_para_site(cfg, itens, estado)
                    itens = [i for i in itens if not i.get("_lixo")]   # v165
            except Exception as exc:  # ranking nunca derruba o feed
                print(f"[RANKING] falhou em {cfg['nome']}: {exc}")
        estado_feed = estado.setdefault(slug, {})
        (SAIDA / f"{slug}.xml").write_text(xml_seguro(montar_rss(cfg, itens, estado_feed)), encoding="utf-8")
        # Esquece itens que sairam da pagina ha muito tempo, para o estado nao crescer sem fim.
        atuais = {it["guid"] for it in itens}
        limite = time.time() - 90 * 86400
        estado[slug] = {k: v for k, v in estado_feed.items() if k in atuais or v > limite}
        mapa = estado["_guids"][slug]
        estado["_guids"][slug] = {k: v for k, v in mapa.items() if v in estado[slug]}
        gerados.append((cfg["nome"], slug, endereco_principal(cfg), cfg.get("grupo", "Outros")))
        print(f"[OK] {cfg['nome']}: {len(itens)} itens -> docs/{slug}.xml")
        estado.setdefault("_ultima_leitura", {})[slug] = {"quando": time.time(), "cfg": assinatura_cfg(cfg)}
        resumir._FONTES.clear()

    for cfg in config["feeds"]:
        if cfg.get("juntar"):
            try:
                gerados.append(montar_juntado(cfg, estado))
            except Exception as exc:
                print(f"[ERRO] {cfg['nome']}: {exc}", file=sys.stderr)
                slug = cfg.get("arquivo") or slugify(cfg["nome"])
                if (SAIDA / f"{slug}.xml").exists():
                    gerados.append((cfg["nome"], slug, endereco_principal(cfg), cfg.get("grupo", "Outros")))
    # Feeds "ocultos" so alimentam um feed juntado: o .xml continua sendo gerado
    # (e o juntado le dele), mas nao aparece no site nem no OPML.
    ocultos = {cfg.get("arquivo") or slugify(cfg["nome"]) for cfg in config["feeds"] if cfg.get("oculto")}
    posicao = {(cfg.get("arquivo") or slugify(cfg["nome"])): i for i, cfg in enumerate(config["feeds"])}
    gerados = sorted((g_ for g_ in gerados if g_[1] not in ocultos), key=lambda g_: posicao.get(g_[1], 999))

    # Remove do controle de saude feeds que sairam do feeds.yml.
    ativos = {cfg.get("arquivo") or slugify(cfg["nome"]) for cfg in config["feeds"]}
    for slug in list(saude):
        if slug not in ativos:
            del saude[slug]
    estado["_saude_det"] = {s: d for s, d in SAUDE_DET.items() if s in ativos}
    del avisos[:-30]   # guarda so os 30 avisos mais recentes
    if novos_alertas:
        ARQ_ALERTA.write_text("\n".join(novos_alertas) + "\n", encoding="utf-8")
        for linha in novos_alertas:
            print(f"[ALERTA] {linha}")
    elif ARQ_ALERTA.exists():
        ARQ_ALERTA.unlink()

    apagar_feeds_antigos(config)
    print(f"[CONDICIONAL] {condicional.resumo()}")
    condicional.salvar(estado)
    google_noticias.salvar(estado)
    ARQ_ESTADO.write_text(json.dumps(estado, indent=1, sort_keys=True))
    if config.get("versao_feeds"):
        VERSAO_ENDERECO["sufixo"] = f"?v={config['versao_feeds']}"
    base = endereco_do_site(config)
    # Horario de Brasilia (UTC-3; o Brasil nao tem horario de verao desde 2019).
    agora_br = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=-3)))
    for velha in SAIDA.glob("*-ranking.html"):     # paginas de ranking antigas (viraram abas)
        velha.unlink()
    artigos = artigos_para_site(estado)
    # itens que apareceram no site pela primeira vez nesta atualizacao ficam em destaque
    visto = estado.get("_visto_site")
    primeira = visto is None
    visto = estado.setdefault("_visto_site", {})
    agora_ts = time.time()
    ja_visto = agora_ts - 21 * 3600      # "visto ha pouco, mas nao e novo" (1a rodada e itens antigos)
    # v163: a lista conferida de especializacoes vira itens do site, fundida com os editais da vigia e do Google
    try:
        SITE["entradas"] = paginas.especializacoes_no_site(SITE["entradas"])
    except Exception as exc:                      # noqa: BLE001 - a lista nunca derruba o site
        print(f"[ESPECIALIZACOES] falhou ao montar a lista: {exc}")
    esp_primeira = not estado.get("_esp_lista")
    estado["_esp_lista"] = 1
    marcar_presentes(SITE["entradas"])
    for e in SITE["entradas"]:
        quando = visto.get(e["guid"])
        if quando is None:
            # v163: na primeira rodada com a lista, os cursos dela nao entram como "novos hoje"
            quando = ja_visto if (primeira or (esp_primeira and e.get("_esp"))) else agora_ts
        elif quando == 0:
            quando = ja_visto            # versao anterior guardava 0: o relogio comeca agora
        visto[e["guid"]] = quando
        e["visto"], e["novo"] = quando, agora_ts - quando < 20 * 3600
    # Sem prazo conhecido, o item nao fica para sempre: sai DIAS_SEM_PRAZO dias depois de
    # aparecer (ou de publicado, se o site diz a data). Acompanhando nunca sai.
    # o mesmo edital em duas abas (ex.: Fisica e Farmacia) usa o mesmo prazo: se uma das entradas
    # achou a data, a outra tambem fica com ela (antes uma saia como "sem prazo" e a outra ficava)
    prazos = {}
    for e in SITE["entradas"]:
        if e.get("fim"):
            prazos.setdefault((e.get("link") or "").split("#")[0], (e["fim"], e.get("inicio")))
    for e in SITE["entradas"]:
        achado = prazos.get((e.get("link") or "").split("#")[0])
        if not e.get("fim") and achado:
            e["fim"] = achado[0]
            e["inicio"] = e.get("inicio") or achado[1]
    restantes = []
    for e in SITE["entradas"]:
        dias = e.get("dias_sem_prazo") or 0
        if not e.get("fim") and dias:
            desde = min(e["visto"], e.get("publicado") or e["visto"])
            e["expira"] = desde + dias * 86400
            # v158: noticia de poucos dias que so apareceu hoje (FAPESQ) nao entra ja "saindo hoje": fica 3 dias.
            # v159: so se for recente (ate 30 dias); antes valia para qualquer data e trouxe noticias de 2019
            if (e.get("publicado") or e["visto"]) > agora_ts - 30 * 86400:
                e["expira"] = max(e["expira"], (e.get("visto") or agora_ts) + 3 * 86400)
            if agora_ts > e["expira"]:
                continue
        restantes.append(e)
    if len(restantes) != len(SITE["entradas"]):
        print(f"[SEM PRAZO] {len(SITE['entradas']) - len(restantes)} itens sem prazo há mais tempo que o limite saíram do site")
    SITE["entradas"] = restantes
    # v151: o que ja estava no site antes de juntar repetidos e tirar links quebrados, e o que o filtro de
    # afinidade cortou, nao volta pela porta dos fundos como "em andamento"
    ja_vistos = {x for e in SITE["entradas"] for x in (e.get("guid"), e.get("ficha"), e.get("link")) if x}
    ja_vistos |= {c["link"] for c in CORTADOS if c.get("link")}
    SITE["entradas"] = links.checar(estado, SITE["entradas"], agora_br, CABECALHOS)   # v149
    SITE["entradas"] = repetidos.juntar(SITE["entradas"])   # v149: mesmo edital de fontes diferentes vira um item
    # guarda por 1 ano (se o item sair do site e continuar na fonte, nao volta como novo)
    estado["_visto_site"] = {k: v for k, v in visto.items() if agora_ts - v < 365 * 86400}
    # v142: so 3 feeds para assinar: Fisica, Farmacia e Artigos do dia (com os avisos do sistema)
    apagar_feeds_retirados(estado)
    juntos_cfg = config.get("feeds_juntos") or FEEDS_JUNTOS_PADRAO
    juntos = escrever_feeds_juntos(estado, base, juntos_cfg)            # v138
    principais = list(juntos)
    artigos_feed = [g_ for g_ in gerados if g_[1] == "artigos-do-dia"]
    avisos_nos_artigos(avisos)
    preparo.provas_dos_itens(SITE["entradas"], estado, PCI["cliente"])
    # v136: documentos sem data (ex.: SIGRH) ganham a data lida no PDF; e cada edital de Fisica e Farmacia
    # ganha a ficha que a aba Acompanhando mostra quando o concurso e seguido no site
    documentos.datar_acompanhando(SITE["entradas"], estado, {"ler": 10})
    fichas.atualizar(SITE["entradas"], estado, PCI["cliente"], seguindo=dados_ajustes.get("seguindo"),
                     em_andamento=(config.get("em_andamento") or []) + (dados_ajustes.get("em_andamento") or []))
    # v138: concurso com inscricoes encerradas e etapas por vir continua na aba, com Seguir, ate o resultado
    andamento = fichas.entradas_em_andamento(estado, SITE["entradas"], ignorar=ja_vistos)
    # v157: concurso em andamento cujos cargos o filtro de cargo tira (ex.: Geografia física em Física) sai
    andamento = [e for e in andamento if not (e.get("cargos") and _so_cargos_barrados(
        None, "Cargos: " + "; ".join(e["cargos"]) + ". "))]
    for e in andamento:
        e["visto"], e["novo"] = e.get("publicado") or time.time(), False
    SITE["entradas"] += andamento
    if andamento:
        print(f"[FICHAS] {len(andamento)} concurso(s) em andamento (inscrições encerradas) continuam no site")
    # v138: um feed por concurso (docs/concurso/<id>.xml); os de concursos que sairam ha mais de
    # FEED_CONCURSO_DIAS dias sao apagados
    try:
        pasta = SAIDA / fichas.PASTA_FEEDS
        pasta.mkdir(exist_ok=True)
        por_concurso = fichas.feeds_por_concurso(estado, base)
        for fid, xml in por_concurso.items():
            (pasta / f"{fid}.xml").write_text(xml_seguro(xml), encoding="utf-8")
        velhos = [a for a in pasta.glob("*.xml") if a.stem not in por_concurso]
        for a in velhos:
            a.unlink()
        print(f"[FICHAS] {len(por_concurso)} feeds por concurso em {fichas.PASTA_FEEDS}/"
              + (f"; {len(velhos)} antigos apagados" if velhos else ""))
    except Exception as exc:              # feed por concurso nunca derruba a rodada
        print(f"[FICHAS] feeds por concurso falharam: {exc}")
    escrever_opml(principais + artigos_feed, base)
    cortados = registrar_cortados(estado, agora_br.date().isoformat())
    ARQ_ESTADO.write_text(json.dumps(estado, indent=1, sort_keys=True))
    atualizado = agora_br.strftime("%d/%m/%Y às %Hh%M")
    paginas.escrever_site(SAIDA, SITE["entradas"], artigos,
                          {"principais": principais + artigos_feed},
                          VERSAO_ENDERECO["sufixo"], atualizado, SITE["base"],
                          recorrentes=recorrentes.atualizar(estado, ARTIGOS_PUXADOS, SITE["entradas"]),
                          preparo=preparo.montar(config, estado, SITE["entradas"], PCI["cliente"], leitura=LEITURA_ORIGEM),
                          saude=dict(SAUDE_DET), arquivo=arquivo.atualizar(estado, SITE["entradas"]),
                          previstos=PREVISTOS["lista"], fichas=fichas.para_site(estado),
                          saude_oficiais=fichas.saude(estado), rodada=resumo_da_rodada(),
                          cortados=cortados)
    marcar_presentes(ARTIGOS_PUXADOS)
    limpeza.faxina(estado, PRESENTES["links"], PRESENTES["guids"])
    condicional.salvar(estado)
    google_noticias.salvar(estado)
    ARQ_ESTADO.write_text(json.dumps(estado, indent=1, sort_keys=True))
    # Falha o job so se TODAS as paginas falharem (assim o GitHub avisa por e-mail).
    if gerados == [] and erros:
        sys.exit(1)


if __name__ == "__main__":
    main()
