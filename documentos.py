"""Leitura automatica dos documentos de um concurso (v136).

Serve a aba Acompanhando e as fichas dos concursos (ver fichas.py):
    data_auto(titulo, contexto, link)   data do documento pelo titulo, pelo texto em volta do link ou pelo endereco
    data_do_documento(texto)            data em que o documento foi assinado/publicado ("Natal, 5 de novembro de 2026")
    cronograma_do_texto(texto, ref)     etapas com data lidas do cronograma do edital ou de uma retificacao
    ler(link, estado, orcamento)        baixa o documento (PDF ou pagina) uma vez e guarda data e cronograma

Os documentos lidos ficam guardados em estado["_docs"] (por link), para nao baixar de novo.
Os PDFs servidos como "download" (application/octet-stream, como no SIGRH das federais)
sao reconhecidos pelo inicio do arquivo (%PDF) e lidos normalmente.
"""
import datetime
import hashlib
import io
import re
import time

import resumir

FUSO = datetime.timezone(datetime.timedelta(hours=-3))
GUARDAR_DIAS = 400               # documento lido fica guardado por esse tempo
TENTAR_DE_NOVO_H = 48            # documento que falhou: tenta de novo depois disso
MAX_ETAPAS = 30
MAX_PAGINAS_PDF = 40

_MESES = {"janeiro": 1, "fevereiro": 2, "marco": 3, "abril": 4, "maio": 5, "junho": 6, "julho": 7,
          "agosto": 8, "setembro": 9, "outubro": 10, "novembro": 11, "dezembro": 12}
_MES_RX = "|".join(_MESES)
_DATA_NUM = re.compile(r"(?<![\d/])(\d{1,2})\s?[/.]\s?(\d{1,2})\s?[/.]\s?(\d{4}|\d{2})(?![\d/])")
_DATA_EXT = re.compile(r"\b(\d{1,2})(?:o|º|°)?\s+de\s+(" + _MES_RX + r")\s+de\s+(\d{4})")
_DATA_CURTA = re.compile(r"(?<![\d/.])(\d{1,2})/(\d{1,2})(?![\d/])")
_DATA_URL = re.compile(r"(?<!\d)(20\d\d)[-_]?(0[1-9]|1[0-2])[-_]?(0[1-9]|[12]\d|3[01])(?!\d)")
# "Natal, 05 de novembro de 2026", "Fortaleza/CE, 5 de ..."; "publicado em 05/11/2026"
_ASSINATURA = re.compile(r"[a-z][a-z' ]{2,40}(?:/[a-z]{2}|-[a-z]{2})?,\s*(?:em\s+)?(\d{1,2})(?:o|º|°)?\s+de\s+("
                         + _MES_RX + r")\s+de\s+(\d{4})")
_PUBLICADO = re.compile(r"(?:publicad[oa]|divulgad[oa]|data de publicacao|publicacao)\s*(?:em|:)?\s*"
                        r"(\d{1,2})/(\d{1,2})/(\d{4})")
_ANCORA_CRONO = re.compile(r"cronograma|calendario (?:do concurso|das? (?:etapas|atividades|provas))|"
                           r"datas? (?:previstas?|provaveis)|quadro de (?:datas|etapas)")
_EVENTO = re.compile(r"inscric|isenc|homolog|prova|resultado|recurso|gabarito|divulgac|convoca|posse|titulo|"
                     r"didatic|entrevista|memorial|defesa|sorteio|local de|ensalamento|pagamento|taxa|boleto|"
                     r"heteroidentific|pericia|curso de formacao|nomeac|classifica|aplicacao|entrega|"
                     r"publicacao do (?:edital|resultado)|matricula|avaliacao|exame|apresentacao")
_LIXO_LINHA = re.compile(r"^(?:\d+|pagina \d+|p\. ?\d+)$")


def _ts(ano, mes, dia, hora=12):
    try:
        ano = int(ano)
        if ano < 100:
            ano += 2000
        return datetime.datetime(ano, int(mes), int(dia), hora, 0, tzinfo=FUSO).timestamp()
    except (TypeError, ValueError):
        return None


