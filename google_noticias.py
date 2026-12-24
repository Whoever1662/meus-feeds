"""v169: endereco de verdade de uma noticia do Google Noticias.

O link do RSS do Google Noticias (news.google.com/rss/articles/CBMi...) nao abre a noticia sem navegador: a pagina
so tem um codigo. O proprio Google devolve o endereco do jornal em dois passos (o mesmo que o navegador faz):
  1. abre news.google.com/rss/articles/<id> e le a assinatura e a hora (data-n-a-sg e data-n-a-ts);
  2. manda as duas para news.google.com/_/DotsSplashUi/data/batchexecute, que responde com o endereco.
Se qualquer passo falhar (o Google mudou a pagina, bloqueou o servidor...), devolve None e o item fica
sem leitura, como antes. O resultado fica guardado em estado["_gn_url"] para nao pedir de novo.
"""
import json
import re
import time
from urllib.parse import quote, urlsplit

import requests

_CAB = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36",
        "Accept-Language": "pt-BR,pt;q=0.9"}
_CACHE = {}          # carregado do estado por carregar(); gn_url -> {"u": endereco ou "", "quando": ts}
DIAS_CACHE = 60


def carregar(estado):
    _CACHE.clear()
    _CACHE.update(estado.get("_gn_url") or {})


def salvar(estado):
    limite = time.time() - DIAS_CACHE * 86400
    estado["_gn_url"] = {k: v for k, v in _CACHE.items() if v.get("quando", 0) >= limite}


def _id(url):
    m = re.search(r"/(?:rss/)?articles/([A-Za-z0-9_-]+)", url or "")
    return m.group(1) if m else ""


def _ler_resposta(texto):
    """v170: endereco na resposta do batchexecute, lido como JSON (o endereco pode vir com \\u003d, \\u0026...)."""
    for linha in (texto or "").splitlines():
        if "garturlres" not in linha:
            continue
        try:
            for bloco in json.loads(linha):
                if isinstance(bloco, list) and len(bloco) > 2 and isinstance(bloco[2], str) and "garturlres" in bloco[2]:
                    dado = json.loads(bloco[2])
                    u = dado[1] if isinstance(dado, list) and len(dado) > 1 else ""
                    if isinstance(u, str) and u.startswith("http") and "google." not in urlsplit(u).netloc:
                        return u
        except (ValueError, TypeError):
            pass
        m = re.search(r'garturlres\\",\\"(https?://.+?)\\"', linha)
        if m:
            u = m.group(1).encode().decode("unicode_escape")
            if "google." not in urlsplit(u).netloc:
                return u
    return None


def endereco_real(url, sessao=None):
    """Endereco da noticia original, ou None se nao der para descobrir agora."""
    if "news.google." not in (url or ""):
        return url
    guardado = _CACHE.get(url)
    if guardado is not None:
        if guardado.get("u"):
            return guardado["u"]
        if time.time() - guardado.get("quando", 0) < 86400:
            return None                      # falhou ha menos de um dia: nao insiste
    s = sessao or requests
    gid = _id(url)
    real = None
    try:
        if gid:
            r = s.get(f"https://news.google.com/rss/articles/{gid}", headers=_CAB, timeout=25)
            sg = re.search(r'data-n-a-sg="([^"]+)"', r.text)
            ts = re.search(r'data-n-a-ts="([^"]+)"', r.text)
            if sg and ts:
                pedido = ('["garturlreq",[["X","X",["X","X"],null,null,1,1,"US:en",null,1,null,null,null,null,null,0,1],'
                          '"X","X",1,[1,1,1],1,1,null,0,0,null,0],"' + gid + '",' + ts.group(1) + ',"' + sg.group(1) + '"]')
                corpo = "f.req=" + quote(json.dumps([[["Fbv4je", pedido, None, "generic"]]]))
                r2 = s.post("https://news.google.com/_/DotsSplashUi/data/batchexecute", data=corpo, timeout=25,
                            headers={**_CAB, "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8"})
                real = _ler_resposta(r2.text)
    except Exception as exc:              # rede, mudanca do Google: fica sem leitura
        print(f"[GOOGLE NOTICIAS] não achei o endereço de {gid[:20]}…: {exc}")
    _CACHE[url] = {"u": real or "", "quando": time.time()}
    return real
