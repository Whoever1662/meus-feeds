"""Arquivo dos itens de 4 e 5 estrelas que sairam do site.

Cada atualizacao compara o site de agora com o da vez anterior. O que tinha 4 ou 5
estrelas e saiu (prazo vencido, encerrado, sem prazo ha uma semana) vai para o arquivo
com o minimo: titulo, aba, etiqueta, instituicao, estrelas, datas e link. Fica 2 anos.
Serve para ver com que frequencia e em que epoca do ano a sua area abre vagas.
"""
import re
import time

import resumir

MINIMO_ESTRELAS = 4
GUARDAR_DIAS = 730


def _resumo(e):
    campos = dict(resumir.campos_do_registro(e.get("registro")))
    inst = campos.get("Instituição") or campos.get("Órgão") or ""
    titulo = re.sub(r"^[★☆]{5}\s*", "", e.get("titulo") or "")
    return {"t": titulo[:200], "a": e.get("aba"), "et": e.get("etiqueta"), "s": e.get("estrelas"),
            "l": e.get("link"), "f": e.get("fim"), "p": e.get("publicado") or e.get("visto"),
            "i": inst[:120] if isinstance(inst, str) else "", "loc": campos.get("Local") or ""}


def atualizar(estado, entradas, log=print):
    """Atualiza o arquivo e devolve a lista para a pagina (mais recentes primeiro)."""
    agora = time.time()
    arq = estado.setdefault("_arquivo", {})
    anterior = estado.get("_no_site") or {}
    atuais = {e["guid"]: e for e in entradas if (e.get("estrelas") or 0) >= MINIMO_ESTRELAS
              and e.get("aba") != "acompanhando"}
    saiu = 0
    for guid, mini in anterior.items():
        if guid not in atuais and guid not in arq:
            arq[guid] = dict(mini, saiu=round(agora))
            saiu += 1
    estado["_no_site"] = {g: _resumo(e) for g, e in atuais.items()}
    for g in [g for g, v in arq.items() if agora - v.get("saiu", agora) > GUARDAR_DIAS * 86400]:
        del arq[g]
    if saiu:
        log(f"[ARQUIVO] {saiu} itens de {MINIMO_ESTRELAS}+ estrelas saíram do site e foram arquivados")
    return sorted(arq.values(), key=lambda v: -(v.get("saiu") or 0))
