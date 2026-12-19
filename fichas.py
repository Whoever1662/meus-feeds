"""Fichas dos concursos (v136): o que a aba Acompanhando mostra quando voce segue um concurso.

Para CADA edital das abas Fisica e Farmacia, o sistema junta de antemao, a cada rodada e dentro de
um limite de downloads:
    - as datas do resumo do edital (inscricoes, isencao, prova, resultado) e as do PCI;
    - o cronograma lido no proprio edital (e nas retificacoes que aparecerem), com nome de cada etapa;
    - os documentos da pagina oficial (edital, retificacoes, resultados...), cada um com a data
      achada no titulo, na linha da tabela, no endereco ou no proprio PDF;
    - os topicos do conteudo programatico, quando o edital traz o programa;
    - as provas anteriores do PCI (as mesmas do cartao).
Assim, ao tocar em "Seguir" no site, a ficha ja esta pronta. Quem segue o que fica so no navegador
(localStorage): o sistema nao sabe o que voce segue, por isso prepara a ficha de todos.

Limites: no maximo DOWNLOADS_POR_RODADA leituras por rodada (paginas e PDFs, com a pausa por site do
resumir); ficha de concurso ainda na lista e revista a cada REVER_LISTADO_DIAS; a que saiu da lista,
a cada REVER_FORA_DIAS ate 60 dias depois da ultima etapa; a ficha some GUARDAR_DIAS depois de o
concurso sair da lista. Paginas do PCI e do Google Noticias nao sao abertas (o PCI so pelo servico MCP).
"""
import datetime
import hashlib
import re
import time
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup

import condicional
import documentos
import preparo
import resumir

ABAS = ("concursos", "farmacia")
DOWNLOADS_POR_RODADA = 14
DOCS_NOVOS_POR_FICHA = 3          # documentos novos lidos por ficha em cada revisao (data e cronograma)
REVER_LISTADO_DIAS = 3
REVER_FORA_DIAS = 7
GUARDAR_DIAS = 240
MOSTRAR_DIAS = 150                # ficha de concurso que saiu da lista ha mais tempo nao vai para o site...
MAX_NO_SITE = 220                 # ...e o site leva no maximo tantas fichas
MAX_DOCS = 40
NAO_ABRIR = ("pciconcursos.com.br", "news.google.", "google.com")
# v137: documento novo com um destes nomes, numa ficha ja conferida antes, vira aviso
_ALERTA_DOC = re.compile(r"retifica|errata|aditivo|adendo|alteracao|altera |cronograma|calendario|"
                         r"suspens|cancelad|adiad|prorroga|nova data", re.I)
ALERTAS_MAX = 8
ALERTAS_DIAS = 45                 # o aviso fica no site (e no feed dos seguidos) por tanto tempo
FALHAS_PARA_SAUDE = 3             # pagina oficial que falha tantas revisoes seguidas aparece na saude


_NAO_E_O_EDITAL = re.compile(r"retifica|errata|aditivo|adendo|resultado|convoca|homolog|gabarito|recurso|"
                             r"nota\b|comunicado|aviso|ensalamento|local de prova|barema")


def _e_edital(titulo):
    """O documento e o proprio edital (e nao uma retificacao ou resultado que cita o edital)."""
    t = resumir.sem_acento(titulo or "").lower()
    return bool(re.search(r"edital|abertura", t)) and not _NAO_E_O_EDITAL.search(t)


def _alertar(f, texto, link, agora):
    """Guarda um aviso na ficha (sem repetir o mesmo)."""
    lista = f.setdefault("alertas", [])
    if any(a.get("n") == texto and a.get("l") == link for a in lista):
        return
    lista.insert(0, {"t": round(agora), "n": texto[:160], "l": link or ""})
    del lista[ALERTAS_MAX:]
_DOC_HREF = re.compile(r"\.pdf\b|edital|retifica|resultado|convoca|gabarito|cronograma|homologa|comunicado|"
                       r"aviso|/nota|anexo|calendario|errata|aditivo|/arquivo|download", re.I)
_DOC_TEXTO = re.compile(r"edital|retifica|resultado|convoca|gabarito|cronograma|homologa|comunicado|aviso|"
                        r"nota|anexo|calendario|errata|aditivo|programa|ensalamento|local de prova|barema")
_NAO_DOC = re.compile(r"facebook|twitter|whatsapp|linkedin|instagram|youtube|mailto:|javascript:|#$|login|"
                      r"cadastr|area do candidato|recuperar senha|fale conosco", re.I)
_BAIXAR = re.compile(r"^(?:baixar(?: o)? arquivo(?: de| do| da)?|download(?: do arquivo)?|clique (?:aqui )?para "
                     r"(?:baixar|acessar))\s*[:\-–]?\s*", re.I)
_GENERICO = re.compile(r"^\W*(?:download|baixar|clique aqui|aqui|pdf|arquivo|link|acesse|ver|visualizar)\W*$", re.I)
_CAMPOS_RESUMO = ("Instituição", "Cargo e vagas", "Remuneração", "Etapas", "Local da prova", "Banca")
_CAMPOS_DATA = (("Isenção da taxa", "Fim do pedido de isenção"), ("Data da prova", "Prova"),
                ("Resultado final", "Resultado final"))


def _pode_abrir(link):
    host = urlsplit(link or "").netloc.lower()
    return bool(host) and urlsplit(link).scheme in ("http", "https") and not any(h in host for h in NAO_ABRIR)


