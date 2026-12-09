#!/usr/bin/env python3
"""Gera feeds RSS a partir de paginas web usando seletores CSS.

Le a lista de paginas em feeds.yml, extrai os itens de cada uma e grava
um arquivo RSS por pagina em docs/, alem de um docs/index.html com os links.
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
from pathlib import Path
from urllib.parse import parse_qs, urljoin, urlparse
from xml.sax.saxutils import escape, quoteattr

import requests
import yaml
from bs4 import BeautifulSoup

RAIZ = Path(__file__).resolve().parent
SAIDA = RAIZ / "docs"
ARQ_ESTADO = SAIDA / "estado.json"
MAX_ITENS = 60
FALHAS_PARA_ALERTA = 6   # execucoes seguidas sem dados antes de avisar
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
    return re.sub(r"\s+", " ", texto or "").strip()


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


def passa_filtros(texto, cfg):
    t = sem_acento(texto)
    contem = [sem_acento(p) for p in como_lista(cfg.get("contem"))]
    if contem and not any(p in t for p in contem):
        return False
    # Termos em "ignorar" sao apagados antes de aplicar "nao_contem"; assim
    # "pos-doutorado" nao e barrado por "doutorado".
    t_excl = t
    for termo in como_lista(cfg.get("ignorar")):
        t_excl = t_excl.replace(sem_acento(termo), " ")
    if any(sem_acento(p) in t_excl for p in como_lista(cfg.get("nao_contem"))):
        return False
    # "excluir_se_apenas": exclui o item so se, tirando o termo, nao sobrar
    # nenhuma das palavras de "salvo_se_tiver". Ex.: descarta "Educacao Fisica"
    # sozinha, mas mantem "Professor de Fisica e de Educacao Fisica".
    for regra in como_lista(cfg.get("excluir_se_apenas")):
        termo = sem_acento(regra["termo"])
        if termo in t:
            resto = t.replace(termo, " ")
            if not any(sem_acento(s) in resto for s in como_lista(regra.get("salvo_se_tiver"))):
                return False
    if cfg.get("ano_atual_ou_seguinte"):
        ano = datetime.date.today().year
        if not re.search(rf"\b({ano}|{ano + 1})\b", t):
            return False
    return True


def selecionar(sopa, cfg):
    """Aceita um seletor ou uma lista; usa o primeiro que encontrar algo."""
    for seletor in como_lista(cfg["item"]):
        blocos = sopa.select(seletor)
        if blocos:
            return blocos
    return []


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

        titulo = ""
        if cfg.get("titulo"):
            el_tit = bloco.select_one(cfg["titulo"])
            titulo = limpar(el_tit.get_text(" ")) if el_tit else ""
        if not titulo and el_link is not None and cfg.get("titulo_atributo"):
            titulo = limpar(el_link.get(cfg["titulo_atributo"], ""))
        if not titulo:
            titulo = limpar((el_link or bloco).get_text(" "))

        contexto = texto_contexto(bloco, cfg.get("contexto"))
        if cfg.get("descricao"):
            el_desc = bloco.select_one(cfg["descricao"])
            descricao = limpar(el_desc.get_text(" ")) if el_desc else ""
        elif cfg.get("contexto") == "auto" and contexto != titulo:
            descricao = contexto
        else:
            descricao = ""

        if not titulo or len(titulo) < 4:
            # Links sem texto (imagens) so servem se outro link igual trouxer o titulo.
            titulo = ""
        if not passa_filtros(f"{titulo} {contexto} {descricao}", cfg):
            continue
        if any(sem_acento(p) in sem_acento(titulo) for p in como_lista(cfg.get("titulo_nao_contem"))):
            continue

        anterior = por_link.get(link)
        if anterior is None or len(titulo) > len(anterior["titulo"]):
            data = data_no_texto(contexto) if cfg.get("data_no_texto") else None
            por_link[link] = {"titulo": titulo, "link": link, "descricao": descricao, "data": data}

    itens = [it for it in por_link.values() if it["titulo"]]
    return itens[:MAX_ITENS]


def id_item(it):
    return hashlib.sha1(f'{it["link"]}|{it["titulo"]}'.encode()).hexdigest()[:16]


def montar_rss(cfg, itens, estado_feed):
    agora = time.time()
    entradas = []
    for ordem, it in enumerate(itens):
        guid = id_item(it)
        # Itens novos na mesma execucao recebem segundos decrescentes, para o
        # leitor manter a ordem da pagina (o primeiro da pagina e o mais novo).
        primeira_vez = estado_feed.setdefault(guid, agora - ordem)
        if it.get("data"):
            # data publicada no proprio site; nao pode ser no futuro
            primeira_vez = min(it["data"], agora)
        entradas.append((primeira_vez, guid, it))
    entradas.sort(key=lambda e: e[0], reverse=True)

    partes = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<rss version="2.0"><channel>',
        f"<title>{escape(cfg['nome'])}</title>",
        f"<link>{escape(cfg['url'])}</link>",
        f"<description>{escape(cfg.get('descricao_feed', 'Feed gerado de ' + cfg['url']))}</description>",
        f"<lastBuildDate>{email.utils.formatdate(agora, usegmt=True)}</lastBuildDate>",
    ]
    for quando, guid, it in entradas:
        partes += [
            "<item>",
            f"<title>{escape(it['titulo'])}</title>",
            f"<link>{escape(it['link'])}</link>",
            f'<guid isPermaLink="false">{guid}</guid>',
            f"<pubDate>{email.utils.formatdate(quando, usegmt=True)}</pubDate>",
        ]
        if it["descricao"]:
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


def escrever_opml(gerados, base):
    """Grava docs/feeds.opml com todos os feeds, uma pasta por grupo."""
    blocos = []
    for grupo, feeds in agrupar(gerados).items():
        linhas = [
            f'      <outline type="rss" text={quoteattr(nome)} title={quoteattr(nome)} '
            f'xmlUrl={quoteattr(base + slug + ".xml")} htmlUrl={quoteattr(url)}/>'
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


def registrar_saude(cfg, slug, problema, saude, avisos, novos_alertas):
    """Conta execucoes seguidas com problema e gera avisos na hora certa.

    Avisa uma vez quando o feed chega a FALHAS_PARA_ALERTA execucoes seguidas
    com problema, e de novo quando ele volta a funcionar.
    """
    agora = time.time()
    falhas = saude.get(slug, 0)
    if problema:
        falhas += 1
        saude[slug] = falhas
        if falhas == FALHAS_PARA_ALERTA:
            msg = (f"{cfg['nome']}: {FALHAS_PARA_ALERTA} execuções seguidas sem dados; "
                   f"{problema}.")
            avisos.append({"quando": agora, "titulo": f"Problema: {cfg['nome']}",
                           "descricao": msg + f" Página: {cfg['url']}", "link": cfg["url"]})
            novos_alertas.append(msg)
    else:
        if falhas >= FALHAS_PARA_ALERTA:
            avisos.append({"quando": agora, "titulo": f"Voltou a funcionar: {cfg['nome']}",
                           "descricao": f"{cfg['nome']} voltou a trazer dados normalmente.",
                           "link": cfg["url"]})
        saude[slug] = 0


def escrever_avisos(avisos):
    """Feed docs/avisos.xml com os avisos de problema e recuperacao."""
    agora = time.time()
    partes = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<rss version="2.0"><channel>',
        "<title>Avisos do sistema</title>",
        f"<link>{escape(repo_url() or 'https://github.com')}</link>",
        "<description>Avisa quando algum feed para de funcionar ou volta ao normal</description>",
        f"<lastBuildDate>{email.utils.formatdate(agora, usegmt=True)}</lastBuildDate>",
    ]
    for av in sorted(avisos, key=lambda a: a["quando"], reverse=True):
        guid = hashlib.sha1(f'{av["titulo"]}|{av["quando"]}'.encode()).hexdigest()[:16]
        partes += [
            "<item>",
            f"<title>{escape(av['titulo'])}</title>",
            f"<link>{escape(av.get('link', ''))}</link>",
            f'<guid isPermaLink="false">{guid}</guid>',
            f"<pubDate>{email.utils.formatdate(av['quando'], usegmt=True)}</pubDate>",
            f"<description>{escape(av['descricao'])}</description>",
            "</item>",
        ]
    partes.append("</channel></rss>")
    (SAIDA / "avisos.xml").write_text("\n".join(partes) + "\n", encoding="utf-8")


def main():
    config = yaml.safe_load((RAIZ / "feeds.yml").read_text(encoding="utf-8"))
    estado = json.loads(ARQ_ESTADO.read_text()) if ARQ_ESTADO.exists() else {}
    SAIDA.mkdir(exist_ok=True)
    gerados, erros = [], 0

    saude = estado.setdefault("_saude", {})
    avisos = estado.setdefault("_avisos", [])
    novos_alertas = []

    for cfg in config["feeds"]:
        slug = cfg.get("arquivo") or slugify(cfg["nome"])
        try:
            resp = requests.get(cfg["url"], headers=CABECALHOS, timeout=40)
            resp.raise_for_status()
            resp.encoding = resp.apparent_encoding or resp.encoding
            itens = extrair_itens(resp.text, cfg)
            # Quantos elementos o seletor achou ANTES dos filtros. Zero aqui
            # indica que o site mudou ou bloqueou; zero depois dos filtros e normal.
            brutos = len(selecionar(BeautifulSoup(resp.text, "html.parser"), cfg))
            problema = None if brutos else "a página não tem mais os itens esperados (o site pode ter mudado de layout)"
        except Exception as exc:  # uma pagina com problema nao derruba as outras
            print(f"[ERRO] {cfg['nome']}: {exc}", file=sys.stderr)
            erros += 1
            itens, problema = None, f"erro ao acessar a página ({str(exc)[:150]})"

        registrar_saude(cfg, slug, problema, saude, avisos, novos_alertas)

        if itens is None:
            if (SAIDA / f"{slug}.xml").exists():
                gerados.append((cfg["nome"], slug, cfg["url"], cfg.get("grupo", "Outros")))  # mantem o feed anterior
            continue

        if not itens:
            print(f"[AVISO] {cfg['nome']}: nenhum item passou pelos filtros; "
                  f"confira o seletor {cfg['item']!r} e os filtros")
        estado_feed = estado.setdefault(slug, {})
        (SAIDA / f"{slug}.xml").write_text(montar_rss(cfg, itens, estado_feed), encoding="utf-8")
        # Esquece itens que sairam da pagina ha muito tempo, para o estado nao crescer sem fim.
        atuais = {id_item(it) for it in itens}
        limite = time.time() - 90 * 86400
        estado[slug] = {k: v for k, v in estado_feed.items() if k in atuais or v > limite}
        gerados.append((cfg["nome"], slug, cfg["url"], cfg.get("grupo", "Outros")))
        print(f"[OK] {cfg['nome']}: {len(itens)} itens -> docs/{slug}.xml")
        time.sleep(2)  # educacao com os servidores (varias paginas do mesmo site)

    # Remove do controle de saude feeds que sairam do feeds.yml.
    ativos = {cfg.get("arquivo") or slugify(cfg["nome"]) for cfg in config["feeds"]}
    for slug in list(saude):
        if slug not in ativos:
            del saude[slug]
    del avisos[:-30]   # guarda so os 30 avisos mais recentes
    escrever_avisos(avisos)
    gerados.insert(0, ("Avisos do sistema", "avisos", repo_url(), "Sistema"))
    if novos_alertas:
        ARQ_ALERTA.write_text("\n".join(novos_alertas) + "\n", encoding="utf-8")
        for linha in novos_alertas:
            print(f"[ALERTA] {linha}")
    elif ARQ_ALERTA.exists():
        ARQ_ALERTA.unlink()

    ARQ_ESTADO.write_text(json.dumps(estado, indent=1, sort_keys=True))
    base = endereco_do_site(config)
    escrever_opml(gerados, base)
    secoes = "\n".join(
        f"<h2>{escape(grupo)}</h2>\n<ul>\n"
        + "\n".join(f'<li><a href="{slug}.xml">{escape(nome)}</a></li>' for nome, slug, _ in feeds)
        + "\n</ul>"
        for grupo, feeds in agrupar(gerados).items()
    )
    (SAIDA / "index.html").write_text(
        "<!DOCTYPE html><html lang='pt-BR'><meta charset='utf-8'>"
        "<title>Meus feeds</title><h1>Meus feeds</h1>"
        "<p><a href='feeds.opml' download='meus-feeds.opml'>"
        "Baixar todos os feeds (OPML)</a>, para importar de uma vez no leitor de RSS.</p>"
        f"\n{secoes}\n</html>\n",
        encoding="utf-8",
    )
    # Falha o job so se TODAS as paginas falharem (assim o GitHub avisa por e-mail).
    if gerados == [] and erros:
        sys.exit(1)


if __name__ == "__main__":
    main()