def _plausivel(ts, agora=None, futuro_dias=800):
    agora = agora or time.time()
    return ts is not None and agora - 4 * 365 * 86400 < ts < agora + futuro_dias * 86400


def _norm(texto):
    return resumir.sem_acento(texto or "").lower()


def data_auto(titulo="", contexto="", link=""):
    """Data de um documento sem data marcada: no titulo, no texto do bloco do link ou no endereco
    (so datas completas; "uploads/2026/11/" sozinho nao diz o dia e nao conta)."""
    agora = time.time()
    for texto in (titulo, contexto):
        t = _norm(texto)
        for m in _DATA_NUM.finditer(t):
            ts = _ts(m.group(3), m.group(2), m.group(1))
            if _plausivel(ts, agora, 3):
                return ts
        for m in _DATA_EXT.finditer(t):
            ts = _ts(m.group(3), _MESES[m.group(2)], m.group(1))
            if _plausivel(ts, agora, 3):
                return ts
    for m in _DATA_URL.finditer(link or ""):
        ts = _ts(m.group(1), m.group(2), m.group(3))
        if _plausivel(ts, agora, 3):
            return ts
    return None


def data_do_documento(texto):
    """Data em que o documento foi publicado ou assinado. Prefere "publicado em ..." e,
    depois, a ULTIMA linha de assinatura ("Cidade, 5 de novembro de 2026"). None se nao achar."""
    t = _norm(texto)
    agora = time.time()
    m = _PUBLICADO.search(t)
    if m:
        ts = _ts(m.group(3), m.group(2), m.group(1))
        if _plausivel(ts, agora, 3):
            return ts
    achadas = [_ts(a, _MESES[ms], d) for d, ms, a in _ASSINATURA.findall(t)]
    achadas = [x for x in achadas if _plausivel(x, agora, 3)]
    return achadas[-1] if achadas else None


_BURACO_DATA = re.compile(r"(?i)\s*\b(?:(?:até|ate|em|desde|a partir|de)\s+)?(?:o\s+dia|os\s+dias)\s*(?=[,;:.)]|$)")


def limpar_nome_etapa(s):
    """v156: nome curto e legivel da etapa. Tira o resto que fica quando a data sai do meio da frase
    ("abertas até o dia , com..."); frase longa ou cheia de buracos ("abertas a partir das do dia e
    seguem até as do") vira o nome da etapa ("Início das inscrições"). Vazio se nao sobrar nome."""
    s = re.sub(r"\s+", " ", str(s or "")).strip()
    m = re.search(r"\s*\((início|inicio|fim)\)$", s)
    ponta = ""
    if m:
        ponta = "início" if m.group(1).startswith("in") else "fim"
        s = s[:m.start()]
    s = re.sub(r"\s*(?:\.\.\.|…)$", "", s)
    s = _BURACO_DATA.sub("", s)
    s = re.sub(r"\s+([,;:.])", r"\1", s)
    s = re.sub(r"([,;:])\1+", r"\1", s)
    s = re.sub(r"^(?:A|O|As|Os)\s+(?=[A-ZÁÉÍÓÚÂÊÔ])", "", s)
    antes = None
    while antes != s:
        antes = s
        s = re.sub(r"(?i)\s+(?:no|na|em|o|os|até|ate)\s+dias?$", "", s)
        s = re.sub(r"(?i)(?:^|\s+)(?:das|de|do|dos|a|à|as|às|o|os|até|ate|e|no|na|em|entre)\s*$", "", s).strip(" -–:;|,(")
    n = resumir.sem_acento(s).lower()
    buracos = re.search(r"\b(?:de|das|do|dos|entre os dias|a partir das?|as)\s+(?:a|e|do|da|dia|ate|e seguem)\b|\(ate as\s*\)|"
                        r"\bate as do\b", n)
    if buracos or len(s) > 48:
        if "isencao" in n:
            base = ("Resultado do recurso da isenção" if "recurso" in n and "resultado" in n else
                    "Recurso da isenção" if "recurso" in n else
                    "Resultado da isenção" if "resultado" in n else "Pedido de isenção")
        elif "homolog" in n:
            base = "Homologação das inscrições"
        elif "recurso" in n:
            base = "Recursos"
        elif "inscri" in n:
            base = "Inscrições"
        elif "prova" in n:
            base = "Prova"
        elif "resultado" in n:
            base = "Resultado"
        elif "posse" in n or "nomea" in n:
            base = "Nomeação e posse"
        else:
            base = "Etapa do edital"
        if base == "Inscrições" and ponta:
            return "Início das inscrições" if ponta == "início" else "Fim das inscrições"
        if base == "Pedido de isenção" and ponta:
            return "Início do pedido de isenção" if ponta == "início" else "Fim do pedido de isenção"
        s = base
    return f"{s} ({ponta})" if s and ponta else s


