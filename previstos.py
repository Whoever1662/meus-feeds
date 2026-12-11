"""Concursos previstos (aba Física > Previstos).

A lista fica em feeds.yml, no bloco "previstos". Cada linha:

    - nome: "SED-MS (rede estadual)"
      tipo: escola | universidade | instituto | militar | nacional
      situacao: edital | autorizado | recursos | anunciado | encerrado
      resumo: "2 mil vagas de professor; Física entre as áreas"
      exigencia: "Licenciatura em Física"          (opcional)
      quando: "edital adiado; nova data a confirmar" (opcional)
      link: "https://..."                           (opcional, fonte oficial ou notícia)
      noticias: "concurso SED MS professores"       (busca no Google Notícias; opcional)
      pci: "SED MS"                                 (procura edital aberto no PCI; opcional)
      atualizado: "2026-12-11"                      (quando você conferiu a linha)

A cada rodada o sistema:
  - busca as 3 notícias mais recentes de cada linha (cache de 12 h);
  - pergunta ao serviço oficial do PCI se já há edital aberto ou prestes a abrir
    (cache de 12 h). Se houver, a linha sobe para "edital no PCI" com o link e as datas.
"""
import re
import time
import unicodedata
import urllib.parse
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

ORDEM = {"edital": 0, "autorizado": 1, "recursos": 2, "anunciado": 3, "encerrado": 9}
CACHE_H = 12


def _noticias(busca, baixar):
    url = ("https://news.google.com/rss/search?hl=pt-BR&gl=BR&ceid=BR:pt-419&q="
           + urllib.parse.quote(f"{busca} when:90d"))
    try:
        raiz = ET.fromstring(baixar(url).content)
    except Exception as exc:                       # noqa: BLE001 - noticia e acessorio
        print(f"[PREVISTOS] notícias de '{busca}' indisponíveis: {str(exc)[:80]}")
        return None
    saida = []
    for it in raiz.iter("item"):
        titulo = (it.findtext("title") or "").strip()
        link = (it.findtext("link") or "").strip()
        try:
            quando = parsedate_to_datetime(it.findtext("pubDate") or "").timestamp()
        except (TypeError, ValueError):
            quando = 0
        fonte = (it.findtext("source") or "").strip()
        if titulo and link:
            if fonte and titulo.endswith(" - " + fonte):
                titulo = titulo[: -len(fonte) - 3]
            saida.append({"t": titulo, "l": link, "d": quando, "f": fonte})
    saida.sort(key=lambda x: -x["d"])
    return saida[:3]


def _sem_acento(txt):
    return unicodedata.normalize("NFKD", str(txt)).encode("ascii", "ignore").decode().lower()


def _no_pci(cliente, termo):
    if cliente is None or cliente.ok is False:
        return None
    r = cliente.chamar("pesquisar_concursos", termo=termo)
    if r is None:
        return None
    palavras = _sem_acento(termo).split()
    for c in r.get("data") or []:
        d = c.get("datas") or {}
        texto = _sem_acento(f"{c.get('titulo') or ''} {(c.get('noticia') or {}).get('titulo') or ''}")
        if not all(re.search(rf"\b{re.escape(w)}\b", texto) for w in palavras):
            continue                       # busca livre do PCI e larga: exige todas as palavras no titulo
        if d.get("aberto") or d.get("em_breve"):
            n = c.get("noticia") or {}
            return {"titulo": n.get("titulo") or c.get("titulo") or termo, "link": n.get("link") or "",
                    "inicio": d.get("inicio"), "fim": d.get("fim"), "em_breve": bool(d.get("em_breve")),
                    "vagas": c.get("vagas_salario") or ""}
    return {}


def montar(config, estado, cliente_pci, baixar):
    """Lista pronta para a pagina, na ordem: edital, autorizado, recursos, anunciado."""
    linhas = [x for x in config.get("previstos") or [] if isinstance(x, dict) and x.get("nome")]
    cache = estado.setdefault("_previstos", {})
    agora = time.time()
    saida = []
    for x in linhas:
        nome = str(x["nome"])
        c = cache.get(nome) or {}
        if agora - c.get("q", 0) > CACHE_H * 3600:
            novo = {"q": agora}
            if x.get("noticias"):
                novo["n"] = _noticias(str(x["noticias"]), baixar)
                if novo["n"] is None:              # falhou: mantem as de antes
                    novo["n"] = c.get("n") or []
            if x.get("pci"):
                achado = _no_pci(cliente_pci, str(x["pci"]))
                novo["p"] = c.get("p") if achado is None else achado
            c = novo
            cache[nome] = c
        item = dict(x)
        item["situacao"] = str(x.get("situacao") or "anunciado")
        item["noticias_achadas"] = c.get("n") or []
        item["pci_achado"] = c.get("p") or None
        if item["pci_achado"]:
            item["situacao"] = "edital"
        saida.append(item)
    for velho in [k for k in cache if k not in {str(x["nome"]) for x in linhas}]:
        del cache[velho]
    saida.sort(key=lambda i: (ORDEM.get(i["situacao"], 5), i.get("tipo") or "", i["nome"]))
    return saida
