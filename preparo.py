"""Preparacao para cada concurso acompanhado (aba Acompanhando).

No secret MEUS_SEGREDOS_2 (bloco "acompanhando"), cada linha de "Concursos que acompanho" pode ter (todos opcionais):
    prova: "2027-03-14"            data da prova (senao, a que o sistema achar nos documentos)
    programa: "https://.../programa.pdf"   link do conteudo programatico
    topicos: ["Mecanica classica", ...]    lista para marcar; senao, tirada do PDF do programa
    provas_pci: "professor fisica"         busca de provas anteriores no PCI (senao, nao busca)
    etapas:                                calendario do concurso (do cronograma oficial)
      - {nome: "Resultado da prova objetiva", data: "2026-12-22"}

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


def _data_da_prova(entradas, nome):
    """A data da prova citada nos documentos do concurso (a mais recente que achar)."""
    achadas = []
    for e in entradas:
        if e.get("aba") != "acompanhando" or e.get("etiqueta") != nome:
            continue
        d = resumir.data_do_campo(e.get("registro"), "Data da prova")
        if d:
            achadas.append((e.get("publicado") or e.get("visto") or 0, d[0]))
    return max(achadas)[1] if achadas else None


def _etapas(ent, prova):
    """[(timestamp, nome)] em ordem: as "etapas" da linha, mais a prova (se tiver data)."""
    saida = []
    for x in ent.get("etapas") or []:
        if isinstance(x, dict) and _data(x.get("data")):
            saida.append((_data(x["data"]), str(x.get("nome") or "Etapa")))
    if prova and not any(abs(t - prova) < 86400 for t, _ in saida):
        saida.append((prova, "Prova"))
    return sorted(saida)


def montar(config, estado, entradas, cliente_pci=None, log=print):
    """{nome do concurso: {...}} para o site."""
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
            fonte_prova = "feeds.yml" if prova else ""
            if not prova:
                prova = _data_da_prova(entradas, nome)
                fonte_prova = "documentos do concurso" if prova else ""
            topicos = [str(t) for t in ent.get("topicos") or []]
            auto = False
            if not topicos and ent.get("programa"):
                topicos, auto = _ler_programa(ent["programa"], g, log), True
            provas = g.get("provas") or []
            if ent.get("provas_pci") and cliente_pci is not None and (
                    g.get("provas_termo") != ent["provas_pci"]
                    or time.time() - g.get("provas_q", 0) > REVISAR_PROVAS_DIAS * 86400):
                novas = pci_mcp.provas_anteriores(cliente_pci, ent["provas_pci"], maximo=10)
                if novas or cliente_pci.ok:
                    provas = [list(p) for p in novas]
                    g.update({"provas": provas, "provas_termo": ent["provas_pci"], "provas_q": round(time.time())})
            saida[nome] = {"etapas": _etapas(ent, prova), "prova": prova, "fonte_prova": fonte_prova, "programa": ent.get("programa") or "",
                           "topicos": topicos, "topicos_auto": auto, "provas": provas,
                           "busca_provas": ent.get("provas_pci") or ""}
    # concurso que saiu do feeds.yml: apaga o que estava guardado dele
    for nome in [n for n in guardado if n not in saida]:
        del guardado[nome]
    return saida