def _contexto(a):
    """Texto da linha da tabela (ou do item da lista) onde esta o link: e ali que a data costuma estar."""
    el = a
    for _ in range(4):
        el = el.parent
        if el is None or el.name in ("body", "html", "[document]"):
            break
        if el.name in ("tr", "li", "p", "dd", "article") or (el.name == "div" and len(el.get_text(" ")) < 400):
            texto = resumir.limpar(el.get_text(" "))
            if len(texto) < 500:
                return texto
    return ""


def documentos_da_pagina(html_pagina, base, seletor=None):
    """[{t, l, d}] dos documentos que a pagina oficial lista (titulo, link, data ou None).
    v138: "seletor" (opcional, da lista seguindo fixa) diz quais links sao os documentos."""
    sopa = BeautifulSoup(html_pagina or "", "html.parser")
    for lixo in sopa(["script", "style", "noscript", "nav", "header", "footer"]):
        lixo.decompose()
    vistos, saida = set(), []
    candidatos = None
    if seletor:
        try:
            candidatos = [a for a in sopa.select(seletor) if a.name == "a" and a.get("href")]
        except Exception:
            candidatos = None
    for a in (candidatos if candidatos else sopa.find_all("a", href=True)):
        href = a["href"].strip()
        if not href or _NAO_DOC.search(href):
            continue
        link = urljoin(base, href)
        titulo = resumir.limpar(a.get("title") or "") or resumir.limpar(a.get_text(" "))
        titulo = _BAIXAR.sub("", titulo).strip()
        ctx = _contexto(a)
        if not titulo or _GENERICO.match(resumir.sem_acento(titulo)):
            titulo = ctx[:140]
        t_norm = resumir.sem_acento(titulo).lower()
        if not candidatos and not (_DOC_HREF.search(href) and (href.lower().split("?")[0].endswith(".pdf")
                                                                or _DOC_TEXTO.search(t_norm))):
            continue
        if len(titulo) < 4 or _NAO_DOC.search(t_norm) or link.split("#")[0] in vistos or link == base:
            continue
        vistos.add(link.split("#")[0])
        saida.append({"t": resumir.cortar(titulo, 140), "l": link,
                      "d": documentos.data_auto(titulo, ctx, link)})
        if len(saida) >= MAX_DOCS:
            break
    return saida


def _datas_do_item(e):
    """[(ts, nome, fonte)] das datas que o cartao ja traz (resumo do edital e PCI)."""
    reg = e.get("registro")
    saida = []
    if e.get("inicio"):
        saida.append((e["inicio"], "Início das inscrições", "resumo"))
    if e.get("fim"):
        saida.append((e["fim"], "Fim das inscrições", "resumo"))
    for campo, nome in _CAMPOS_DATA:
        d = resumir.data_do_campo(reg, campo)
        if d:
            saida.append((d[0], nome, "resumo"))
    # v156: data de anos atras (lei ou resolucao citada no edital) nao e etapa do concurso
    return [x for x in saida if x[0] and x[0] > time.time() - 2 * 365 * 86400]


def _resumo(e):
    campos = dict(resumir.campos_do_registro(e.get("registro")))
    saida = []
    for r in _CAMPOS_RESUMO:
        v = campos.get(r)
        if isinstance(v, list):
            v = "; ".join(str(x) for x in v[:3])
        if v:
            saida.append([r, resumir.cortar(resumir.sem_enfeites(str(v)), 220)])
    if e.get("pci_vagas"):
        saida.append(["Vagas (PCI)", resumir.cortar(str(e["pci_vagas"]), 120)])
    return saida


def _etapas_da_ficha(f):
    """v138: etapas escritas na configuracao (lista seguindo) + datas do resumo + cronograma lido no edital.
    As da configuracao vem primeiro: no mesmo dia vale o nome do edital, e retificacao com etapa de mesmo
    nome troca a data."""
    return _juntar_etapas([tuple(x) for x in f.get("etapas_secret") or []]
                          + [tuple(x) for x in (f.get("datas") or []) + (f.get("cron") or [])])


def _ultima_etapa(f):
    return max([x[0] for x in (f.get("cron") or []) + (f.get("datas") or []) + (f.get("etapas_secret") or [])] or [0])


