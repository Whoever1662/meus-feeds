"""v149: checagem diaria dos links dos editais e oportunidades do site.

Uma vez por dia (na primeira rodada depois das 7h) abre o link de cada item, em paralelo e com
tempo maximo de CHECAGEM_SEGUNDOS para a checagem toda, para nao atrasar a rodada.
So conta como quebrado o que o servidor diz que nao existe (404, 410) ou um endereco que nem
existe mais (dominio fora do ar). Bloqueio de robo (403), lentidao e erro 500 nao contam:
muitos sites do governo fazem isso e o link funciona no navegador.
  - 2 dias seguidos quebrado: o item ganha o selo "link fora do ar";
  - 4 dias seguidos: o item sai do site (o feed nao muda).
Se o link voltar a abrir, o contador zera."""
import concurrent.futures as cf
import datetime
import time

import requests

CHECAGEM_SEGUNDOS = 60
TIMEOUT = 8
DIAS_SELO, DIAS_SAI = 2, 4
ABAS = {"concursos", "farmacia", "oportunidades"}
RESUMO = {"linha": ""}


def _testar(link, cabecalhos):
    """True = abre, False = quebrado (404/410/dominio sumiu), None = nao da para saber."""
    try:
        r = requests.head(link, headers=cabecalhos, timeout=TIMEOUT, allow_redirects=True)
        if r.status_code in (403, 405, 501) or r.status_code >= 500:
            r = requests.get(link, headers=cabecalhos, timeout=TIMEOUT, allow_redirects=True, stream=True)
            r.close()
        if r.status_code in (404, 410):
            return False
        return True if r.status_code < 400 else None
    except requests.exceptions.ConnectionError as exc:
        texto = str(exc)
        return False if ("NameResolution" in texto or "Name or service not known" in texto
                         or "nodename nor servname" in texto) else None
    except Exception:  # noqa: BLE001  (timeout, SSL, etc.: nao conta)
        return None


def checar(estado, entradas, agora_br, cabecalhos):
    """Marca (e depois tira) os itens com link quebrado. Devolve a lista de entradas que ficam."""
    guardado = estado.setdefault("_links", {})
    hoje = agora_br.date().isoformat()
    links = {e["link"] for e in entradas if e.get("aba") in ABAS and str(e.get("link") or "").startswith("http")}
    if estado.get("_links_dia") != hoje and agora_br.hour >= 7 and links:
        estado["_links_dia"] = hoje
        inicio = time.time()
        testados = quebrados = 0
        pool = cf.ThreadPoolExecutor(max_workers=12)
        futuros = {pool.submit(_testar, link, cabecalhos): link for link in links}
        try:
            for fut in cf.as_completed(futuros, timeout=CHECAGEM_SEGUNDOS):
                link, ok = futuros[fut], fut.result()
                testados += 1
                if ok is True:
                    guardado.pop(link, None)
                elif ok is False:
                    quebrados += 1
                    g = guardado.setdefault(link, {"dias": 0})
                    g["dias"], g["ultimo"] = g["dias"] + 1, hoje
        except cf.TimeoutError:
            pass
        pool.shutdown(wait=False, cancel_futures=True)
        print(f"[LINKS] {testados} de {len(links)} links conferidos em {time.time() - inicio:.0f} s; "
              f"{quebrados} não abriram")
    for link in [k for k in guardado if k not in links]:
        del guardado[link]
    ficam, marcados, saem = [], 0, 0
    for e in entradas:
        dias = (guardado.get(e.get("link")) or {}).get("dias", 0)
        if dias >= DIAS_SAI and not e.get("ficha_seguida"):
            saem += 1
            continue
        if dias >= DIAS_SELO:
            e["link_quebrado"] = True
            marcados += 1
        ficam.append(e)
    if saem:
        print(f"[LINKS] {saem} itens com link quebrado há {DIAS_SAI} dias ou mais saíram do site")
    RESUMO["linha"] = (f"Links dos editais: {marcados} com o selo \"link fora do ar\" (não abrem há {DIAS_SELO} dias "
                       f"ou mais) e {saem} retirados do site (há {DIAS_SAI} dias ou mais)." if marcados or saem else
                       "Links dos editais: todos abriram na última conferência diária.")
    return ficam