def _nome_evento(linha):
    """Texto da linha sem as datas, horas e conectivos; vazio se sobrar pouco."""
    s = _DATA_NUM.sub(" ", linha)
    s = _DATA_EXT.sub(" ", s)
    s = _DATA_CURTA.sub(" ", s)
    s = re.sub(r"\b\d{1,2}\s?(?:h|:)\s?\d{0,2}(?:min)?\b", " ", s)
    s = re.sub(r"(?i)\b(?:das|de|a|à|as|às|ate|até|e|no|na|dia|dias|periodo|período|data|datas|horario|horário)\s*$", "", s.strip())
    s = re.sub(r"(?i)^(?:\d+(?:\.\d+)*\s*[-–.)]?\s*)", "", s.strip())
    s = re.sub(r"\s+", " ", s).strip(" -–:;|.,()")
    s = re.sub(r"(?i)\s+(?:das|de|a|à|as|às|até|ate|e|no|na)$", "", s)
    return limpar_nome_etapa(s)


def _datas_da_linha(linha, ano_ref):
    """[(ts, inicio_de_periodo?)] das datas da linha, completando o ano das curtas (dd/mm)."""
    t = _norm(linha)
    achadas = []
    for m in _DATA_NUM.finditer(t):
        achadas.append((m.start(), _ts(m.group(3), m.group(2), m.group(1))))
    for m in _DATA_EXT.finditer(t):
        achadas.append((m.start(), _ts(m.group(3), _MESES[m.group(2)], m.group(1))))
    ocupado = [(m.start(), m.end()) for m in _DATA_NUM.finditer(t)]
    for m in _DATA_CURTA.finditer(t):
        if any(a <= m.start() < b for a, b in ocupado):
            continue
        if not (1 <= int(m.group(1)) <= 31 and 1 <= int(m.group(2)) <= 12):
            continue
        achadas.append((m.start(), _ts(ano_ref, m.group(2), m.group(1))))
    achadas = sorted((p, ts) for p, ts in achadas if ts)
    return [ts for _, ts in achadas]