def _juntar_etapas(listas):
    """Uma lista so, em ordem; no mesmo dia, fica o nome mais descritivo (cronograma vale mais que resumo)."""
    por_dia = {}
    peso = {"cronograma": 3, "documento": 2, "secret": 2, "resumo": 1, "pci": 1}
    # retificacao: etapa de mesmo nome num documento posterior troca a data (a lista vem em ordem:
    # resumo, edital e depois os documentos do mais antigo ao mais novo)
    ultima = {}
    for i, (ts, nome, fonte) in enumerate(listas):
        if fonte == "documento":
            ultima[re.sub(r"\W", "", resumir.sem_acento(nome).lower())] = i
    listas = [x for i, x in enumerate(listas)
              if ultima.get(re.sub(r"\W", "", resumir.sem_acento(x[1]).lower()), i) <= i]
    for ts, nome, fonte in listas:
        nome = documentos.limpar_nome_etapa(nome) or "Etapa"
        if not ts:
            continue
        dia = datetime.datetime.fromtimestamp(ts, documentos.FUSO).date()
        chave = (dia, resumir.sem_acento(nome).lower()[:14])
        atual = por_dia.get(chave)
        if atual is None or peso.get(fonte, 0) > peso.get(atual[2], 0):
            por_dia[chave] = (ts, nome, fonte)
    juntas = sorted(por_dia.values())
    # mesmo dia, nomes diferentes mas um e o generico do resumo ("Prova") e o outro o do cronograma: tira o generico
    limpas = []
    for x in juntas:
        if x[2] == "resumo" and any(y[2] in ("cronograma", "documento") and abs(y[0] - x[0]) < 86400 for y in juntas):
            continue
        # v163: no dia de uma etapa escrita na configuracao, vale o nome dela ("Resultado da prova objetiva", nao
        # o "Prova" que a leitura de um comunicado achou no mesmo dia)
        if x[2] != "secret" and any(y[2] == "secret" and abs(y[0] - x[0]) < 86400 for y in juntas):
            continue
        limpas.append(x)
    # v163: com muitas etapas, cortar no comeco deixava de fora as que ainda vem (SEDUC-CE: 41 datas no cronograma,
    # e o resultado de 22/12 da configuracao sumia; o Seguindo dizia "etapas ja passaram"). Ficam todas as que
    # vem e, no espaco que sobra, as mais recentes das que ja passaram.
    if len(limpas) > documentos.MAX_ETAPAS:
        corte = time.time() - 86400
        futuras = [x for x in limpas if x[0] >= corte]
        passadas = [x for x in limpas if x[0] < corte]
        sobra = max(0, documentos.MAX_ETAPAS - len(futuras))
        limpas = (passadas[-sobra:] if sobra else []) + futuras[:documentos.MAX_ETAPAS]
    return limpas


def _aprofundar(f, estado, orcamento, baixar, log):
    """Abre a pagina do concurso, lista os documentos e le o edital (cronograma e programa)."""
    link = f.get("link")
    pagina_docs, texto_edital, fonte_edital = [], "", ""
    ja_conferida = bool(f.get("q")) and not f.get("erro")
    nao_mudou = False
    agora = time.time()
    if _pode_abrir(link) and orcamento["ler"] > 0:
        orcamento["ler"] -= 1
        try:
            resumir._pausa_por_site(link)
            # v137: pagina ja lida antes vai com pedido condicional (304 = nada mudou, nada e baixado)
            cab = condicional.cabecalhos(link, resumir.CABECALHOS, forcar=ja_conferida)
            resp = (baixar or resumir.baixar)(link, headers=cab, timeout=45)
            if getattr(resp, "status_code", 200) == 304:
                nao_mudou = True
            else:
                resp.raise_for_status()
            condicional.anotar(link, resp)
            if not nao_mudou:
                dados = resp.content or b""
                tipo = ((getattr(resp, "headers", None) or {}).get("Content-Type") or "").lower()
                if dados[:5] == b"%PDF-" or "pdf" in tipo:
                    texto_edital, fonte_edital = documentos._texto_pdf_bytes(dados, link), link
                    h = hashlib.sha1(dados).hexdigest()[:16]
                    if f.get("h_link") and f["h_link"] != h:
                        _alertar(f, "O edital foi trocado no site (arquivo diferente do lido antes)", link, agora)
                    f["h_link"] = h
                else:
                    html_ = resp.text
                    pagina_docs = documentos_da_pagina(html_, link, f.get("seletor"))
                    texto_edital, fonte_edital = resumir.texto_da_pagina(html_), link
            f.pop("erro", None)
            f["falhas"] = 0
        except Exception as exc:
            f["erro"] = str(exc)[:120]
            f["falhas"] = f.get("falhas", 0) + 1      # v137: saude das fontes (paginas oficiais)
            f["erro_q"] = round(agora)
            log(f"[FICHAS] não abri {link[:80]}: {str(exc)[:80]}")
    # documentos: os da pagina + os PDFs citados no resumo do edital
    antigos = {d["l"]: d for d in f.get("docs") or []}
    tinha_docs = bool(antigos)
    for d in pagina_docs + [{"t": "Edital (PDF citado na página)", "l": u, "d": None} for u in f.get("pdfs") or []]:
        if not _pode_abrir(d["l"]):
            continue
        velho = antigos.get(d["l"])
        if velho:
            velho["d"] = velho.get("d") or d.get("d")
            if d["t"] and not velho["t"].startswith(d["t"][:20]) and "PDF citado" in velho["t"]:
                velho["t"] = d["t"]
        else:
            antigos[d["l"]] = dict(d, v=round(agora))
            # v137: retificacao, errata, novo cronograma... publicado depois que a ficha foi montada
            if ja_conferida and tinha_docs and _ALERTA_DOC.search(resumir.sem_acento(d["t"] or "").lower()):
                _alertar(f, f"Documento novo: {d['t']}", d["l"], agora)
    docs = list(antigos.values())
    # le os documentos ainda sem data (o edital primeiro): data, cronograma e, no edital, o programa
    lidos = 0
    for d in sorted(docs, key=lambda x: (not _e_edital(x["t"]), -(x.get("v") or 0))):
        if lidos >= DOCS_NOVOS_POR_FICHA or orcamento["ler"] <= 0:
            break
        g = (estado.get("_docs") or {}).get(d["l"])
        if g and not g.get("erro"):
            d["d"] = d.get("d") or g.get("d")
            continue
        if not (d["l"].lower().split("?")[0].endswith(".pdf") or re.search(r"edital|retifica|cronograma|calendario|"
                                                                           r"aditivo|errata", resumir.sem_acento(d["t"]).lower())):
            continue
        g = documentos.ler(d["l"], estado, orcamento, baixar)
        lidos += 1
        d["d"] = d.get("d") or g.get("d")
        if _e_edital(d["t"]) and documentos.TEXTOS.get(d["l"]) and \
                len(documentos.TEXTOS[d["l"]]) > len(texto_edital):
            texto_edital, fonte_edital = documentos.TEXTOS[d["l"]], d["l"]
    if fonte_edital and fonte_edital != link:
        f["edital"] = fonte_edital
    # v137: o edital ja lido e conferido de novo (pedido condicional + hash): arquivo trocado vira aviso
    if f.get("edital") and f.get("edital") not in documentos.TEXTOS:
        r = documentos.reconferir(f["edital"], estado, orcamento, baixar)
        if r == "mudou":
            _alertar(f, "O edital foi trocado no site (arquivo diferente do lido antes); "
                        "datas e cronograma foram lidos de novo", f["edital"], agora)
        if f["edital"] in documentos.TEXTOS and len(documentos.TEXTOS[f["edital"]]) > len(texto_edital):
            texto_edital, fonte_edital = documentos.TEXTOS[f["edital"]], f["edital"]
    docs.sort(key=lambda x: -(x.get("d") or x.get("v") or 0))
    f["docs"] = docs[:MAX_DOCS]
    # cronograma: o do edital e, por cima, os dos documentos lidos (retificacao muda datas)
    cron = [(t, n, "cronograma") for t, n in documentos.cronograma_do_texto(texto_edital, agora)]
    if not cron and nao_mudou:
        cron = [tuple(x) for x in f.get("cron") or [] if len(x) > 2 and x[2] == "cronograma"]
    for d in sorted(f["docs"], key=lambda x: x.get("d") or 0):
        g = (estado.get("_docs") or {}).get(d["l"]) or {}
        cron += [(t, n, "documento") for t, n in g.get("cron") or []]
    if cron:
        f["cron"] = [[round(t), n, fo] for t, n, fo in cron]
    m = preparo._ANCORA.search(resumir.sem_acento(texto_edital or "").lower())
    if m:
        # so o trecho do programa: para no proximo anexo ou no cronograma
        trecho = texto_edital[m.start():]
        corte = re.search(r"(?i)\n\s*anexo\s+[ivxl\d]+|\bcronograma\b", trecho[30:])
        topicos = preparo.topicos_do_texto(trecho[:30 + corte.start()] if corte else trecho)
        if len(topicos) >= 4:
            f["topicos"], f["programa"] = topicos, fonte_edital
    f["q"] = round(agora)


