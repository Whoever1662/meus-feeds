"""Salario das vagas no exterior convertido para reais por mes (aproximado).

Taxas do Banco Central Europeu pela API Frankfurter (gratis, sem chave), guardadas
por um dia no estado. Se a API falhar, usa as ultimas taxas guardadas; se nunca houve,
nao converte.
"""
import re
import time

import requests

API = "https://api.frankfurter.dev/v2/rates?base=eur&quotes="
MOEDAS = ["brl", "usd", "gbp", "chf", "jpy", "sek", "nok", "dkk", "pln", "czk", "cad", "aud", "cny", "krw",
          "sgd", "hkd", "ils", "nzd", "huf"]
VALIDADE = 24 * 3600


def taxas(estado, log=print):
    """{moeda: quanto vale 1 unidade em reais}."""
    guardado = estado.setdefault("_cambio", {})
    if guardado.get("eur") and time.time() - guardado.get("q", 0) < VALIDADE:
        return _em_reais(guardado["eur"])
    try:
        resp = requests.get(API + ",".join(MOEDAS), timeout=20,
                            headers={"User-Agent": "meus-feeds (conversao de salario, 1x por dia)"})
        resp.raise_for_status()
        dados = resp.json()
        if isinstance(dados, list):                       # formato v2: lista de {quote, rate}
            eur = {d["quote"].lower(): float(d["rate"]) for d in dados if d.get("quote")}
        else:                                             # formato antigo: {"rates": {...}}
            eur = {k.lower(): float(v) for k, v in (dados.get("rates") or {}).items()}
        if "brl" in eur:
            guardado.update({"eur": eur, "q": round(time.time()), "data": time.strftime("%d/%m/%Y")})
    except Exception as exc:
        log(f"[CAMBIO] taxas indisponíveis ({str(exc)[:80]}); uso as últimas guardadas")
    return _em_reais(guardado.get("eur") or {})


def _em_reais(eur):
    if "brl" not in eur:
        return {}
    brl = eur["brl"]
    reais = {"eur": brl}
    for moeda, taxa in eur.items():
        if taxa:
            reais[moeda] = brl / taxa
    return reais


# moeda pelo simbolo ou codigo
_MOEDA = [(r"\bchf\b|\bfr\.", "chf"), (r"£|\bgbp\b|\bpounds?\b", "gbp"), (r"€|\beur\b|\beuros?\b", "eur"),
          (r"\bsek\b", "sek"), (r"\bnok\b", "nok"), (r"\bdkk\b", "dkk"), (r"\bpln\b|\bzl\b|zł", "pln"),
          (r"\bczk\b|\bkc\b|kč", "czk"), (r"\bjpy\b|¥|\byen\b", "jpy"), (r"\bcny\b|\brmb\b|\byuan\b", "cny"),
          (r"\bkrw\b|₩", "krw"), (r"\bsgd\b|(?<![a-z])s\$", "sgd"), (r"\bhkd\b|hk\$", "hkd"), (r"\bils\b|₪|\bnis\b", "ils"),
          (r"\bnzd\b|nz\$", "nzd"), (r"\bhuf\b", "huf"), (r"\bcad\b|(?<![a-z])c\$", "cad"), (r"\baud\b|(?<![a-z])a\$", "aud"),
          (r"\busd\b|us\$|\$", "usd")]
_NUM = re.compile(r"(\d{1,3}(?:[.,\s ]\d{3})+(?:[.,]\d{1,2})?|\d+(?:[.,]\d+)?)\s*(k\b|mil\b|thousand)?", re.I)
_ANO = re.compile(r"per year|per annum|p\.\s?a\.|annual|yearly|/\s?year|/\s?yr|a year|ao ano|por ano|anual", re.I)
_MES = re.compile(r"per month|monthly|/\s?month|/\s?mo\b|a month|por mes|por mês|mensal", re.I)
_HORA = re.compile(r"per hour|hourly|/\s?h(?:our)?\b", re.I)


def _numero(txt, sufixo):
    t = txt.replace(" ", " ").replace(" ", "")
    if re.search(r"[.,]\d{3}$", t) or re.search(r"[.,]\d{3}[.,]", t):
        # 52,000 / 52.000 / 4.500,00 -> separador de milhar
        t = re.sub(r"[.,](\d{2})$", r"_\1", t)        # centavos no fim
        t = t.replace(".", "").replace(",", "").replace("_", ".")
    else:
        t = t.replace(",", ".")
    try:
        v = float(t)
    except ValueError:
        return None
    return v * 1000 if sufixo else v


def salario_em_reais(texto, reais):
    """'≈ R$ 25 mil/mês (bruto, € 52.000/ano)' ou None."""
    if not texto or not reais:
        return None
    baixo = texto.lower()
    if re.search(r"r\s?\$|\breais\b|\bbrl\b", baixo):
        return None                           # ja esta em reais: nada a converter
    moeda = next((m for padrao, m in _MOEDA if re.search(padrao, baixo)), None)
    if not moeda or moeda not in reais or _HORA.search(baixo):
        return None
    valores = []
    for m in _NUM.finditer(texto):
        v = _numero(m.group(1), m.group(2))
        if v and v >= 100:                    # ignora "2 years", "100%" etc.
            valores.append(v)
    if not valores:
        return None
    valor = sum(valores[:2]) / len(valores[:2])          # faixa "52,000 - 58,000": a media
    limite_anual = 15000 * (reais.get("eur", 6) / reais[moeda])   # ~15 mil EUR em outra moeda
    if _ANO.search(baixo):
        mensal = valor / 12
    elif _MES.search(baixo):
        mensal = valor
    else:
        mensal = valor / 12 if valor >= limite_anual else valor
    em_reais = mensal * reais[moeda]
    if em_reais < 1000 or em_reais > 400000:              # leitura improvavel
        return None
    mil = em_reais / 1000
    return f"≈ R$ {mil:,.1f} mil/mês".replace(",", "X").replace(".", ",").replace("X", ".")
