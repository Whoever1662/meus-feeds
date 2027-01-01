"""Preparacao para cada concurso acompanhado (aba Acompanhando).

Em fontes.yml (bloco "acompanhando"), cada linha de "Concursos que acompanho" pode ter (todos opcionais):
    prova: "2027-03-14"            data da prova (senao, a que o sistema achar nos documentos)
    programa: "https://.../programa.pdf"   link do conteudo programatico
    topicos: ["Mecanica classica", ...]    lista para marcar; senao, tirada do PDF do programa
    provas_pci: "professor fisica"         busca de provas anteriores no PCI (pode ser lista; senao,
                                           busca pela sigla do nome, ex.: "física UFRN")
    pci_busca: "UFRN"                      termo para achar o concurso no PCI (datas de inscricao);
                                           senao, a sigla do nome
    etapas:                                calendario do concurso (do cronograma oficial)
      - {nome: "Resultado da prova objetiva", data: "2026-12-22"}
    (v136: "etapas" virou opcional de verdade: o sistema le o cronograma nos documentos da pagina,
    inclusive PDFs servidos como download, e data cada documento pelo que esta escrito nele)

O site mostra: contagem regressiva ate a prova, link do programa, a lista de topicos
para ir marcando (fica salva no navegador) e provas anteriores com gabarito do PCI.
"""
import datetime
import re
import time

import pci_mcp
import resumir

REVISAR_PROGRAMA_DIAS = 7       # le o PDF do programa de novo depois disso
REVISAR_PROVAS_DIAS = 7         # busca as provas anteriores de novo depois disso
MAX_TOPICOS = 80

_ANCORA = re.compile(r"conteudos? programaticos?|programa (?:da|das|de) provas?|conhecimentos especificos|"
                     r"objetos? de avaliacao|relacao de (?:pontos|temas)|pontos? (?:para|da) (?:a )?prova|"
                     r"(?:^|\n)\s*programa\s*(?:\n|:)")
_ITEM = re.compile(r"(?:^|\n|\s)(?:ponto\s+)?(\d{1,2}(?:\.\d{1,2})?)\s*[\.\)\-–:]\s+")
_REGRA = re.compile(r"\b(?:minutos?|duracao|candidat|sorteio|banca|comissao|sera|serao|devera|pontuacao|"
                    r"recurso|inscric|eliminatori|classificatori)\b")


def _data(txt):
    try:
        d = datetime.datetime.strptime(str(txt)[:10], "%Y-%m-%d")
        return d.replace(hour=12).timestamp()
    except ValueError:
        return None


def topicos_do_texto(texto):
    """Lista de topicos de um programa: numerados ("1. ...", "2.3 ...") ou um por linha/";"."""
    orig, norm = resumir.preparar(texto)
    m = _ANCORA.search(norm)
    ini = m.end() if m else 0
    trecho = orig[ini: ini + 12000]
    partes = _ITEM.split("\n" + trecho)
    if len(partes) >= 7:
        brutos = [partes[i] for i in range(2, len(partes), 2)]
    else:
        brutos = re.split(r"\n|;|\.\s+(?=[A-ZÁÉÍÓÚÂÊÔÃÕÇ])", trecho)
    saida = []
    for p in brutos:
        p = re.sub(r"\s+", " ", p).strip(" .;:-–")
        if 4 <= len(p) <= 260 and not p.isdigit() and not _REGRA.search(resumir.sem_acento(p).lower()):
            if p not in saida:
                saida.append(p[:200])
        if len(saida) >= MAX_TOPICOS:
            break
    return saida


def _ler_programa(url, guardado, log):
    if guardado.get("programa_url") == url and time.time() - guardado.get("programa_q", 0) < \
            REVISAR_PROGRAMA_DIAS * 86400:
        return guardado.get("topicos_auto") or []
    try:
        if url.lower().split("?")[0].endswith(".pdf"):
            texto = resumir.texto_do_pdf(url)
        else:
            resp = resumir.baixar(url, headers=resumir.CABECALHOS, timeout=40)
            resp.raise_for_status()
            texto = resumir.texto_da_pagina(resp.text)
        topicos = topicos_do_texto(texto)
    except Exception as exc:
        log(f"[PREPARO] não consegui ler o programa {url[:80]}: {str(exc)[:80]}")
        return guardado.get("topicos_auto") or []
    guardado.update({"programa_url": url, "programa_q": round(time.time()), "topicos_auto": topicos})
    return topicos


_CAMPOS_DATA = (("Data da prova", "Prova"), ("Inscrições", "Fim das inscrições"),
                ("Isenção da taxa", "Fim do pedido de isenção"), ("Resultado final", "Resultado final"))