REVER_SEGUIDO_DIAS = 1            # v137: ficha fixa (lista "seguindo" fixa) e revista todo dia
MAX_POR_REGRA = 5                 # uma regra de termos muito larga segue no maximo tantos concursos


def _url_norm(u):
    return (u or "").strip().split("#")[0].rstrip("/").lower()


def _data_secret(v):
    """'2026-12-22' (ou 22/12/2026) -> ts ao meio-dia de Brasilia."""
    if isinstance(v, (datetime.date, datetime.datetime)):
        d = v if isinstance(v, datetime.date) else v.date()
    else:
        v = str(v or "").strip()
        m = re.match(r"(\d{4})-(\d{1,2})-(\d{1,2})", v) or None
        if m:
            d = datetime.date(int(m[1]), int(m[2]), int(m[3]))
        else:
            m = re.match(r"(\d{1,2})/(\d{1,2})/(\d{4})", v)
            if not m:
                return None
            d = datetime.date(int(m[3]), int(m[2]), int(m[1]))
    return datetime.datetime(d.year, d.month, d.day, 12, tzinfo=documentos.FUSO).timestamp()


def fichas_do_secret(regras, fichas, agora=None):
    """v138: entrada da lista "seguindo" com "url" (pagina oficial do concurso) vira ficha propria, mesmo
    quando o concurso ja nao esta nos editais (inscricoes fechadas, edital antigo). Opcionais: nome, aba
    (concursos ou farmacia), item (seletor CSS dos links de documentos), provas_pci (busca de provas) e
    etapas [{nome, data}], que valem ate o cronograma do edital ser lido. Devolve as regras com cada url
    trocada pelo id da ficha."""
    agora = agora or time.time()
    saida = []
    for r in regras or []:
        if not (isinstance(r, dict) and r.get("url")):
            saida.append(r)
            continue
        url = str(r["url"]).strip()
        if not _pode_abrir(url):
            continue
        k = next((k for k, f in fichas.items() if _url_norm(f.get("link")) == _url_norm(url)), None)
        if k is None:
            k = "seg-" + hashlib.sha1(_url_norm(url).encode("utf-8")).hexdigest()[:10]
            fichas.setdefault(k, {"criada": round(agora), "visto": round(agora), "link": url, "datas": [], "resumo": []})
        f = fichas[k]
        f["link"] = f.get("link") or url
        if r.get("nome"):
            f["nome"] = resumir.cortar(str(r["nome"]), 140)
        f["nome"] = f.get("nome") or urlsplit(url).netloc
        f["aba"] = r["aba"] if r.get("aba") in ABAS else f.get("aba") or "concursos"
        if k.startswith("seg-"):
            f["visto"] = round(agora)          # pagina seguida pela configuracao: sempre atual
        if r.get("item"):
            f["seletor"] = str(r["item"])
        else:
            f.pop("seletor", None)
        etapas = []
        for x in r.get("etapas") or []:
            if isinstance(x, dict):
                t = _data_secret(x.get("data"))
                if t:
                    etapas.append([round(t), resumir.cortar(str(x.get("nome") or "Etapa"), 80), "secret"])
        if r.get("prova") and not any("prova" in resumir.sem_acento(n).lower() for _, n, _ in etapas):
            t = _data_secret(r["prova"])
            if t:
                etapas.append([round(t), "Prova", "secret"])
        f["etapas_secret"] = sorted(etapas)
        busca = r.get("provas_pci")
        if isinstance(busca, list):
            busca = " · ".join(str(b) for b in busca[:3])
        if busca and not f.get("provas"):
            f["busca_provas"] = str(busca)[:120]
        saida.append({"id": k})
    return saida


