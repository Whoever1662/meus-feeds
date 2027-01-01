"""Pedidos condicionais (v137): nao baixar de novo o que nao mudou.

Quando um site manda ETag ou Last-Modified numa pagina, o sistema guarda esses validadores em
estado["_http"] e, na rodada seguinte, pede a pagina com If-None-Match / If-Modified-Since. Se o
site responde 304 (nada mudou), a pagina nao e baixada de novo: os itens lidos da ultima vez sao
reaproveitados. Assim as 6 rodadas por dia pesam menos para os sites e para o Actions.

Cuidados:
    - so pede condicional quando ha itens guardados para TODAS as configuracoes que usam a pagina
      (se o feeds.yml mudou, baixa inteiro);
    - a cada BAIXAR_INTEIRO_H horas baixa inteiro mesmo assim (site que manda ETag errado);
    - os itens guardados ocupam no maximo LIMITE_BYTES do estado.json (os mais antigos saem primeiro);
    - quem nao manda ETag nem Last-Modified continua sendo baixado sempre, como antes.
Nada aqui desliga a verificacao de certificado: so acrescenta cabecalhos ao pedido.
"""
import copy
import json
import time

BAIXAR_INTEIRO_H = 72
GUARDAR_DIAS = 21
LIMITE_BYTES = 1_200_000

_V = {}            # url -> {"e": etag, "m": last-modified, "q": ultimo download inteiro, "u": ultimo uso, "it": {...}}
_B = {}            # v156: url -> {"q": quando, "it": {assinatura: {"i": itens, "b": brutos}}} (sites instaveis)
BOA_DIAS = 30
ELEGIVEIS = set()  # urls que podem ser pedidas com condicional nesta rodada
CONTA = {"304": 0, "200": 0}


def carregar(estado):
    _V.clear()
    _V.update(estado.get("_http") or {})
    _B.clear()
    _B.update(estado.get("_boa") or {})
    ELEGIVEIS.clear()
    CONTA.update({"304": 0, "200": 0})


def _cab(resp, nome):
    cab = getattr(resp, "headers", None) or {}
    try:
        return (cab.get(nome) or "").strip()
    except Exception:
        return ""


def elegivel(url, assinaturas, agora=None):
    """A pagina pode ser pedida com condicional: tem validador recente e itens para todas as configuracoes."""
    agora = agora or time.time()
    v = _V.get(url)
    if not v or not (v.get("e") or v.get("m")):
        return False
    if agora - v.get("q", 0) > BAIXAR_INTEIRO_H * 3600:
        return False
    return all(a in (v.get("it") or {}) for a in assinaturas)


def marcar(url, assinaturas, agora=None):
    if elegivel(url, assinaturas, agora):
        ELEGIVEIS.add(url)


def cabecalhos(url, base, forcar=False):
    """Cabecalhos do pedido; com os validadores so se a pagina for elegivel (ou forcar)."""
    h = dict(base or {})
    v = _V.get(url)
    if v and (forcar or url in ELEGIVEIS):
        if v.get("e"):
            h["If-None-Match"] = v["e"]
        if v.get("m"):
            h["If-Modified-Since"] = v["m"]
    return h


def anotar(url, resp, agora=None):
    """Guarda os validadores de uma resposta 200 e conta os 304."""
    agora = round(agora or time.time())
    codigo = getattr(resp, "status_code", 0)
    v = _V.get(url) or {}
    if codigo == 304:
        CONTA["304"] += 1
        v["u"] = agora
        _V[url] = v
        return
    if codigo != 200:
        return
    CONTA["200"] += 1
    e, m = _cab(resp, "ETag")[:200], _cab(resp, "Last-Modified")[:60]
    if not (e or m):
        _V.pop(url, None)          # site sem validador: nada a guardar
        return
    v.pop("it", None)              # baixada inteira: os itens sao lidos e guardados de novo
    v.update({"e": e, "m": m, "q": agora, "u": agora})
    _V[url] = v


def guardar_itens(url, assinatura, itens, brutos):
    """Itens lidos de uma pagina que tem validador, para reaproveitar quando ela responder 304."""
    v = _V.get(url)
    if not v or not (v.get("e") or v.get("m")):
        return
    try:
        guardados = json.loads(json.dumps(itens, ensure_ascii=False))
    except (TypeError, ValueError):
        return                     # item com algo que nao vai para o estado.json: nao guarda
    v.setdefault("it", {})[assinatura] = {"i": guardados, "b": brutos}


def itens_guardados(url, assinatura):
    g = ((_V.get(url) or {}).get("it") or {}).get(assinatura)
    if not g:
        return None
    return copy.deepcopy(g["i"]), g.get("b", len(g["i"]))


def guardar_boa(url, assinatura, itens, brutos, agora=None):
    """v156: ultima leitura boa de uma pagina de site instavel (vale mesmo sem ETag)."""
    try:
        guardados = json.loads(json.dumps(itens[:60], ensure_ascii=False))
    except (TypeError, ValueError):
        return
    b = _B.setdefault(url, {})
    b["q"] = round(agora or time.time())
    b.setdefault("it", {})[assinatura] = {"i": guardados, "b": brutos}


def itens_recentes(url, assinatura, dias=3, agora=None):
    """v156: itens da ultima leitura boa, se tiver no maximo `dias` (pagina que falhou nesta rodada).
    Site instavel: a copia propria (_B), que dura BOA_DIAS; os outros: a do pedido condicional."""
    agora = agora or time.time()
    b = _B.get(url) or {}
    g = (b.get("it") or {}).get(assinatura)
    if g and agora - b.get("q", 0) <= BOA_DIAS * 86400:
        return copy.deepcopy(g["i"]), g.get("b", len(g["i"]))
    v = _V.get(url) or {}
    if agora - (v.get("u") or v.get("q") or 0) > dias * 86400:
        return None
    return itens_guardados(url, assinatura)


def validadores(link):
    """(etag, last-modified) guardados para um link (fichas e editais usam o mesmo cofre)."""
    v = _V.get(link) or {}
    return v.get("e") or "", v.get("m") or ""


def salvar(estado, agora=None):
    agora = agora or time.time()
    for url in [u for u, v in _V.items() if agora - v.get("u", v.get("q", 0)) > GUARDAR_DIAS * 86400]:
        del _V[url]
    # limite de tamanho: tira os itens das paginas usadas ha mais tempo
    tamanho = len(json.dumps(_V, ensure_ascii=False, separators=(",", ":")))
    for url in sorted(_V, key=lambda u: _V[u].get("u", 0)):
        if tamanho <= LIMITE_BYTES:
            break
        it = _V[url].pop("it", None)
        if it:
            tamanho -= len(json.dumps(it, ensure_ascii=False, separators=(",", ":")))
            _V[url]["q"] = 0       # sem itens, a proxima leitura e inteira
    estado["_http"] = dict(_V)
    for url in [u for u, b in _B.items() if agora - b.get("q", 0) > BOA_DIAS * 86400]:
        del _B[url]
    estado["_boa"] = dict(_B)


def resumo():
    # v158: sem jargao (304, validador) na pagina Saude das fontes
    n1, n2 = CONTA['304'], CONTA['200']
    return (f"Nesta atualização, {n1} {'página não tinha mudado' if n1 == 1 else 'páginas não tinham mudado'} desde a "
            f"leitura anterior e {n2} {'foi lida' if n2 == 1 else 'foram lidas'} de novo por inteiro.")