def cronograma_do_texto(texto, ref=None):
    """[(timestamp, nome)] das etapas com data do cronograma de um edital, retificacao ou calendario.

    Procura o trecho depois de "cronograma" (ou "calendario"); sem isso, usa o texto todo, mas so as
    linhas que falam de uma etapa (inscricao, prova, resultado...). Um periodo ("01/12 a 15/12/2026")
    vira inicio e fim. Datas sem ano (dd/mm) recebem o ano das datas completas do trecho."""
    if not texto:
        return []
    ref = ref or time.time()
    orig = texto.replace("\r", "")
    norm = _norm(orig)
    ini, fim = 0, len(orig)
    m = None
    for m_ in _ANCORA_CRONO.finditer(norm):
        # a ancora que vem seguida de datas (o sumario e as citacoes "conforme cronograma" nao contam)
        if len(_DATA_NUM.findall(norm[m_.end(): m_.end() + 700])) + len(_DATA_CURTA.findall(norm[m_.end(): m_.end() + 700])) >= 2:
            m = m_
            break
    if m:
        ini, fim = m.start(), min(len(orig), m.start() + 9000)
    trecho = orig[ini:fim]
    anos = [int(a) for a in re.findall(r"(?<![\d/])\d{1,2}/\d{1,2}/(20\d\d)", trecho)]
    ano_ref = max(set(anos), key=anos.count) if anos else datetime.datetime.fromtimestamp(ref, FUSO).year
    linhas = [re.sub(r"\s+", " ", x).strip() for x in trecho.split("\n")]
    saida, anterior = [], ""
    for i, linha in enumerate(linhas):
        if not linha or _LIXO_LINHA.match(_norm(linha)):
            continue
        datas = _datas_da_linha(linha, ano_ref)
        if not datas:
            if len(linha) >= 4:
                anterior = linha
            continue
        nome = _nome_evento(linha)
        if len(re.sub(r"[^a-zA-ZÀ-ú]", "", nome)) < 5:
            nome = _nome_evento(anterior)                 # tabela do PDF: etapa numa linha, data na seguinte
        if not nome or not _EVENTO.search(_norm(nome)) or _ASSINATURA.search(_norm(linha)):
            anterior = ""
            continue                 # so linhas de etapa (a assinatura "Natal, 5 de ..." nao conta)
        nome = nome[:1].upper() + nome[1:]
        nome = resumir.cortar(nome, 90)
        datas = [d for d in datas if _plausivel(d, ref)]
        if not datas:
            continue
        if len(datas) >= 2 and 0 < datas[-1] - datas[0] <= 120 * 86400:
            saida.append((datas[0], f"{nome} (início)"))
            saida.append((datas[-1], f"{nome} (fim)"))
        else:
            saida.append((datas[0], nome))
        anterior = ""
    vistos, limpos = set(), []
    for ts, nome in sorted(saida):
        chave = (datetime.datetime.fromtimestamp(ts, FUSO).date(), _norm(nome)[:40])
        if chave not in vistos:
            vistos.add(chave)
            limpos.append((ts, nome))
    return limpos[:MAX_ETAPAS]


def _texto_pdf_bytes(dados, origem=""):
    import logging
    logging.getLogger("pypdf").setLevel(logging.ERROR)
    from pypdf import PdfReader
    leitor = PdfReader(io.BytesIO(dados))
    partes = []
    for i, pagina in enumerate(leitor.pages):
        if i >= MAX_PAGINAS_PDF:
            break
        partes.append(pagina.extract_text() or "")
    import ocr
    return ocr.completar("\n".join(partes), dados, origem)     # v137: PDF escaneado


def baixar_texto(link, baixar=None, condicional_ok=False):
    """(texto, e_pdf, hash) do documento, ou None se o site respondeu 304 (nao mudou desde a ultima
    leitura; so com condicional_ok). PDF reconhecido pelo tipo, pelo nome do arquivo no cabecalho
    (Content-Disposition) ou pelo inicio "%PDF"; Word/planilha/ZIP ficam sem texto.
    O hash (sha1 dos bytes) so vale para PDF: e o que mostra que um edital foi trocado no site."""
    import condicional
    baixar = baixar or resumir.baixar
    resumir._pausa_por_site(link)
    cab = condicional.cabecalhos(link, resumir.CABECALHOS, forcar=True) if condicional_ok else dict(resumir.CABECALHOS)
    resp = baixar(link, headers=cab, timeout=60)
    if getattr(resp, "status_code", 200) == 304:
        condicional.anotar(link, resp)
        return None
    resp.raise_for_status()
    condicional.anotar(link, resp)
    cab = getattr(resp, "headers", None) or {}
    tipo = cab.get("Content-Type", "").lower()
    nome = cab.get("Content-Disposition", "").lower()
    dados = resp.content or b""
    if len(dados) > getattr(resumir, "MAX_PDF_BYTES", 25_000_000):
        raise ValueError("arquivo grande demais")
    if dados[:5] == b"%PDF-" or "pdf" in tipo or ".pdf" in nome:
        return _texto_pdf_bytes(dados, link), True, hashlib.sha1(dados).hexdigest()[:16]
    if any(x in tipo for x in ("msword", "officedocument", "ms-excel", "opendocument", "zip")) or \
            re.search(r"\.(?:docx?|xlsx?|odt|ods|zip|rar)\b", nome):
        return "", False, None
    texto = resp.text if hasattr(resp, "text") else dados.decode("utf-8", "ignore")
    return resumir.texto_da_pagina(texto), False, None