def casar_seguindo(regras, fichas, agora=None):
    """v137: lista "seguindo" fixa (fontes.yml) -> ids das fichas seguidas sempre.
    Cada entrada e o id de uma ficha (o id aparece no endereco do concurso no site) ou
    termos que precisam aparecer TODOS no nome/resumo do concurso (sem acento, sem maiusculas),
    por exemplo "ufrn fisica". Devolve (ids, quantas entradas nao acharam concurso)."""
    agora = agora or time.time()
    ids, sem = [], 0
    for r in regras or []:
        if isinstance(r, dict):
            r = r.get("id") or r.get("termos") or r.get("nome") or ""
        r = str(r).strip()
        if not r:
            continue
        if r in fichas:
            ids.append(r)
            continue
        palavras = resumir.sem_acento(r).lower().split()
        achadas = []
        for k, f in fichas.items():
            if agora - f.get("visto", 0) > MOSTRAR_DIAS * 86400:
                continue
            texto = resumir.sem_acento(" ".join([f.get("nome") or ""] + [str(v) for _, v in f.get("resumo") or []])).lower()
            if all(p in texto for p in palavras):
                achadas.append((f.get("visto", 0), k))
        if not achadas:
            sem += 1
        ids += [k for _, k in sorted(achadas, reverse=True)[:MAX_POR_REGRA]]
    return list(dict.fromkeys(ids)), sem


_CAMPOS_ITEM = ("etiqueta", "feed", "pontos", "estrelas", "nivel", "motivos", "ranking_nome", "cargos", "pci_vagas",
                "pci_formacao", "publicado")
ANDAMENTO_FOLGA_DIAS = 3          # depois da ultima etapa conhecida, o concurso fica mais 3 dias na lista
ANDAMENTO_MAX_DIAS = 400          # e nunca mais que isso depois de sair da fonte