def _datas_dos_documentos(entradas, nome):
    """{rotulo: timestamp} lidas nos resumos dos documentos do concurso (a do documento mais recente)."""
    achadas = {}
    for e in entradas:
        if e.get("aba") != "acompanhando" or e.get("etiqueta") != nome:
            continue
        quando = e.get("publicado") or e.get("visto") or 0
        for campo, rotulo in _CAMPOS_DATA:
            d = resumir.data_do_campo(e.get("registro"), campo)
            if d and (rotulo not in achadas or quando > achadas[rotulo][0]):
                achadas[rotulo] = (quando, d[0])
    return {r: t for r, (_, t) in achadas.items()}


def _data_da_prova(entradas, nome):
    return _datas_dos_documentos(entradas, nome).get("Prova")


def sigla(nome):
    """'UFRN Física Geral (subst.)' -> 'UFRN'; 'SEDUC-CE 2026' -> 'SEDUC CE'."""
    primeira = re.split(r"\s+", re.sub(r"\(.*?\)", "", nome).strip())[0]
    return primeira.replace("-", " ").strip() or nome


_FISICA = re.compile(r"f[ií]sic", re.I)
_ED_FISICA = re.compile(r"educa[cç][aã]o f[ií]sica|ed\. f[ií]sica", re.I)


def _provas(cliente, termos, sig, maximo=12):
    """Provas anteriores do PCI juntando varias buscas: as de professor primeiro, depois as mais novas."""
    vistos, todas = set(), []
    buscas = list(termos) + ([sig] if sig and sig not in termos else [])
    for i, termo in enumerate(buscas):
        for p in pci_mcp.provas_anteriores(cliente, termo, maximo=40):
            desc = p[0] or ""
            if p[4] in vistos or (i == len(termos) and not _FISICA.search(desc)) or _ED_FISICA.search(desc):
                continue                 # a busca so pela sigla vale para provas de Fisica
            vistos.add(p[4])
            todas.append(p)
    todas.sort(key=lambda p: (not re.search(r"professor|docente", p[0] or "", re.I), -(int(p[2]) if str(p[2]).isdigit() else 0)))
    return todas[:maximo]


def _datas_pci(cliente, termo, sig):
    """[(timestamp, nome)] do concurso no PCI: inicio e fim das inscricoes da noticia que cita a sigla."""
    try:
        mapa = pci_mcp.datas_dos_concursos(cliente, [("termo", termo)])
    except Exception:
        return []
    alvo = resumir.sem_acento(sig).lower()
    for link, d in mapa.items():
        texto = resumir.sem_acento(f"{link} {d.get('texto', '')} {' '.join(d.get('cargos') or [])}").lower()
        if alvo.replace(" ", "") in texto.replace(" ", "").replace("-", ""):
            saida = []
            if d.get("inicio"):
                saida.append([d["inicio"], "Início das inscrições (PCI)"])
            if d.get("fim"):
                saida.append([d["fim"], "Fim das inscrições (PCI)"])
            return saida
    return []


def _etapas(ent, prova, extras=()):
    """[(timestamp, nome)] em ordem: as "etapas" da linha, a prova e as datas achadas
    nos documentos e no PCI (uma data que ja esta na lista, no mesmo dia, nao repete)."""
    saida = []
    for x in ent.get("etapas") or []:
        if isinstance(x, dict) and _data(x.get("data")):
            saida.append((_data(x["data"]), str(x.get("nome") or "Etapa")))
    if prova and not any(abs(t - prova) < 86400 for t, _ in saida):
        saida.append((prova, "Prova"))
    fixas = list(saida)
    for t, n in extras:
        chave = resumir.sem_acento(n).lower()[:12]
        if t and not any(abs(t - t2) < 86400 for t2, _ in fixas) and \
                not any(abs(t - t2) < 86400 and resumir.sem_acento(n2).lower()[:12] == chave for t2, n2 in saida):
            saida.append((t, n))
    return sorted(saida)


