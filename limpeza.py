"""Faxina do estado: o que nao esta mais no site nem nas fontes e apagado.

Regra unica para todo o estado (resumos, checagens de conteudo, "visto no site",
identificadores dos feeds, artigos vistos): um item so continua guardado enquanto
aparecer no site ou em alguma fonte lida. Sumiu de tudo ha mais de FOLGA_DIAS dias,
apaga. A folga existe porque um site pode falhar por algumas horas; sem ela, os itens
dele voltariam como "NOVO HOJE" e seriam baixados e resumidos de novo.

Para isso o estado guarda so uma marca curta por item presente: _presente[hash] = quando.
"""
import hashlib
import time

FOLGA_DIAS = 3


def marca(chave):
    return hashlib.sha1(str(chave).encode()).hexdigest()[:12]


def faxina(estado, links, guids, log=print):
    """links/guids: tudo o que apareceu nesta execucao (fontes lidas, feeds
    reaproveitados, artigos das revistas, site)."""
    agora = time.time()
    primeira = "_presente" not in estado
    presente = estado.setdefault("_presente", {})
    for x in links:
        presente[marca(x)] = round(agora)
    for g in guids:
        presente[marca("g:" + g)] = round(agora)
    limite = agora - FOLGA_DIAS * 86400
    for k in [k for k, v in presente.items() if v < limite]:
        del presente[k]

    if primeira:     # sem registro anterior: so marca; a faxina comeca na proxima execucao
        log(f"[FAXINA] primeira execução: {len(presente)} itens marcados; a limpeza começa na próxima")
        return

    def vivo(link):
        return marca(link) in presente

    def vivo_guid(guid):
        return marca("g:" + guid) in presente

    apagados = {}

    def limpar(nome, dic, teste):
        if not isinstance(dic, dict):
            return
        fora = [k for k in dic if not teste(k)]
        for k in fora:
            del dic[k]
        if fora:
            apagados[nome] = len(fora)

    limpar("resumos", estado.get("_resumos"), vivo)
    limpar("checagens de conteúdo", estado.get("_conteudo"), vivo)
    limpar("datas do PCI", estado.get("_pci"), vivo)
    limpar("visto no site", estado.get("_visto_site"), vivo_guid)
    artigos = estado.get("_artigos_dia") or {}
    limpar("artigos já vistos", artigos.get("vistos"), vivo)
    limpar("artigos na fila", artigos.get("fila"), vivo)
    # identificadores de cada feed (guid -> data em que entrou)
    for slug, dic in list(estado.items()):
        if slug.startswith("_") or not isinstance(dic, dict):
            continue
        antes = len(dic)
        estado[slug] = {g: v for g, v in dic.items() if vivo_guid(g)}
        if antes != len(estado[slug]):
            apagados["identificadores de feeds"] = apagados.get("identificadores de feeds", 0) + antes - len(estado[slug])
        mapa = (estado.get("_guids") or {}).get(slug)
        if isinstance(mapa, dict):
            estado["_guids"][slug] = {k: v for k, v in mapa.items() if v in estado[slug]}
    # restos de versoes antigas
    for velho in ("_temas", "_artigos_temas", "_ia"):
        if estado.pop(velho, None) is not None:
            apagados[velho] = 1
    if apagados:
        log("[FAXINA] apagado do estado (saiu do site e das fontes há mais de "
            f"{FOLGA_DIAS} dias): " + ", ".join(f"{n} {k}" for k, n in apagados.items()))