def atualizar(entradas, estado, cliente_pci=None, log=print, baixar=None, agora=None, orcamento=None, seguindo=None,
              em_andamento=None):
    """Atualiza estado["_fichas"] com os editais desta rodada e revisa algumas fichas (dentro do limite).
    v137: "seguindo" e a lista opcional de fontes.yml; as fichas dela ficam marcadas como fixas, sao revistas
    todo dia e nao somem enquanto estiverem na lista."""
    agora = agora or time.time()
    fichas = estado.setdefault("_fichas", {})
    orcamento = orcamento if orcamento is not None else {"ler": DOWNLOADS_POR_RODADA}
    listados = set()
    for e in entradas:
        if e.get("aba") not in ABAS or not e.get("guid"):
            continue
        listados.add(e["guid"])
        f = fichas.setdefault(e["guid"], {"criada": round(agora)})
        reg = e.get("registro") or {}
        f.update({"nome": e.get("titulo") or f.get("nome") or "", "aba": e["aba"], "link": e.get("link") or "",
                  "visto": round(agora), "datas": [[round(t), n, fo] for t, n, fo in _datas_do_item(e)],
                  "resumo": _resumo(e) or f.get("resumo") or [],
                  "pdfs": [u for u in (reg.get("pdfs") or [])[:4] if isinstance(u, str)]})
        if e.get("provas"):
            f["provas"], f["busca_provas"] = e["provas"], e.get("provas_busca") or ""
        # v138: o que o site precisa para continuar listando o concurso depois das inscricoes
        f["item"] = {c: e.get(c) for c in _CAMPOS_ITEM if e.get(c) is not None}
        e["ficha"] = e["guid"]
    # v138: concursos em andamento da lista publica "em_andamento" do feeds.yml (pagina oficial lida
    # sozinha, como as fichas): aparecem na aba como qualquer outro, com Seguir, sem estar seguidos
    for f in fichas.values():
        f.pop("andamento_cfg", None)
    if em_andamento:
        orig = [x for x in em_andamento if isinstance(x, dict) and x.get("url")]
        for x in orig:
            r = (fichas_do_secret([dict(x)], fichas, agora) or [None])[0]   # um por vez (url recusada some)
            k = r.get("id") if isinstance(r, dict) else None
            if k in fichas:
                fichas[k]["andamento_cfg"] = True
                item = fichas[k].setdefault("item", {})
                item.setdefault("etiqueta", str(x.get("rotulo") or "Em andamento"))
                if x.get("estrelas"):
                    item["estrelas"] = max(1, min(5, int(x["estrelas"])))
                fichas[k]["visto"] = round(agora)
                listados.add(k)
    if not isinstance(seguindo, list):
        seguindo = [seguindo] if seguindo else []
    seguindo = fichas_do_secret(seguindo, fichas, agora)
    fixos, sem = casar_seguindo(seguindo, fichas, agora)
    for k, f in fichas.items():
        if k in fixos:
            f["fixo"] = True
        else:
            f.pop("fixo", None)
    if seguindo:
        # (so numeros no log: o log do Actions de repositorio publico e publico)
        log(f"[SEGUINDO] lista fixa: {len(seguindo)} entrada(s), {len(fixos)} concurso(s) seguidos sempre"
            + (f", {sem} entrada(s) sem concurso" if sem else ""))
    ESTADO_SEGUINDO.update({"regras": len(seguindo), "fixos": len(fixos), "sem": sem})

    # revisao: primeiro as fixas, depois as que nunca foram abertas, depois as mais antigas
    def rapido(k, f):
        """v163: revista todo dia a ficha fixa e tambem a de concurso em andamento (lista em_andamento ou com
        etapa nos ultimos 10 ou proximos 30 dias): quem segue so no navegador nao fica dias sem o comunicado novo
        (SEDUC-CE ficou de 17 a 19/12 sem os comunicados 358 e 360)."""
        if f.get("fixo") or f.get("andamento_cfg"):
            return True
        if k not in listados:
            return False
        try:
            return any(agora - 10 * 86400 <= t <= agora + 30 * 86400 for t, _, _ in _etapas_da_ficha(f))
        except Exception:                    # noqa: BLE001 - so decide a frequencia
            return False

    def precisa(k, f):
        listado = k in listados
        prazo = (REVER_SEGUIDO_DIAS if rapido(k, f) else REVER_LISTADO_DIAS if listado else REVER_FORA_DIAS) * 86400
        if agora - f.get("q", 0) < prazo:
            return False
        if not listado and not f.get("fixo"):
            ultima = _ultima_etapa(f)
            if ultima and agora - ultima > 60 * 86400:
                return False             # concurso que ja terminou: a ficha fica como esta
        return True
    fila = sorted(((k, f) for k, f in fichas.items() if precisa(k, f)),
                  key=lambda kf: (not kf[1].get("fixo"), not rapido(*kf), kf[1].get("q", 0), -(kf[0] in listados)))
    revistas = 0
    for k, f in fila:
        if orcamento["ler"] <= 0:
            break
        _aprofundar(f, estado, orcamento, baixar, log)
        revistas += 1
    for k in [k for k, f in fichas.items() if k not in listados and not f.get("fixo")
              and agora - f.get("visto", 0) > GUARDAR_DIAS * 86400
              and agora - _ultima_etapa(f) > 60 * 86400]:
        del fichas[k]
    documentos.faxina(estado, agora)
    if revistas:
        log(f"[FICHAS] {revistas} ficha(s) revista(s); {len(fichas)} guardadas; "
            f"{len(fila) - revistas} ficam para a próxima rodada")
    return fichas


def para_site(estado, agora=None):
    """Fichas que o site leva (as dos concursos listados e as recentes), prontas para mostrar."""
    agora = agora or time.time()
    saida = {}
    fichas = sorted((estado.get("_fichas") or {}).items(), key=lambda kf: -kf[1].get("visto", 0))
    for k, f in fichas:
        # v138: concurso com etapa ainda por vir (ou terminada ha menos de 60 dias) continua no site,
        # para quem o segue no navegador acompanhar ate o resultado, mesmo com as inscricoes fechadas
        vivo = agora - _ultima_etapa(f) < 60 * 86400
        if not f.get("fixo") and ((agora - f.get("visto", 0) > MOSTRAR_DIAS * 86400 and not vivo)
                                  or len(saida) >= MAX_NO_SITE):
            continue
        etapas = _etapas_da_ficha(f)
        prova = next((t for t, n, _ in etapas if re.search(r"\bprova", resumir.sem_acento(n).lower())
                      and t > agora - 86400), None) or \
            next((t for t, n, _ in etapas if re.search(r"\bprova", resumir.sem_acento(n).lower())), None)
        saida[k] = {"nome": f.get("nome") or "", "aba": f.get("aba"), "url": f.get("link") or "",
                    "etapas": [(t, n) for t, n, _ in etapas], "prova": prova,
                    "fonte_prova": "edital" if prova else "", "programa": f.get("programa") or "",
                    "topicos": f.get("topicos") or [], "topicos_auto": True,
                    "provas": f.get("provas") or [], "busca_provas": f.get("busca_provas") or "",
                    "docs": f.get("docs") or [], "resumo": f.get("resumo") or [],
                    "conferida": f.get("q"), "listado": agora - f.get("visto", 0) < 2 * 86400,
                    "erro": f.get("erro") or "", "fixo": bool(f.get("fixo")),
                    "alertas": [a for a in f.get("alertas") or [] if agora - a.get("t", 0) < ALERTAS_DIAS * 86400],
                    "novidades": _novidades(k, f, agora)}
    return saida


SEG_NOVO_DIAS = 14                # v156: aviso ou documento novo de um concurso seguido acende o +N da aba Seguindo