def montar(config, estado, entradas, cliente_pci=None, log=print, leitura=None):
    """leitura: {nome: (documentos achados na pagina, erro)} desta rodada."""
    guardado = estado.setdefault("_preparo", {})
    saida = {}
    for cfg in config.get("feeds") or []:
        if cfg.get("aba") != "acompanhando":
            continue
        for ent in cfg.get("urls") or []:
            if not isinstance(ent, dict) or not ent.get("nome"):
                continue
            nome = ent["nome"]
            g = guardado.setdefault(nome, {})
            prova = _data(ent["prova"]) if ent.get("prova") else None
            fonte_prova = "informada por você" if prova else ""
            if not prova:
                prova = _data_da_prova(entradas, nome)
                fonte_prova = "documentos do concurso" if prova else ""
            topicos = [str(t) for t in ent.get("topicos") or []]
            auto = False
            if not topicos and ent.get("programa"):
                topicos, auto = _ler_programa(ent["programa"], g, log), True
            sig = sigla(nome)
            doc = _datas_dos_documentos(entradas, nome)
            extras = [(t, r) for r, t in doc.items() if r != "Prova"]
            if cliente_pci is not None and (g.get("pci_q") is None or time.time() - g["pci_q"] > REVISAR_PROVAS_DIAS * 86400
                                            or g.get("pci_termo") != (ent.get("pci_busca") or sig)):
                termo = ent.get("pci_busca") or sig
                datas = _datas_pci(cliente_pci, termo, sig)
                if datas or cliente_pci.ok:
                    g.update({"pci_datas": datas, "pci_termo": termo, "pci_q": round(time.time())})
            extras += [tuple(x) for x in g.get("pci_datas") or []]
            # v136: etapas lidas no cronograma dos proprios documentos (edital, retificacoes, calendarios)
            for e in sorted((x for x in entradas if x.get("aba") == "acompanhando" and x.get("etiqueta") == nome),
                            key=lambda x: -(x.get("publicado") or x.get("visto") or 0)):
                extras += [(t, n) for t, n in e.get("cronograma") or []]
            termos = ent.get("provas_pci") or [f"física {sig}"]
            termos = [termos] if isinstance(termos, str) else [str(t) for t in termos]
            provas = g.get("provas") or []
            if cliente_pci is not None and (g.get("provas_termo") != termos
                                            or time.time() - g.get("provas_q", 0) > REVISAR_PROVAS_DIAS * 86400):
                novas = _provas(cliente_pci, termos, sig)
                if novas or cliente_pci.ok:
                    provas = [list(p) for p in novas]
                    g.update({"provas": provas, "provas_termo": termos, "provas_q": round(time.time())})
            lido = (leitura or {}).get(nome)
            saida[nome] = {"etapas": _etapas(ent, prova, extras), "prova": prova, "fonte_prova": fonte_prova,
                           "programa": ent.get("programa") or "", "url": ent.get("url") or "",
                           "topicos": topicos, "topicos_auto": auto, "provas": provas,
                           "busca_provas": " · ".join(termos + [sig]), "leitura": lido}
    # concurso que saiu do feeds.yml: apaga o que estava guardado dele
    for nome in [n for n in guardado if n not in saida]:
        del guardado[nome]
    return saida


# ---------------------------------------------------------------- provas antigas dos concursos novos
_SIGLA_TIT = re.compile(r"^(?:\[[^\]]*\]\s*)?([A-ZÁÉÍÓÚÂÊÔÃÕÇ]{2,}[A-Za-z]{0,4})\b")
_NAO_SIGLA = {"PCI", "EDITAL", "CONCURSO", "PROCESSO", "SELETIVO", "NOVO", "AC", "AL", "AM", "AP", "BA", "CE", "DF",
              "ES", "GO", "MA", "MG", "MS", "MT", "PA", "PB", "PE", "PI", "PR", "RJ", "RN", "RO", "RR", "RS", "SC", "SE",
              "SP", "TO", "EBTT", "REDA"}
AREA_PROVAS = {"concursos": "física", "farmacia": "farmacêutico"}
BUSCAS_POR_RODADA = 6          # buscas novas no PCI por atualizacao (o resto fica para a proxima)
REVISAR_ITENS_DIAS = 30


def provas_dos_itens(entradas, estado, cliente_pci=None, log=print):
    """Poe em cada concurso das abas Fisica e Farmacia as provas anteriores do mesmo orgao no PCI
    (e["provas"]). Busca so para os itens novos, guardando por orgao; os demais usam o guardado."""
    guardado = estado.setdefault("_provas_itens", {})
    agora = time.time()
    buscas = 0
    for e in sorted(entradas, key=lambda x: not x.get("novo")):
        area = AREA_PROVAS.get(e.get("aba"))
        m = _SIGLA_TIT.match(e.get("titulo") or "")
        if not area or not m or m.group(1).upper() in _NAO_SIGLA:
            continue
        chave = f"{area} {m.group(1)}"
        g = guardado.get(chave)
        velho = g is None or agora - g.get("q", 0) > REVISAR_ITENS_DIAS * 86400
        if velho and e.get("novo") and cliente_pci is not None and buscas < BUSCAS_POR_RODADA:
            buscas += 1
            achadas = pci_mcp.provas_anteriores(cliente_pci, chave, maximo=40)
            if achadas or cliente_pci.ok:
                achadas.sort(key=lambda p: (not re.search(r"professor|docente", p[0] or "", re.I),
                                            -(int(p[2]) if str(p[2]).isdigit() else 0)))
                g = guardado[chave] = {"q": round(agora), "p": [list(p) for p in achadas[:6]]}
        if g and g.get("p"):
            e["provas"] = g["p"]
            e["provas_busca"] = chave
    for chave in [k for k, v in guardado.items() if agora - v.get("q", 0) > 120 * 86400]:
        del guardado[chave]
    if buscas:
        log(f"[PROVAS] {buscas} busca(s) de provas anteriores no PCI para concursos novos")