def _registro(texto, pdf, h, agora):
    g = {"q": round(agora), "pdf": pdf, "d": data_do_documento(texto),
         "cron": [[round(t), n] for t, n in cronograma_do_texto(texto, agora)]}
    if h:
        g["h"] = h
    return g


def ler(link, estado, orcamento=None, baixar=None, agora=None):
    """{"d": data do documento, "cron": [[ts, nome]], "q": quando, "pdf": bool, "h": hash} do link, lendo no
    maximo uma vez (guardado em estado["_docs"]). Sem orcamento (orcamento["ler"] == 0), so devolve o guardado."""
    agora = agora or time.time()
    docs = estado.setdefault("_docs", {})
    g = docs.get(link)
    if g and (not g.get("erro") or agora - g.get("q", 0) < TENTAR_DE_NOVO_H * 3600):
        return g
    if orcamento is not None:
        if orcamento.get("ler", 0) <= 0:
            return g or {}
        orcamento["ler"] -= 1
    try:
        texto, pdf, h = baixar_texto(link, baixar)
    except Exception as exc:
        g = docs[link] = {"q": round(agora), "erro": str(exc)[:120]}
        return g
    g = docs[link] = _registro(texto, pdf, h, agora)
    if texto and pdf:
        TEXTOS[link] = texto
    return g


def reconferir(link, estado, orcamento, baixar=None, agora=None):
    """v137: baixa de novo um documento ja lido (com pedido condicional: se o site responde 304, nada
    e baixado) e compara o hash. Devolve "mudou" (arquivo trocado: data e cronograma relidos),
    "igual" ou "" (nao deu para conferir)."""
    agora = agora or time.time()
    g = (estado.get("_docs") or {}).get(link)
    if not g or g.get("erro") or not g.get("pdf") or link in TEXTOS or orcamento.get("ler", 0) <= 0:
        return ""
    orcamento["ler"] -= 1
    try:
        r = baixar_texto(link, baixar, condicional_ok=True)
    except Exception:
        return ""
    g["c"] = round(agora)
    if r is None:
        return "igual"
    texto, pdf, h = r
    if pdf and texto:
        TEXTOS[link] = texto
    if g.get("h") and h and h != g["h"]:
        novo = _registro(texto, pdf, h, agora)
        novo["c"], novo["trocado"] = round(agora), round(agora)
        estado["_docs"][link] = novo
        return "mudou"
    if h:
        g["h"] = h
    return "igual"


TEXTOS = {}                      # texto dos documentos lidos nesta rodada (nao vai para o estado)


def faxina(estado, agora=None):
    agora = agora or time.time()
    docs = estado.get("_docs") or {}
    for k in [k for k, v in docs.items() if agora - v.get("q", 0) > GUARDAR_DIAS * 86400]:
        del docs[k]


def datar_acompanhando(entradas, estado, orcamento=None, baixar=None, log=print):
    """Aba Acompanhando (paginas do bloco acompanhando de fontes.yml): documento sem data na pagina
    ganha a data lida nele, e o cronograma dele entra nas etapas do concurso (e["cronograma"])."""
    lidos = 0
    for e in sorted((x for x in entradas if x.get("aba") == "acompanhando"),
                    key=lambda x: -(x.get("visto") or 0)):
        antes = (estado.get("_docs") or {}).get(e.get("link"))
        g = ler(e["link"], estado, orcamento, baixar)
        if g is not antes and g:
            lidos += 1
        if not e.get("publicado") and g.get("d"):
            e["publicado"] = g["d"]
            e["data_lida"] = True
        if g.get("cron"):
            e["cronograma"] = g["cron"]
    if lidos:
        log(f"[DOCUMENTOS] {lidos} documento(s) de concursos acompanhados lidos para achar datas e cronograma")
