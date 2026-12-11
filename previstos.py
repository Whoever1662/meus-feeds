"""Concursos previstos (aba Física > Previstos).

A lista fica em feeds.yml, no bloco "previstos". Cada linha:

    - nome: "SED-MS (rede estadual)"
      aba: concursos | farmacia                    (aba do site; padrao: concursos = Fisica)
      tipo: escola | universidade | instituto | militar | nacional | saude | federal | pericia
      situacao: edital | autorizado | recursos | anunciado | encerrado
      resumo: "2 mil vagas de professor; Física entre as áreas"
      exigencia: "Licenciatura em Física"          (opcional)
      quando: "edital adiado; nova data a confirmar" (opcional)
      link: "https://..."                           (opcional, fonte oficial ou notícia)
      noticias: "concurso SED MS professores"       (busca no Google Notícias; opcional)
      pci: "SED MS"                                 (procura edital aberto no PCI; opcional)
      atualizado: "2026-12-11"                      (quando você conferiu a linha)

Mudancas viram avisos no feed da aba (feed com "avisos_previstos: <aba>"; true = concursos), por 7 dias:
  - a situacao mudou (na linha do feeds.yml ou porque o PCI achou o edital);
  - saiu noticia nova sobre o concurso (no maximo 1 por concurso a cada 12 h).
Na primeira vez que uma linha e vista, nada vira aviso (so registra o que ja existe).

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
DIAS_AVISO = 7
_ROTULO = {"edital": "edital publicado", "autorizado": "autorizado", "recursos": "cargos liberados",
           "anunciado": "anunciado", "encerrado": "encerrado"}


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
    avisos = estado.setdefault("_previstos_avisos", [])
    agora = time.time()
    saida = []

    def avisar(titulo, link, texto, chave, aba):
        if link and not any(a["k"] == chave for a in avisos):
            avisos.append({"t": titulo, "l": link, "x": texto, "d": agora, "k": chave, "a": aba})
    for x in linhas:
        nome = str(x["nome"])
        aba = str(x.get("aba") or "concursos")
        c = cache.get(nome) or {}
        if agora - c.get("q", 0) > CACHE_H * 3600:
            novo = {"q": agora, "s": c.get("s"), "v": c.get("v")}
            if x.get("noticias"):
                novo["n"] = _noticias(str(x["noticias"]), baixar)
                if novo["n"] is None:              # falhou: mantem as de antes
                    novo["n"] = c.get("n") or []
                vistos = set(novo["v"] or [])
                if novo["v"] is not None:          # ja conhecia esta linha: o que nao viu e novidade
                    for n in [n for n in novo["n"] if n["l"] not in vistos][:1]:
                        avisar(f"[Previsto] {nome}: nova notícia", n["l"],
                               f"{n['t']}" + (f" ({n['f']})" if n.get("f") else ""), "n:" + n["l"], aba)
                novo["v"] = sorted(vistos | {n["l"] for n in novo["n"]})[-60:]
            if x.get("pci"):
                achado = _no_pci(cliente_pci, str(x["pci"]))
                novo["p"] = c.get("p") if achado is None else achado
            c = novo
            cache[nome] = c
        item = dict(x)
        item["situacao"] = str(x.get("situacao") or "anunciado")
        item["aba"] = aba
        item["noticias_achadas"] = c.get("n") or []
        item["pci_achado"] = c.get("p") or None
        if item["pci_achado"]:
            item["situacao"] = "edital"
        antes = c.get("s")
        if antes and antes != item["situacao"]:
            pci = item["pci_achado"] or {}
            if pci:
                titulo = f"[Previsto] {nome}: " + ("edital encontrado, abre em breve" if pci.get("em_breve")
                                                    else "edital encontrado, inscrições abertas")
                texto = (f"{pci.get('titulo') or ''}. Inscrições de {_br(pci.get('inicio'))} a {_br(pci.get('fim'))}."
                         + (f" {pci['vagas']}." if pci.get("vagas") else ""))
            else:
                titulo = f"[Previsto] {nome}: agora {_ROTULO.get(item['situacao'], item['situacao'])}"
                texto = f"Situação mudou de {_ROTULO.get(antes, antes)} para " \
                        f"{_ROTULO.get(item['situacao'], item['situacao'])}. {x.get('resumo') or ''}"
            link = pci.get("link") or x.get("link") or ""
            avisar(titulo, (link + "#" if link else "") and f"{link}#previsto-{item['situacao']}",
                   texto.strip(), f"s:{nome}:{item['situacao']}", aba)
        c["s"] = item["situacao"]
        if c.get("v") is None and "n" in c:
            c["v"] = [n["l"] for n in c.get("n") or []]
        cache[nome] = c
        saida.append(item)
    for velho in [k for k in cache if k not in {str(x["nome"]) for x in linhas}]:
        del cache[velho]
    avisos[:] = [a for a in avisos if agora - a["d"] < DIAS_AVISO * 86400]
    saida.sort(key=lambda i: (ORDEM.get(i["situacao"], 5), i.get("tipo") or "", i["nome"]))
    return saida


def _br(iso):
    try:
        return time.strftime("%d/%m/%Y", time.strptime(str(iso), "%Y-%m-%d"))
    except (TypeError, ValueError):
        return "?"


def itens_de_aviso(estado, aba="concursos"):
    """Avisos dos ultimos dias da aba, no formato de item de feed."""
    saida = []
    for a in estado.get("_previstos_avisos") or []:
        if (a.get("a") or "concursos") != aba:
            continue
        saida.append({"titulo": a["t"], "link": a["l"], "descricao": a["x"], "data": a["d"],
                      "_origem": "Previsto", "_inst": "", "_exigir": None, "_sem_checagem": True,
                      "_sem_resumo": True, "_previsto": True})
    return sorted(saida, key=lambda i: -i["data"])