def _novidades(k, f, agora):
    """v156: ids curtos das novidades recentes de um concurso (avisos e documentos novos na pagina oficial),
    para o navegador acender o +N da aba Seguindo ate a ficha ser vista."""
    chaves = [f"a|{k}|{a.get('t')}|{a.get('n')}" for a in f.get("alertas") or []
              if agora - (a.get("t") or 0) < SEG_NOVO_DIAS * 86400]
    chaves += [f"d|{k}|{d.get('l')}" for d in f.get("docs") or []
               if agora - (d.get("v") or 0) < SEG_NOVO_DIAS * 86400 and (d.get("v") or 0) > (f.get("criada") or 0) + 3600]
    return ["s" + hashlib.sha1(c.encode("utf-8")).hexdigest()[:12] for c in chaves][:30]


def entradas_em_andamento(estado, entradas, agora=None, ignorar=()):
    """v138: concursos que sairam da fonte (inscricoes encerradas) mas ainda tem etapa por vir (prova,
    gabarito, resultado): continuam na aba de Fisica ou Farmacia, com a etapa atual e o botao Seguir,
    ate ANDAMENTO_FOLGA_DIAS depois da ultima etapa conhecida. Entram tambem os da lista em_andamento."""
    agora = agora or time.time()
    ja = {e.get("guid") for e in entradas} | {e.get("ficha") for e in entradas if e.get("ficha")} | set(ignorar)
    # v151: o mesmo concurso com outro nome de ficha tambem conta (mesmo titulo na mesma aba)
    titulos = {(e.get("aba"), _nome_norm(e.get("titulo"))) for e in entradas}
    saida = []
    for k, f in (estado.get("_fichas") or {}).items():
        if k in ja or f.get("link") in ja or f.get("aba") not in ABAS:
            continue
        if (f.get("aba"), _nome_norm(f.get("nome") or k)) in titulos:
            continue
        if not f.get("andamento_cfg") and agora - f.get("visto", 0) > ANDAMENTO_MAX_DIAS * 86400:
            continue
        etapas = _etapas_da_ficha(f)
        if not etapas or agora - _ultima_etapa(f) > ANDAMENTO_FOLGA_DIAS * 86400:
            continue
        hoje0 = agora - (agora - 3 * 3600) % 86400            # meia-noite de hoje em Brasilia
        # v151: etapa de inscricao ainda por vir (fim das inscricoes, isencao...) quer dizer que as inscricoes
        # NAO encerraram: o item so saiu da fonte (ou do filtro). Nao vira "em andamento".
        if not f.get("andamento_cfg") and any(t >= hoje0 and _ETAPA_INSCRICAO.search(resumir.sem_acento(n).lower())
                                              for t, n, _ in etapas):
            continue
        prox = next(((t, n) for t, n, _ in etapas if t >= hoje0), None)
        ult = max(((t, n) for t, n, _ in etapas if t < hoje0), default=None)
        it = dict(f.get("item") or {})
        estrelas_ = int(it.get("estrelas") or 3)
        saida.append({
            "aba": f["aba"], "etiqueta": it.get("etiqueta") or "Em andamento", "feed": it.get("feed") or "em andamento",
            "guid": k, "ficha": k, "titulo": f.get("nome") or k, "link": f.get("link") or "",
            "pontos": it.get("pontos") or 0, "estrelas": estrelas_, "nivel": it.get("nivel") or "",
            "motivos": it.get("motivos") or ["inscrições encerradas; concurso em andamento"],
            "ranking_nome": it.get("ranking_nome") or "Afinidade",
            "fim": None, "inicio": None, "registro": {}, "cargos": it.get("cargos") or [],
            "pci_vagas": it.get("pci_vagas") or "", "pci_formacao": it.get("pci_formacao") or "",
            "salario_brl": None, "descricao_html": "", "publicado": it.get("publicado") or f.get("criada"),
            "dias_sem_prazo": 0, "andamento": {"prox": prox, "ult": ult},
            "etapas": [(t, n) for t, n, _ in etapas]})
    return saida


_ETAPA_INSCRICAO = re.compile(r"inscric|isenc")


def _nome_norm(t):
    """Titulo sem acento, caixa, pontuacao e estrelas, para achar o mesmo concurso com outro id."""
    return re.sub(r"[^a-z0-9]+", " ", resumir.sem_acento(re.sub(r"^[★☆]+\s*", "", t or "")).lower()).strip()


ESTADO_SEGUINDO = {}
ETAPA_AVISO_DIAS = 7              # etapa entra no feed dos seguidos uma semana antes
DOC_NOVO_DIAS = 30


def _dia(ts):
    return time.strftime("%d/%m/%Y", time.gmtime(ts - 3 * 3600))     # horario de Brasilia


PASTA_FEEDS = "concurso"          # v138: um feed por concurso em docs/concurso/<id>.xml
FEED_CONCURSO_DIAS = 90           # o feed de um concurso fica no ar ate 90 dias depois que ele sai do site
_ID_OK = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def _itens_da_ficha(k, f, agora, doc_dias=DOC_NOVO_DIAS):
    """Itens de RSS de um concurso: avisos (edital trocado, retificacao), documentos novos na pagina
    oficial e as etapas da proxima semana. (data, titulo, link, chave do guid, descricao)"""
    nome = f.get("nome") or k
    itens = []
    for a in f.get("alertas") or []:
        if agora - a.get("t", 0) < ALERTAS_DIAS * 86400:
            itens.append((a["t"], f"⚠ {nome}: {a['n']}", a.get("l") or f.get("link") or "",
                          f"a|{k}|{a['t']}|{a['n']}", "Aviso do Meus feeds: confira as datas no documento."))
    for d in f.get("docs") or []:
        quando = d.get("v") or 0
        if agora - quando < doc_dias * 86400 and quando > (f.get("criada") or 0) + 3600:
            itens.append((quando, f"{nome}: {d['t']}", d["l"], f"d|{k}|{d['l']}",
                          "Documento novo na página oficial"
                          + (f" (data do documento: {_dia(d['d'])})" if d.get("d") else "") + "."))
    for t, n, _ in _etapas_da_ficha(f):
        if agora - 86400 < t < agora + ETAPA_AVISO_DIAS * 86400:
            itens.append((min(agora, t - ETAPA_AVISO_DIAS * 86400), f"{nome}: {n} em {_dia(t)}",
                          f.get("link") or "", f"e|{k}|{round(t)}|{n}", f"Próxima etapa: {n}, {_dia(t)}."))
    return itens


def _rss(titulo, pagina, descricao, itens, agora, limite=80):
    import email.utils
    from xml.sax.saxutils import escape
    itens = sorted(itens, key=lambda x: -x[0])
    partes = ['<?xml version="1.0" encoding="UTF-8"?>', '<rss version="2.0"><channel>',
              f"<title>{escape(titulo)}</title>", f"<link>{escape(pagina)}</link>",
              f"<description>{escape(descricao)}</description>",
              f"<lastBuildDate>{email.utils.formatdate(agora, usegmt=True)}</lastBuildDate>"]
    for t, tit, link, chave, desc in itens[:limite]:
        guid = hashlib.sha1(chave.encode("utf-8")).hexdigest()[:16]
        partes += ["<item>", f"<title>{escape(tit[:200])}</title>", f"<link>{escape(link if re.match(r'https?://', link or '') else pagina)}</link>",
                   f'<guid isPermaLink="false">{guid}</guid>',
                   f"<pubDate>{email.utils.formatdate(t, usegmt=True)}</pubDate>",
                   f"<description>{escape(desc)}</description>", "</item>"]
    partes.append("</channel></rss>")
    return "\n".join(partes)


def rss_seguidos(estado, base="", agora=None):
    """v137: RSS so dos concursos da lista "seguindo" fixa (aba-seguidos.xml): documentos novos, avisos
    (edital trocado, retificacao) e etapas da proxima semana. None se a lista estiver vazia.
    (Quem segue so no navegador assina o feed de cada concurso: ver feeds_por_concurso.)"""
    agora = agora or time.time()
    fixas = {k: f for k, f in (estado.get("_fichas") or {}).items() if f.get("fixo")}
    if not fixas:
        return None
    itens = [i for k, f in fixas.items() for i in _itens_da_ficha(k, f, agora)]
    pagina = (base.rstrip("/") + "/seguindo/") if base else "seguindo/"
    return _rss("Meus feeds · Concursos seguidos", pagina,
                "Documentos novos, avisos e próximas etapas dos concursos da lista seguindo", itens, agora)


def feeds_por_concurso(estado, base="", agora=None):
    """v138: {id: xml} com um RSS por concurso (cada ficha que o site mostra, inclusive as fixas da
    configuracao): documentos novos, avisos de edital trocado e proximas etapas. Quem toca em Seguir no site
    recebe o endereco (concurso/<id>.xml) para por no proprio leitor de RSS, sem login.
    O feed continua no ar ate FEED_CONCURSO_DIAS depois que o concurso sai do site."""
    agora = agora or time.time()
    no_site = set(para_site(estado, agora))
    saida = {}
    raiz = base.rstrip("/") + "/" if base else ""
    for k, f in (estado.get("_fichas") or {}).items():
        if not _ID_OK.match(k):
            continue
        recente = agora - max(f.get("visto", 0), _ultima_etapa(f)) < (MOSTRAR_DIAS + FEED_CONCURSO_DIAS) * 86400
        if k not in no_site and not f.get("fixo") and not recente:
            continue
        nome = f.get("nome") or k
        itens = _itens_da_ficha(k, f, agora, doc_dias=60)
        prox = next(((t, n) for t, n, _ in _etapas_da_ficha(f) if t > agora - 86400), None)
        desc = (f"Documentos novos, avisos e próximas etapas de {nome}. Gerado pelo Meus feeds a partir da "
                "página oficial do concurso.")
        if prox:
            desc += f" Próxima etapa: {prox[1]}, {_dia(prox[0])}."
        saida[k] = _rss(f"{nome} · Meus feeds", f.get("link") or f"{raiz or './'}seguindo/",
                        desc, itens, agora, limite=60)
    return saida


def saude(estado, agora=None):
    """v137: paginas oficiais de concursos (fichas) que falharam FALHAS_PARA_SAUDE revisoes seguidas,
    para a pagina de saude das fontes. So as de concursos ainda na lista ou vistos ha pouco."""
    agora = agora or time.time()
    ruins = []
    for k, f in (estado.get("_fichas") or {}).items():
        if f.get("falhas", 0) < FALHAS_PARA_SAUDE or agora - f.get("visto", 0) > 10 * 86400:
            continue
        ruins.append({"id": k, "nome": f.get("nome") or "", "url": f.get("link") or "", "falhas": f["falhas"],
                      "erro": f.get("erro") or "", "erro_q": f.get("erro_q"), "ok": f.get("q")})
    ruins.sort(key=lambda x: -x["falhas"])
    return ruins
