"""Resumo automatico de editais para os feeds, so com regras (sem IA).

Para cada item de um feed com "resumir: true":
  1. abre a pagina do item e, se houver, ate 2 PDFs do edital;
  2. procura no texto, por regras, as informacoes que um candidato precisa:
     instituicao, do que se trata, cargo e vagas, titulacao, remuneracao,
     regime, inscricoes, isencao, taxa, data e local da prova, resultado,
     temas da prova e banca;
  3. monta uma descricao em HTML para o leitor de RSS.

Cada link e resumido uma vez (cache em docs/estado.json). Quando as regras
melhoram, VERSAO sobe e os resumos antigos sao refeitos aos poucos.
"""

import datetime
import hashlib
import html
import io
import json
import re
import time
import unicodedata
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

VERSAO = 6                  # suba quando mudar as regras, para refazer os resumos
RESUMOS_PRIMEIRA_VEZ = 30   # na 1a geracao de um feed, resume so os 30 mais novos;
                            # depois disso, todo item novo e resumido, sem limite
MAX_PDF_BYTES = 25 * 1024 * 1024
MAX_PDF_PAGINAS = 120
MAX_PDFS = 10               # le todos os PDFs da pagina do item (edital primeiro), ate 10
REGRA_VERSAO = 3            # mude para checar de novo todos os itens
EM_PARALELO = 8
REFAZER_POR_VEZ = 100       # resumos antigos refeitos por feed em cada execucao             # itens resumidos ao mesmo tempo (downloads em paralelo)
CABECALHOS = {
    "User-Agent": ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"),
    "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.8",
}

MESES = ("janeiro|fevereiro|marco|abril|maio|junho|julho|agosto|setembro|"
         "outubro|novembro|dezembro")
_DATA = (rf"(?:(?<![\d./])\d{{1,2}}/\d{{1,2}}(?:/\d{{2,4}})?(?![\d/])"
         rf"|\d{{1,2}}(?:º|o)?\s+de\s+(?:{MESES})(?:\s+de\s+\d{{4}})?)")
# Periodo ("05/01/2027 a 04/02/2027", "5 a 20 de janeiro de 2027") ou data unica.
PERIODO_RE = re.compile(
    rf"(?:(?:de|entre)\s+)?((?<![\d./])\d{{1,2}}(?:/\d{{1,2}}(?:/\d{{2,4}})?)?\s*(?:a|ate|e|-|–)\s*{_DATA}"
    rf"|(?:ate\s+(?:o\s+dia\s+)?)?{_DATA})")
REAIS_RE = re.compile(r"R\$\s?\d{1,3}(?:\.\d{3})*(?:,\d{2})?", re.I)
BANCAS = ["fgv", "cebraspe", "cespe", "cesgranrio", "vunesp", "ibfc", "idecan", "fcc",
          "carlos chagas", "quadrix", "instituto aocp", "aocp", "consulplan", "fundatec",
          "ibade", "objetiva", "iades", "cetro", "fepese", "fadesp", "comperve", "copeve",
          "covest", "upenet", "iaupe", "cev/uece", "fundep", "cetrede", "uece", "nucepe",
          "fafipa", "access", "selecon", "ibam", "institutos legatus", "fume"]
INSTITUICAO_RE = re.compile(
    r"((?:Universidade|Instituto Federal|Instituto|Fundação|Fundacao|Secretaria|Governo do Estado|"
    r"Tribunal|Ministério|Ministerio|Agência|Agencia|Conselho|Empresa|Hospital|EBSERH|"
    r"Centro Federal|Colégio|Colegio|Polícia|Policia|Corpo de Bombeiros|Banco|Companhia|"
    r"Assembleia|Defensoria|Procuradoria|Comando|Exército|Exercito|Marinha|Aeronáutica|"
    r"Aeronautica|CAPES|CNPq|Itaú|Itau)[^\n.;:()\d]{2,110})")


# ------------------------------------------------------------------ texto

LIGADURAS = {"ﬁ": "fi", "ﬂ": "fl", "ﬀ": "ff", "ﬃ": "ffi", "ﬄ": "ffl",
             " ": " ", "–": "-", "—": "-", "’": "'", "“": '"',
             "”": '"', "ơ": "ti", "Ɵ": "ti"}   # v157: ligadura "ti" de PDF (Cienơfico)


def preparar(texto):
    """Texto original limpo e a versao sem acento/minuscula com o MESMO tamanho.

    Assim um trecho achado na versao normalizada pode ser recortado do
    original, com acentos, para mostrar ao usuario.
    """
    for k, v in LIGADURAS.items():
        texto = texto.replace(k, v)
    texto = unicodedata.normalize("NFC", texto)
    texto = re.sub(r"[ \t\r\f\v]+", " ", texto)
    texto = re.sub(r"\n\s*\n+", "\n", texto)
    norm = []
    for c in texto:
        n = "".join(x for x in unicodedata.normalize("NFKD", c)
                    if not unicodedata.combining(x)).lower()
        norm.append(n[0] if len(n) >= 1 else " ")
    return texto, "".join(norm)


def sem_acento(texto):
    nfkd = unicodedata.normalize("NFKD", texto or "")
    return "".join(c for c in nfkd if not unicodedata.combining(c)).lower()


def limpar(texto):
    texto = (texto or "").replace("ơ", "ti").replace("Ɵ", "ti")
    return re.sub(r"\s+", " ", texto).strip()


def cortar(texto, limite):
    texto = limpar(texto)
    return texto if len(texto) <= limite else texto[:limite].rsplit(" ", 1)[0] + "..."


def sem_titulo_de_secao(texto):
    """Tira "2. DOS REQUISITOS:" / "DAS VAGAS:" do comeco da frase."""
    return re.sub(r"^\s*(?:\d+(?:\.\d+)*\s*[.)-]?\s*)?D[AO]S?\s+[A-ZÀ-Ú ]{3,40}:\s*", "", texto or "")


# Palavras que nao terminam frase: se o trecho acaba nelas, a frase continua na linha seguinte.
SOLTAS_FIM_RE = re.compile(r"(?i)(?:\b(?:de|da|do|das|dos|e|ou|a|o|as|os|em|no|na|nos|nas|para|"
                           r"pelo|pela|com|por|que|ao|aos|à|às|um|uma|sua|seu|cargo|vagas?)|,)\s*$")


def _limites(orig, ini, fim):
    """Inicio e fim da frase em volta de [ini, fim). Uma quebra de linha so conta
    como fim de frase se a linha anterior terminou com pontuacao; senao e so a
    quebra do PDF/pagina no meio da frase."""
    def fim_de_frase(pos):          # pos aponta para um "\n"
        antes = orig[:pos].rstrip()
        depois = orig[pos + 1:].lstrip()
        if not antes or not depois:
            return True
        if antes[-1] in ".:;!?":
            return True
        if SOLTAS_FIM_RE.search(antes[-25:]) or depois[0] in ",;)":
            return False
        return not depois[0].islower()
    esq = ini
    while esq > 0:
        c = orig[esq - 1]
        if c in ".;!?" and not (c == "." and esq < len(orig) and orig[esq:esq + 1].isdigit()):
            break
        if c == "\n" and fim_de_frase(esq - 1):
            break
        esq -= 1
        if ini - esq > 600:
            break
    dir_ = fim
    while dir_ < len(orig):
        c = orig[dir_]
        if c in ";!?":
            dir_ += 1
            break
        if c == "." and not (dir_ + 1 < len(orig) and orig[dir_ + 1].isdigit()):
            dir_ += 1
            break
        if c == "\n" and fim_de_frase(dir_):
            break
        dir_ += 1
        if dir_ - fim > 600:
            break
    return esq, dir_


def frase_em_volta(orig, ini, fim, limite=240):
    """A frase que contem o trecho [ini, fim), completa mesmo que o texto
    original quebre a linha no meio dela."""
    esq, dir_ = _limites(orig, ini, fim)
    return cortar(sem_titulo_de_secao(orig[esq:dir_]).strip(" ;"), limite)


def _prefere(fn, preferir):
    """A frase (ja sem acento) tem a area preferida? "Educacao Fisica" e
    "Disfuncoes Fisicas" nao contam como Fisica."""
    if not preferir:
        return False
    fn = FALSOS_FISICA_RE.sub(" ", fn)
    return any(p in fn for p in preferir)


def frase_completa(frase):
    """0 = frase inteira e afirmativa; maior = pior (pergunta, cortada, fragmento)."""
    f = (frase or "").strip()
    if not f:
        return 9
    nota = 0
    if f.endswith("?"):
        nota += 4                                 # pergunta/titulo ("Quais sao os requisitos?")
    if f.endswith(":") or f.endswith("..."):
        nota += 2
    if SOLTAS_FIM_RE.search(f[-25:]):
        nota += 3                                 # terminou em "de", "para o cargo de"...
    if f[0].islower():
        nota += 2                                 # comecou no meio de outra frase
    return nota


# ------------------------------------------------------------- leitura

# Enfeites de portal (gov.br e outros): botoes de compartilhar e datas de publicacao.
_ENFEITES_RE = re.compile(
    r"Compartilhe(?: por (?:Facebook|Twitter|X|LinkedIn|WhatsApp|Telegram|e-?mail))?\s*:?"
    r"|link para Copiar para [aá]rea de transfer[eê]ncia|Copiar para [aá]rea de transfer[eê]ncia"
    r"|(?:Publicado|Atualizado) em \d{1,2}/\d{1,2}/\d{4}(?:\s*\d{1,2}h\d{2})?", re.I)


def sem_enfeites(texto):
    return re.sub(r"\s{2,}", " ", _ENFEITES_RE.sub(" ", texto or "")).strip()


def _corpo_pagina(sopa):
    for lixo in sopa(["script", "style", "noscript", "nav", "header", "footer", "aside",
                      "form", "button", "svg"]):
        lixo.decompose()
    for lixo in sopa.select("#social-links, .social-links, .documentByLine, .share, .compartilhar, "
                            "[class*='sharing'], [class*='social-share']"):
        lixo.decompose()
    return (sopa.select_one(".texto-dou") or sopa.select_one(".post-body")
            or sopa.select_one("#content-core") or sopa.select_one("article")
            or sopa.select_one("main") or sopa.body or sopa)


def texto_da_pagina(html_pagina):
    corpo = _corpo_pagina(BeautifulSoup(html_pagina, "html.parser"))
    linhas = [sem_enfeites(limpar(l)) for l in corpo.get_text("\n").split("\n")]
    return "\n".join(l for l in linhas if l)


def links_de_pdf(html_pagina, base, texto_pagina=""):
    """PDFs citados na pagina; os que parecem edital de abertura primeiro."""
    sopa = BeautifulSoup(html_pagina, "html.parser")
    achados = []
    for a in sopa.find_all("a", href=True):
        href = a["href"]
        if ".pdf" not in href.lower():
            continue
        achados.append((urljoin(base, href), sem_acento(a.get_text(" ") + " " + href)))
    for url in re.findall(r"https?://[^\s\"'<>]+\.pdf", texto_pagina, flags=re.I):
        achados.append((url, sem_acento(url)))

    def prioridade(item):
        rotulo = item[1]
        return ("edital" not in rotulo and "abertura" not in rotulo and "chamada" not in rotulo,
                any(k in rotulo for k in ("retific", "resultado", "gabarito", "homolog", "inscritos", "listagem",
                                          "lista de", "lista_", "alterac", "errata", "anexo")))

    vistos, ordem = set(), []
    for url, rotulo in sorted(achados, key=prioridade):
        # v160: carta de servicos do portal (CNPq) aparece em toda pagina e nao e documento do edital
        if re.search(r"carta[ _-]de[ _-]servicos", rotulo):
            continue
        if url not in vistos:
            vistos.add(url)
            ordem.append(url)
    return ordem[:MAX_PDFS]


# v138: so vale como link de inscricao um endereco do proprio orgao/edital, de banca ou de sistema
# publico conhecido; propaganda, rastreamento e cursos ficam de fora
_BANCAS = ("cebraspe.org.br", "fgv.br", "vunesp.com.br", "fcc.org.br", "ibfc.org.br", "idecan.org.br",
           "institutoaocp.org.br", "consulplan.net", "cesgranrio.org.br", "quadrix.org.br", "fundatec.org.br",
           "objetivas.com.br", "ibade.org.br", "selecon.org.br", "institutoselecon.org.br", "avalia.org.br",
           "legalle.com.br", "fafipa.org", "access.org.br", "institutoacesso.org.br", "iades.com.br",
           "funcern.br", "ibam-concursos.org.br", "fundep.ufmg.br", "cetrede.com.br", "cetrede.ufc.br",
           "igeduc.org.br", "ibgp.org.br", "rbo.org.br", "fepese.org.br", "institutoibdo.com.br",
           "concursosfcc.com.br", "inscricoes.fgv.br", "cnpq.br", "capes.gov.br", "lattes.cnpq.br",
           "fapesp.br", "facepe.br", "faperj.br", "fapemig.br", "fapesb.ba.gov.br", "funcap.ce.gov.br",
           "academicjobsonline.org", "euraxess.ec.europa.eu", "jobs.ac.uk", "mathjobs.org")
_PROPAGANDA = ("alura.", "hotmart.", "udemy.", "eduzz.", "kiwify.", "monetizze.", "buzzlead.", "doubleclick.",
               "googleadservices.", "googlesyndication.", "facebook.", "instagram.", "twitter.", "x.com",
               "youtube.", "youtu.be", "t.me", "whatsapp.", "wa.me", "linktr.ee", "bit.ly", "tinyurl.",
               "estrategiaconcursos.", "grancursosonline.", "qconcursos.", "direcaoconcursos.", "focusconcursos.",
               "concursosnobrasil.", "jcconcursos.", "folha.qconcursos", "pciconcursos.", "news.google.",
               "amazon.", "mercadolivre.", "shopee.", "lp.", "go.", "click.", "track.", "afiliado")
_RASTREIO = re.compile(r"(?:^|[?&])(?:utm_[a-z]+|aff(?:iliate)?(?:_id)?|ref|refid|gclid|fbclid|coupon|cupom|"
                       r"src|campaign|partner|parceiro|indicacao)=", re.I)
_SUFIXOS_BR = {"com", "org", "gov", "edu", "net", "mil", "jus", "leg", "mp", "art", "ind", "inf"}


def _dominio_base(host):
    partes = (host or "").lower().split(":")[0].strip(".").split(".")
    if partes and partes[0] == "www":
        partes = partes[1:]
    if len(partes) >= 3 and partes[-1] == "br" and partes[-2] in _SUFIXOS_BR:
        return ".".join(partes[-3:])
    return ".".join(partes[-2:])


def link_de_inscricao_ok(url, base):
    """True se o link parece mesmo a inscricao do concurso: mesmo dominio da pagina do edital,
    site publico (.gov.br, .edu.br, .jus.br, .leg.br, .mp.br, universidade) ou banca conhecida;
    nunca propaganda, curso, rede social ou link com parametros de rastreamento/afiliado."""
    try:
        u = urlparse(url)
    except ValueError:
        return False
    if u.scheme not in ("http", "https") or not u.netloc:
        return False
    host = u.netloc.lower().split(":")[0]
    if _RASTREIO.search(u.query or ""):
        return False
    if any(host.startswith(p) or ("." + p) in ("." + host) for p in _PROPAGANDA):
        return False
    if host == "docs.google.com" and u.path.startswith("/forms/"):
        return True                                    # formulario de bolsa/pos-doc
    if _dominio_base(host) == _dominio_base(urlparse(base or "").netloc) and \
            not any(b in host for b in _BLOGS):   # v158: em blog agregador, outro post nao e inscricao
        return True
    if re.search(r"\.(gov|edu|jus|leg|mp|mil)\.br$", host) or re.search(r"(^|\.)u[a-z]{2,6}\.br$", host):
        return True
    return any(host == b or host.endswith("." + b) for b in _BANCAS)


def rotulo_inscricao(texto):
    """Rotulo curto para o botao; nunca a URL crua."""
    t = limpar(texto or "")
    if not t or re.search(r"https?://|www\.|\.com|\.br/|/", t) or len(t) > 60:
        return ""
    if _NAV_BLOG.search(t.strip(" »«›‹→←.")):
        return ""                        # v158: link de navegacao do blog, nao e inscricao
    return t


def links_de_inscricao(html_pagina, base):
    """Links da pagina que levam a inscricao (sistema do concurso, area do candidato)."""
    sopa = BeautifulSoup(html_pagina, "html.parser")
    achados = []
    for a in sopa.find_all("a", href=True):
        texto = limpar(a.get_text(" "))
        alvo = sem_acento(texto + " " + a["href"])
        if a["href"].startswith(("#", "mailto:", "javascript")) or ".pdf" in a["href"].lower():
            continue
        if re.search(r"inscri|candidat|inscreva|submissao|submeter|formulario|plataforma carlos chagas|sigaa|sigrh", alvo) \
                and not re.search(r"isencao|resultado|homologa|recurso|consulta|deferid", alvo):
            url = urljoin(base, a["href"])
            if url.split("#")[0].rstrip("/") != base.split("#")[0].rstrip("/") and link_de_inscricao_ok(url, base):
                achados.append((rotulo_inscricao(texto), url))
    vistos, saida = set(), []
    for texto, url in achados:
        if url not in vistos:
            vistos.add(url)
            saida.append([texto, url])
    return saida[:5]


def _texto_pdf_de_bytes(dados):
    import logging
    logging.getLogger("pypdf").setLevel(logging.ERROR)
    from pypdf import PdfReader
    leitor = PdfReader(io.BytesIO(dados))
    texto = "\n".join((p.extract_text() or "") for i, p in enumerate(leitor.pages) if i < MAX_PDF_PAGINAS)
    import ocr
    return ocr.completar(texto, dados, "PDF")          # v137: PDF escaneado


def texto_do_pdf(url):
    import logging
    logging.getLogger("pypdf").setLevel(logging.ERROR)   # avisos de PDF mal formado poluem o log
    from pypdf import PdfReader
    if re.search(r"\.pdf/view/?$", url, re.I):
        # v170: Plone (IFTO e outros): ".pdf/view" e a pagina de visualizacao; o arquivo fica em @@download/file
        url = re.sub(r"/view/?$", "/@@download/file", url)
    _pausa_por_site(url)
    resp = baixar(url, headers=CABECALHOS, timeout=60, stream=True)
    resp.raise_for_status()
    conteudo = io.BytesIO()
    for pedaco in resp.iter_content(65536):
        conteudo.write(pedaco)
        if conteudo.tell() > MAX_PDF_BYTES:
            raise ValueError("PDF grande demais")
    leitor = PdfReader(conteudo)
    partes = []
    for i, pagina in enumerate(leitor.pages):
        if i >= MAX_PDF_PAGINAS:
            break
        partes.append(pagina.extract_text() or "")
    import ocr
    return ocr.completar("\n".join(partes), conteudo.getvalue(), url)   # v137: PDF escaneado


# ------------------------------------------- certificado incompleto (ex.: SBF)
# Alguns sites mandam so o proprio certificado, sem o "intermediario" que liga
# ele a uma autoridade confiavel. Navegadores buscam esse intermediario no
# endereco que vem dentro do certificado (AIA). Aqui fazemos o mesmo, sem
# desligar a verificacao: o intermediario so e aceito se a assinatura dele for
# conferida por uma autoridade raiz da lista oficial (certifi), e a conexao
# continua verificada por inteiro (cadeia e nome do site).
_CADEIAS = {}


def _raizes_oficiais(caminho):
    """Autoridades raiz da lista oficial, uma a uma: alguma raiz antiga da lista
    tem numero de serie fora da norma; ela e ignorada em vez de gerar aviso
    (ou, em versoes futuras da biblioteca, derrubar a leitura da lista toda)."""
    import warnings
    from cryptography import x509
    raizes = []
    with open(caminho, "rb") as f:
        texto = f.read()
    for bloco in re.findall(rb"-----BEGIN CERTIFICATE-----.+?-----END CERTIFICATE-----", texto, flags=re.S):
        with warnings.catch_warnings():
            warnings.simplefilter("error")          # aviso de certificado fora da norma = pula
            try:
                raizes.append(x509.load_pem_x509_certificate(bloco))
            except Exception:
                continue
    return raizes


def _cadeia_completa(host, porta=443):
    if host in _CADEIAS:
        return _CADEIAS[host]
    import ssl
    import tempfile
    import certifi
    from cryptography import x509
    from cryptography.hazmat.primitives.serialization import Encoding
    from cryptography.x509.oid import AuthorityInformationAccessOID, ExtensionOID
    _CADEIAS[host] = None
    raizes = _raizes_oficiais(certifi.where())
    # so le o certificado publico do site (nada e enviado nem aceito ainda)
    cert = x509.load_pem_x509_certificate(ssl.get_server_certificate((host, porta), timeout=15).encode())
    extras = []
    for _ in range(3):
        try:
            aia = cert.extensions.get_extension_for_oid(ExtensionOID.AUTHORITY_INFORMATION_ACCESS).value
        except x509.ExtensionNotFound:
            break
        urls = [d.access_location.value for d in aia if d.access_method == AuthorityInformationAccessOID.CA_ISSUERS]
        if not urls:
            break
        dados = requests.get(urls[0], headers=CABECALHOS, timeout=20).content
        try:
            cert = x509.load_der_x509_certificate(dados)
        except ValueError:
            cert = x509.load_pem_x509_certificate(dados)
        extras.append(cert)
        if any(r.subject == cert.issuer for r in raizes):
            break
    if not extras:
        return None
    # confere as assinaturas: cada intermediario assinado pelo seguinte, o ultimo por uma raiz oficial
    for i, c in enumerate(extras):
        emissores = [extras[i + 1]] if i + 1 < len(extras) else [r for r in raizes if r.subject == c.issuer]
        if not emissores:
            return None
        try:
            c.verify_directly_issued_by(emissores[0])
        except Exception:
            return None
    arq = tempfile.NamedTemporaryFile("wb", suffix=".pem", delete=False)
    with open(certifi.where(), "rb") as f:
        arq.write(f.read())
    for c in extras:
        arq.write(b"\n" + c.public_bytes(Encoding.PEM))
    arq.close()
    _CADEIAS[host] = arq.name
    print(f"[CERTIFICADO] {host}: certificado intermediário que faltava obtido e conferido")
    return arq.name


def baixar(url, **kw):
    """requests.get que, se o site mandar o certificado incompleto, completa a
    cadeia (ver acima) e tenta de novo, ainda com verificacao total."""
    from urllib.parse import urlsplit
    kw.setdefault("timeout", 30)          # nenhum download fica pendurado para sempre
    try:
        return requests.get(url, **kw)
    except requests.exceptions.SSLError as exc:
        if "local issuer" not in str(exc):
            raise
        try:
            partes = urlsplit(url)
            pacote = _cadeia_completa(partes.hostname, partes.port or 443)
        except Exception:
            pacote = None
        if not pacote:
            raise
        return requests.get(url, verify=pacote, **kw)


_FONTES = {}   # paginas ja abertas nesta execucao (checagem e resumo usam a mesma)
_TRAVA = __import__("threading").Lock()
_ULTIMO = {}


ESPERA_429 = 45                          # v170: segundos de pausa quando um site pede para esperar
_SITES_LENTOS = {"blogspot.com": 6.0, "fade.org.br": 4.0, "professorsuperior.com.br": 3.0}   # o Google bloqueia (429) quem pede rapido demais
_BLOQUEADOS = set()                      # sites que pediram para esperar nesta rodada


def _host(url):
    from urllib.parse import urlsplit
    return urlsplit(url).netloc.lower()


def _pausa_por_site(url, intervalo=0.7):
    """Mesmo com downloads em paralelo, no maximo ~1,5 pedido por segundo ao mesmo
    site (blogspot: 1 a cada 3 s). Site que ja respondeu 429 nesta rodada nao e
    mais procurado: os itens dele ficam para a proxima."""
    host = _host(url)
    if host in _BLOQUEADOS:
        raise RuntimeError(f"{host} pediu para esperar (429); fica para a próxima rodada")
    intervalo = next((v for k, v in _SITES_LENTOS.items() if host.endswith(k)), intervalo)
    with _TRAVA:
        agora = time.time()
        vez = max(agora, _ULTIMO.get(host, 0) + intervalo)
        _ULTIMO[host] = vez
    if vez > agora:
        time.sleep(vez - agora)


def palavras_da_pagina(html_pagina):
    """Palavras-chave que a propria pagina declara (meta keywords, citation_keywords, dc.subject,
    article:tag, tags rel=tag de blog). Servem so para contar temas; nada e republicado."""
    try:
        sopa = BeautifulSoup(html_pagina or "", "html.parser")
    except Exception:                            # noqa: BLE001
        return []
    saida = []
    for m in sopa.find_all("meta"):
        nome = (m.get("name") or m.get("property") or "").lower()
        if nome in ("keywords", "news_keywords", "citation_keywords", "dc.subject", "article:tag"):
            saida += [p.strip() for p in re.split(r"[;,|]", m.get("content") or "")]
    saida += [a.get_text(" ").strip() for a in sopa.select("a[rel~=tag]")]
    vistos, limpo = set(), []
    for p in saida:
        k = p.lower()
        if 2 < len(p) < 60 and k not in vistos:
            vistos.add(k)
            limpo.append(p)
    return limpo[:20]


_FEED_BLOG = {}       # v170: host do blogspot -> {link do post: html do post}, lido uma vez por rodada


def _post_do_feed(link):
    """v170: texto de um post do Blogger tirado do feed do proprio blog (ate 150 posts num pedido so). O Google
    responde 429 a quem abre post por post a partir do servidor do GitHub; com o feed, sao 1 ou 2 pedidos."""
    host = _host(link)
    if not host.endswith("blogspot.com") or "/p/" in link:
        return None
    if host not in _FEED_BLOG:
        _FEED_BLOG[host] = {}
        try:
            _pausa_por_site(link)
            r = baixar(f"https://{host}/feeds/posts/default?alt=json&max-results=150", headers=CABECALHOS, timeout=40)
            r.raise_for_status()
            for ent in (r.json().get("feed") or {}).get("entry") or []:
                alt = next((l.get("href") for l in ent.get("link") or [] if l.get("rel") == "alternate"), "")
                corpo = ((ent.get("content") or ent.get("summary") or {}).get("$t")) or ""
                if alt and corpo:
                    _FEED_BLOG[host][alt.split("?")[0].split("#")[0]] = corpo
            print(f"[CONTEUDO] {host}: {len(_FEED_BLOG[host])} posts lidos do feed do blog")
        except Exception as exc:          # noqa: BLE001 - sem o feed, abre post por post como antes
            print(f"[CONTEUDO] {host}: feed do blog não abriu ({exc}); abro post por post")
    return _FEED_BLOG[host].get(link.split("?")[0].split("#")[0])


def reunir(link, max_pdfs=None):
    """Abre a pagina do item. Devolve o texto dela e a lista de PDFs citados,
    ainda sem ler os PDFs (eles so sao lidos se a pagina nao bastar).
    A mesma pagina nao e baixada duas vezes na mesma execucao."""
    if link in _FONTES:
        return _FONTES[link]
    pedido = link
    if "news.google." in link:
        # v169: o link do Google Noticias nao tem a noticia; acha o endereco do jornal e le a pagina inteira
        import google_noticias
        link = google_noticias.endereco_real(link)
        if not link:
            raise ValueError("Google Notícias: não achei o endereço da notícia")
    corpo = _post_do_feed(link)
    if corpo:
        pagina = texto_da_pagina(corpo)
        fonte = {"pagina": pagina, "pdf": "", "pdfs": [], "pdfs_citados": links_de_pdf(corpo, link, pagina)[:max_pdfs or MAX_PDFS],
                 "inscricao": links_de_inscricao(corpo, link), "kw": []}
        _FONTES[link] = fonte
        return fonte
    _pausa_por_site(link)
    resp = baixar(link, headers=CABECALHOS, timeout=40)
    if resp.status_code == 429 or "google.com/sorry" in (getattr(resp, "url", "") or ""):
        # v170: antes de desistir do site, da uma pausa longa (os outros pedidos a ele esperam junto) e tenta uma vez
        host = _host(link)
        with _TRAVA:
            _ULTIMO[host] = max(_ULTIMO.get(host, 0), time.time() + ESPERA_429)
        _pausa_por_site(link)
        resp = baixar(link, headers=CABECALHOS, timeout=40)
    if resp.status_code == 429 or "google.com/sorry" in (getattr(resp, "url", "") or ""):
        _BLOQUEADOS.add(_host(link))
    resp.raise_for_status()
    tipo = (getattr(resp, "headers", None) or {}).get("Content-Type", "").lower()
    caminho = link.lower().split("?")[0]
    # v136: PDF servido como "download" (octet-stream, x-download: SIGRH das federais e outros)
    conteudo = getattr(resp, "content", b"") or b""
    if not caminho.endswith(".pdf") and "pdf" not in tipo and isinstance(conteudo, bytes) and conteudo[:5] == b"%PDF-":
        fonte = {"pagina": "", "pdf": _texto_pdf_de_bytes(conteudo), "pdfs": [link], "pdfs_citados": [link]}
        _FONTES[link] = fonte
        return fonte
    # Word, Excel, ZIP etc.: nao da para ler como pagina (o texto sairia em
    # bytes binarios, que quebram o XML do feed). Fica sem texto, so com o link.
    if caminho.endswith((".doc", ".docx", ".xls", ".xlsx", ".odt", ".ods", ".zip", ".rar", ".ppt",
                         ".pptx", ".rtf")) or any(x in tipo for x in (
            "msword", "officedocument", "ms-excel", "opendocument", "zip", "octet-stream")):
        fonte = {"pagina": "", "pdf": "", "pdfs": [], "pdfs_citados": []}
        _FONTES[link] = fonte
        return fonte
    if caminho.endswith(".pdf") or "pdf" in tipo:
        fonte = {"pagina": "", "pdf": texto_do_pdf(link), "pdfs": [link], "pdfs_citados": [link]}
    else:
        resp.encoding = resp.apparent_encoding or resp.encoding
        pagina = texto_da_pagina(resp.text)
        fonte = {"pagina": pagina, "pdf": "", "pdfs": [],
                 "pdfs_citados": links_de_pdf(resp.text, link, pagina)[:max_pdfs or MAX_PDFS],
                 "inscricao": links_de_inscricao(resp.text, link),
                 "kw": palavras_da_pagina(resp.text)}
    _FONTES[link] = _FONTES[pedido] = fonte
    return fonte


def ler_pdfs(fonte):
    """Le os PDFs citados (edital primeiro) e junta o texto em fonte["pdf"]."""
    if fonte.get("pdfs_lidos"):
        return                   # ja lidos nesta execucao
    fonte["pdfs_lidos"] = True
    textos, lidos = [], []
    for url in fonte["pdfs_citados"]:
        try:
            textos.append(texto_do_pdf(url))
            lidos.append(url)
        except Exception as exc:
            print(f"[RESUMO] não consegui ler o PDF {url}: {exc}")
    fonte["pdf"], fonte["pdfs"] = "\n".join(textos), lidos


# Campos que contam como "informacao relevante" para decidir se a pagina basta.
CAMPOS_RELEVANTES = {"Cargo e vagas", "Titulação exigida", "Remuneração", "Inscrições",
                     "Taxa", "Data da prova"}


def pagina_basta(campos, fonte, titulo):
    """A pagina sozinha basta se tem o periodo de inscricao e pelo menos mais
    2 dos campos relevantes. Em concurso de Fisica, tambem precisa dos temas."""
    achados = {r for r, _ in campos}
    if "Inscrições" not in achados or len(achados & CAMPOS_RELEVANTES) < 3:
        return False
    texto = sem_acento((titulo or "") + " " + (fonte["pagina"] or "")[:3000])
    concurso_fisica = "fisica" in texto and any(k in texto for k in ("concurso", "docente", "professor"))
    if concurso_fisica and not any(r == "Temas da prova" or r.startswith("Vagas de Física")
                                   for r in achados):
        return False
    return True


# ------------------------------------------------------------ extracao

def _primeiro_apos(orig, norm, chaves, padrao, janela=220, preferir=None):
    """Para cada chave, procura `padrao` logo depois dela; devolve o 1o achado.

    `preferir`: lista de palavras; ocorrencias da chave cuja frase contem
    alguma delas ganham prioridade (ex.: a area "fisica" num edital com varias).
    """
    achados = []
    for chave in chaves:
        for m in re.finditer(chave, norm):
            trecho = norm[m.end(): m.end() + janela]
            p = padrao.search(trecho)
            if not p:
                continue
            ini, fim = m.end() + p.start(), m.end() + p.end()
            bonus = 0
            if preferir:
                contexto = norm[max(0, m.start() - 600): m.end() + 300]
                bonus = -1 if any(w in contexto for w in preferir) else 0
            achados.append((bonus, chaves.index(chave), m.start(), orig[ini:fim].strip(" ,;:"),
                            (m.start(), fim, ini)))
        if achados and not preferir:
            break
    if not achados:
        return None, None
    achados.sort()
    _, _, _, valor, pos = achados[0]
    return limpar(valor), pos


# Data solta no campo Inscricoes: o texto logo antes diz se e o ultimo dia ou o primeiro
# (vale a pista mais perto da data).
_PISTA_FIM = re.compile(r"encerr\w*|termin\w*|ultimo dia|prazo final|finaliz\w*|vai ate|vao ate|seguem ate|"
                        r"segue ate|prorrogad[ao]s?|ate o dia|\bate\b")
_PISTA_INICIO = re.compile(r"a partir|inicio|inicia\w*|comec\w*|abertura|\babrem\b|\babre\b|"
                           r"(?:serao|estarao|ficarao) abertas|abertas em|abertas no dia")


def _ultima(rx, texto):
    pos = [m.end() for m in rx.finditer(texto)]
    return pos[-1] if pos else -1


def evento(orig, norm, chaves, preferir=None, inicio_ou_fim=False):
    valor, pos = _primeiro_apos(orig, norm, chaves, PERIODO_RE, preferir=preferir)
    if valor:
        valor = re.sub(r"^(?:de|entre|De|Entre)\s+", "", valor)
        # data final por extenso logo depois ("... a 6 de janeiro de 2027")
        m = re.match(rf"\s*(?:a|ate|e(?:\s+(?:seguem|segue|vao|vai|terminam|encerram|ficam abertas|"
                     rf"permanecem abertas))?(?:\s+ate)?)\s+(?:o dia\s+|dia\s+)?({_DATA})",
                     norm[pos[1]: pos[1] + 70])
        if m and not re.search(r"\s(?:a|ate|e)\s", sem_acento(valor)):
            valor += " a " + limpar(orig[pos[1] + m.start(1): pos[1] + m.end(1)])
        v = sem_acento(valor).lower()
        if inicio_ou_fim and not re.search(r"\s(?:a|ate|e|-|–)\s|^ate\b", v):
            antes = norm[max(0, pos[2] - 60): pos[2]]
            fim_, ini_ = _ultima(_PISTA_FIM, antes), _ultima(_PISTA_INICIO, antes)
            if fim_ > ini_:
                valor = "até " + valor
            elif ini_ > fim_:
                valor = "a partir de " + valor
    return valor


def remuneracao(orig, norm, preferir=None):
    """Valores em R$ com o que cada um representa."""
    rotulos = [("retribuicao por titulacao", "RT"), ("retribuicao", "RT"),
               ("vencimento basico", "vencimento"), ("vencimento", "vencimento"),
               ("remuneracao total", "total"), ("remuneracao", "remuneração"),
               ("salario", "salário"), ("subsidio", "subsídio"), ("bolsa", "bolsa"),
               ("auxilio alimentacao", "auxílio-alimentação"), ("auxilio", "auxílio"),
               ("ate", "até")]
    vistos, partes = set(), []
    for m in REAIS_RE.finditer(orig):
        antes = norm[max(0, m.start() - 90): m.start()]
        if "taxa" in antes[-45:] or "inscricao" in antes[-25:]:
            continue
        posicoes = [(antes.rfind(k), r) for k, r in rotulos if k in antes]
        if not posicoes:
            continue
        rotulo = max(posicoes)[1]   # a palavra-chave mais perto do valor
        valor = m.group(0).replace("R$", "R$ ").replace("  ", " ")
        if valor in vistos:
            continue
        vistos.add(valor)
        partes.append(f"{valor} ({rotulo})")
        if len(partes) >= 4:
            break
    return _rotulos_remuneracao(" + ".join(partes)) if partes else None


def taxa(orig, norm):
    valor, _ = _primeiro_apos(orig, norm, [r"taxa de inscric", r"valor da inscric", r"taxa:"],
                              REAIS_RE, janela=160)
    if valor:
        return valor
    if re.search(r"(nao ha|sem|isento de|gratuit)\w*\s+(cobranca de\s+)?taxa", norm) or \
            "inscricao gratuita" in norm or "inscricoes gratuitas" in norm:
        return "gratuita"
    return None


COTAS = ("deficiencia", "pcd", "pretos", "pardos", "negros", "indigenas", "quilombolas",
         "reserva de vagas", "reservadas", "convocad", "nomead", "percentual", "5a (quinta)",
         "quinta", "vigesima", "cotas", "ampla concorrencia")


def vagas(orig, norm, preferir=None):
    achados = list(re.finditer(r"\b(\d{1,4}|uma|duas|tres|quatro|cinco|seis|sete|oito|nove|dez|"
                               r"onze|doze|quinze|vinte)\s*(?:\([a-z ]+\)\s*)?vagas?\b", norm))
    if achados:
        cands = []
        for i, m in enumerate(achados):
            frase = frase_em_volta(orig, m.start(), m.end(), 220)
            fn = sem_acento(frase)
            if any(c in fn for c in COTAS):
                continue                  # frase sobre cotas/PcD, nao sobre o cargo
            sobre_cargo = any(k in fn for k in ("professor", "cargo", "area", "docente", "magisterio"))
            cands.append((frase_completa(frase) >= 2,
                          0 if _prefere(fn, preferir) else 1,
                          0 if sobre_cargo else 1, i, frase))
        if cands:
            return min(cands)[-1]
    m = re.search(r"cadastro de reserva|cadastro reserva", norm)
    return "cadastro de reserva" if m else None


def frase_com(orig, norm, chaves, excluir=(), preferir=None, limite=260, exigir=()):
    """A frase mais relevante que contem alguma chave."""
    melhores = []
    for chave in chaves:
        for m in re.finditer(chave, norm):
            frase = frase_em_volta(orig, m.start(), m.end(), limite)
            if frase.endswith("?") or frase.endswith(":"):
                # "Quais sao os requisitos?" / "Requisitos:" -> a resposta vem depois
                _, fim_f = _limites(orig, m.start(), m.end())
                seguinte = orig[fim_f:].lstrip(" \n?:")
                if seguinte:
                    e2, d2 = _limites(orig, fim_f + (len(orig[fim_f:]) - len(seguinte)),
                                      fim_f + (len(orig[fim_f:]) - len(seguinte)) + 1)
                    resposta = cortar(orig[e2:d2].strip(" ;"), limite)
                    frase = resposta if frase.endswith("?") else cortar(frase + " " + resposta, limite)
            fn = sem_acento(frase)
            if len(frase) < 15 or any(e in fn for e in excluir):
                continue
            if exigir and not any(e in fn for e in exigir):
                continue
            pontos = (frase_completa(frase) >= 2,
                      0 if _prefere(fn, preferir) else 1,
                      chaves.index(chave), m.start())
            melhores.append((pontos, frase))
    if not melhores:
        return None
    melhores.sort()
    return melhores[0][1]


def titulacao(orig, norm, preferir=None):
    return frase_com(orig, norm,
                     [r"requisitos? (?:minimos?|basicos?|de titulacao|para (?:a )?(?:investidura|"
                      r"posse|inscricao))", r"titulacao (?:minima|exigida)", r"formacao exigida",
                      r"requisitos?:", r"graduacao em", r"licenciatura (?:plena )?em",
                      r"doutorado em", r"mestrado em", r"escolaridade"],
                     excluir=("r$", "remuneracao", "retribuicao"), preferir=preferir)


def regime(norm):
    achados = []
    def horas(n, extenso):
        return (rf"\b{n}\s*(?:\({extenso}\)\s*)?horas|\b{n}\s*h\s*semanais|regime de {n}\b"
                rf"|{extenso} horas")
    for padrao, rotulo in [(r"dedicacao exclusiva|\bregime de de\b", "dedicação exclusiva"),
                           (horas(40, "quarenta"), "40 h semanais"),
                           (horas(20, "vinte"), "20 h semanais"),
                           (horas(30, "trinta"), "30 h semanais")]:
        if re.search(padrao, norm):
            achados.append(rotulo)
    return ", ".join(achados) or None


def local_prova(orig, norm):
    return frase_com(orig, norm,
                     [r"locais? de (?:realizacao das )?provas?", r"cidades? de (?:realizacao|aplicacao)",
                      r"provas?[^.\n]{0,40}(?:serao|sera) (?:realizadas?|aplicadas?)[^.\n]{0,90}"
                      r"(?:campus|campi|cidade|sede|predio|auditorio|bloco|local)",
                      r"realizadas? (?:na cidade|no campus|nas dependencias)",
                      r"\bno campus\b", r"\bnos campi\b", r"campus (?:de|do|da)"], limite=200,
                     # a frase tem de falar da prova, nao so do campus ("abre selecao no campus X")
                     exigir=("prova", "realizad", "aplicad", "avaliac", "etapa"),
                     excluir=("abre selecao", "abre concurso", "abre processo"))


def banca(norm):
    m = re.search(r"(?:banca|organizadora|executora|organizacao do concurso)[^\n]{0,80}", norm)
    trecho = m.group(0) if m else norm[:4000]
    for b in BANCAS:
        if re.search(rf"\b{re.escape(b)}\b", trecho) or (m is None and re.search(
                rf"\b{re.escape(b)}\b", norm[:4000])):
            return b.upper() if len(b) <= 8 else b.title()
    return None


def temas_prova(orig, norm, preferir=None):
    """Conteudo programatico / pontos, priorizando o bloco da area de interesse."""
    cabecalhos = [m for m in re.finditer(
        r"(conteudo programatico|programa da prova|programa:|pontos? (?:para|da|das|de) (?:a |as )?provas?"
        r"(?: [a-z]+)?|"
        r"pontos:|relacao de pontos|temas? (?:para|da|das) provas?|temas:|ementa)", norm)]
    if not cabecalhos:
        return None
    ordem = list(cabecalhos)
    if preferir:
        # a area costuma vir logo antes do cabecalho ("Area: Fisica ... Conteudo:")
        ordem.sort(key=lambda c: 0 if any(p in norm[max(0, c.start() - 250): c.start()]
                                         for p in preferir) else 1)
    for escolhido in ordem:
        bloco = _bloco_de_temas(orig, norm, escolhido)
        if bloco:
            return bloco
    return None


def _bloco_de_temas(orig, norm, escolhido):
    ini = escolhido.end()
    fim = ini + 900
    parada = re.search(r"\n\s*(bibliografia|referencias|anexo|area\b|area de conhecimento|"
                       r"cargo:|\d+\.\s*d[ao]s?\s)", norm[ini:fim])
    if parada:
        fim = ini + parada.start()
    bloco = limpar(orig[ini:fim]).strip(" :-")
    if len(bloco) < 15:
        return None
    # "1. Tema 2. Tema" -> "Tema; Tema"
    bloco = re.sub(r"\s*\b\d{1,2}[.)-]\s+", "; ", bloco).strip("; ")
    bloco = re.sub(r"(?i)^(conte[uú]do program[aá]tico|programa|pontos|temas)\s*:?\s*;?\s*", "", bloco)
    bloco = re.sub(r"^\s*\([^)]{1,30}\)\s*:?\s*", "", bloco)        # "(pontos):"
    bloco = re.sub(r"\s*;[\s;]*", "; ", bloco).strip(" ;:.")          # ";;" -> "; "
    # "de cada area. Os candidatos..." nao e lista de temas: e o meio de uma frase
    if not bloco or bloco[0].islower() or (";" not in bloco and frase_completa(bloco) >= 2):
        return None
    return cortar(bloco, 520)


def etapas(norm):
    nomes = [(r"provas? objetivas?", "prova objetiva"), (r"provas? escritas?", "prova escrita"),
             (r"provas? discursivas?", "prova discursiva"), (r"provas? didaticas?|desempenho didatico",
                                                             "prova didática"),
             (r"provas? praticas?", "prova prática"), (r"defesa (?:de|do) (?:projeto|memorial|plano)",
                                                       "defesa de projeto/memorial"),
             (r"memorial", "memorial"), (r"(?:prova|avaliacao|analise) de titulos", "títulos"),
             (r"analise (?:de|do) curricul|curriculo lattes", "análise de currículo"),
             (r"entrevista", "entrevista"), (r"teste de aptidao fisica|taf\b", "teste físico"),
             (r"curso de formacao", "curso de formação")]
    achados = []
    for padrao, nome in nomes:
        if re.search(padrao, norm) and nome not in achados:
            if nome == "memorial" and "defesa de projeto/memorial" in achados:
                continue
            achados.append(nome)
    return ", ".join(achados) or None


def instituicao(titulo, orig, extra=""):
    for fonte in (extra, titulo, orig[:5000]):
        m = INSTITUICAO_RE.search(fonte or "")
        if m:
            nome = m.group(1).strip(" -")
            # tira sigla de estado e verbos que vem colados no nome ("... ABC SP abre")
            nome = re.sub(r"[\s,]+(?:[A-Z]{2}\b|(?:abr|divulg|public|retific|torn|realiz|anunci|"
                          r"lan[cç]|prorrog|convoc|oferec|promov|seleciona|contrata|informa|"
                          r"comunica|resolve|faz|para|com|no|na|em)\w*\b).*$", "", nome)
            return cortar(nome.strip(" ,-"), 110)
    # PCI e Oportunidades Docentes: "UFABC - SP abre..." / "UFRN: Processo..."
    m = re.match(r"\s*([A-ZÁ-Ú][\w/ .-]{1,40}?)\s*(?:-|:)\s", titulo or "")
    return m.group(1).strip() if m else None


def do_que_trata(pagina, titulo):
    """Primeiro paragrafo informativo da pagina, como frase completa."""
    tit = sem_acento(titulo)[:40]
    linhas = [l for l in (pagina or "").split("\n") if l.strip()]
    i = 0
    while i < len(linhas):
        linha = linhas[i]
        n = sem_acento(linha)
        if len(linha) < 90 or n.startswith(tit) or linha.rstrip().endswith("?") or any(k in n for k in (
                "cookie", "javascript", "compartilh", "voltar", "menu", "acessibilidade",
                "publicado em", "atualizado em")):
            i += 1
            continue
        texto = linha
        j = i + 1
        # paragrafo quebrado em varias linhas (link ou negrito no meio): junta
        while j < len(linhas) and (SOLTAS_FIM_RE.search(texto[-25:]) or linhas[j][:1] in ",;)." or
                                   (texto[-1] not in ".:;!?" and linhas[j][:1].islower())):
            prox = linhas[j].strip()
            texto += ("" if prox[:1] in ",;)." else " ") + prox
            j += 1
        # "... para as seguintes areas:" -> traz a lista curta que vem depois
        if texto.rstrip().endswith(":"):
            itens = []
            # itens de lista sao curtos e nao sao frases ("Fisica Geral", "Zootecnia")
            while j < len(linhas) and len(linhas[j]) <= 70 and len(itens) < 8 and \
                    not (linhas[j].rstrip().endswith(".") and len(linhas[j].split()) > 5):
                itens.append(linhas[j].strip(" -•;"))
                j += 1
            if itens:
                texto = texto.rstrip(" :") + ": " + "; ".join(itens)
        if frase_completa(texto) >= 3 or texto.rstrip().endswith(":"):
            i = j
            continue                      # ainda fragmento: tenta o proximo paragrafo
        texto = _sem_titulo(texto, titulo)
        if len(texto) < 60:
            i = j
            continue
        return cortar(texto, 320)
    return None


def _sem_titulo(texto, titulo):
    """v157: tira o titulo repetido no comeco do paragrafo (hifen ou travessao, tanto faz)."""
    palavras = re.findall(r"\w+", titulo or "")
    if len(palavras) < 3:
        return texto
    m = re.match(r"\W*" + r"\W+".join(map(re.escape, palavras)) + r"\W*", texto, re.I)
    return texto[m.end():].strip() if m else texto

# ------------------------------------------------- varias areas de Fisica

MARCADOR_AREA_RE = re.compile(
    r"(?:^|\n)\s*(?:\d+(?:\.\d+)*\s*[.)-]?\s*)?"
    r"(?:area(?:\s*/\s*subarea)?(?: de (?:conhecimento|estudo|concentracao|atuacao))?|subarea|"
    r"setor de estudos?|campo de conhecimento|materia|disciplinas?|componente curricular|perfil)"
    r"\s*(?:\(s\))?\s*[:\-–]\s*")
FIM_NOME_AREA_RE = re.compile(
    r"\s+[-–|;]\s+|\s*\(|\s+\d+\s*(?:\(|vagas?\b)|\s+vagas?\b|\s+requisit|\s+classe\b|"
    r"\s+regime\b|\s+titulacao\b|\s+n[ºo°]\s|\s+conteudo|:|\.\s")


def _nome_area(orig_linha, norm_linha):
    corte = FIM_NOME_AREA_RE.search(norm_linha)
    nome = orig_linha[: corte.start()] if corte else orig_linha
    return cortar(nome.strip(" -–:;,"), 80)


def _temas_do_bloco(orig_b, norm_b):
    """Temas dentro do bloco de uma area: depois de um cabecalho ou lista numerada."""
    tem = temas_prova(orig_b, norm_b)
    if tem:
        return tem
    itens = list(re.finditer(r"(?:^|\n|\s)(\d{1,2})[.)]\s+(?=[A-Za-zÀ-ú])", orig_b))
    if len(itens) >= 3:
        bloco = orig_b[itens[0].start(): itens[-1].end() + 160]
        bloco = re.sub(r"\s*\b\d{1,2}[.)]\s+", "; ", limpar(bloco)).strip(" ;:.")
        return cortar(bloco, 400)
    return None


def areas_de_fisica(orig, norm):
    """Agrupa por area de Fisica as vagas, a titulacao e os temas da prova.

    Num edital grande a mesma area aparece no quadro de vagas e de novo no
    anexo de conteudo programatico; as informacoes sao juntadas pelo nome.
    """
    marcas = list(MARCADOR_AREA_RE.finditer(norm))
    areas = {}
    for i, m in enumerate(marcas):
        fim_linha = norm.find("\n", m.end())
        fim_linha = len(norm) if fim_linha == -1 else fim_linha
        linha_n = norm[m.end(): fim_linha]
        if not re.search(r"\bfisica\b", linha_n) or "educacao fisica" in linha_n:
            continue
        nome = _nome_area(orig[m.end(): fim_linha], linha_n)
        if len(nome) < 4:
            continue
        chave = re.sub(r"\W+", " ", sem_acento(nome)).strip()
        fim_bloco = marcas[i + 1].start() if i + 1 < len(marcas) else len(norm)
        fim_bloco = min(fim_bloco, m.start() + 4000)
        ob, nb = orig[m.start(): fim_bloco], norm[m.start(): fim_bloco]
        dados = areas.setdefault(chave, {"nome": nome})
        mv = re.search(r"\b(\d{1,3})\s*(?:\([a-z]+\)\s*)?vagas?\b", nb[:500])
        if mv and "vagas" not in dados:
            dados["vagas"] = orig[m.start() + mv.start(): m.start() + mv.end()].strip()
        if "titulacao" not in dados:
            tit = titulacao(ob, nb)
            if tit and re.search(r"fisic|licenciatura|bacharel|doutor|mestr|gradua", sem_acento(tit)):
                dados["titulacao"] = tit
        if "temas" not in dados:
            tem = _temas_do_bloco(ob, nb)
            if tem:
                dados["temas"] = tem
    return list(areas.values())


def _texto_area(a):
    partes = [a["nome"]]
    if a.get("vagas"):
        partes.append(a["vagas"])
    if a.get("titulacao"):
        tit = a["titulacao"]
        m = re.search(r"(?i)requisitos?(?: m[ií]nimos?)?\s*:?\s*", tit)
        if m:
            tit = tit[m.end():]          # so o requisito, sem repetir area e vagas
        partes.append("titulação: " + tit.strip(" -:"))
    if a.get("temas"):
        partes.append("temas: " + a["temas"])
    return " | ".join(partes)



_MESES_EN = {m: i + 1 for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])}
_PRAZO_EN_RE = re.compile(
    r"(?i)(?:application\s+deadline|deadline(?:\s+for\s+applications?)?|closing\s+date|apply\s+(?:by|before)|"
    r"applications?\s+(?:will\s+be\s+|are\s+)?(?:accepted|received|considered)\s+(?:until|through|by)|"
    r"review\s+of\s+applications\s+(?:will\s+)?begins?(?:\s+on)?|expires?\s+on|"
    r"applications?\s+(?:close|due)(?:\s+on)?)\s*[:\-]?\s*(?:is\s+|on\s+)?(.{0,40})")
_DATA_EN_RE = [
    (re.compile(r"(\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?([A-Za-z]{3})[a-z]*\.?,?\s+(\d{4})"), "dma"),
    (re.compile(r"([A-Za-z]{3})[a-z]*\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})"), "mda"),
    (re.compile(r"(\d{4})-(\d{2})-(\d{2})"), "amd"),
    (re.compile(r"(\d{1,2})[./](\d{1,2})[./](\d{4})"), "dma_num"),
]


def prazo_em_ingles(texto):
    """ "Deadline: 15 January 2027", "Applications accepted until March 1, 2027"...
    -> "até 15/01/2027 (deadline)". None se nao achar uma data clara."""
    for m in _PRAZO_EN_RE.finditer(texto or ""):
        trecho = m.group(1)
        for rx, ordem in _DATA_EN_RE:
            d = rx.search(trecho)
            if not d:
                continue
            try:
                if ordem == "dma":
                    dia, mes, ano = int(d.group(1)), _MESES_EN[d.group(2).lower()[:3]], int(d.group(3))
                elif ordem == "mda":
                    mes, dia, ano = _MESES_EN[d.group(1).lower()[:3]], int(d.group(2)), int(d.group(3))
                elif ordem == "amd":
                    ano, mes, dia = (int(x) for x in d.groups())
                else:
                    dia, mes, ano = (int(x) for x in d.groups())
                datetime.date(ano, mes, dia)
            except (KeyError, ValueError):
                continue
            return f"até {dia:02d}/{mes:02d}/{ano} (deadline)"
    return None


# frase de regra da prova, nao assunto ("A Prova Didatica tera duracao de 50 minutos...")
_REGRA_PROVA = re.compile(r"\b(?:minutos?|duracao|tolerancia|candidat|sorteio|sortead|banca|comissao|examinador|"
                          r"sera|serao|devera|deverao|horas?|pontuacao|nota|notas|peso|recurso|inscric|"
                          r"eliminatori|classificatori|apresentacao|realizad|aplicad|criterio|avaliad|"
                          r"prova (?:escrita|didatica|pratica|oral|de titulos))\b")


def frase_de_regra(texto):
    return bool(_REGRA_PROVA.search(sem_acento(texto).lower()))


# Vagas no exterior (EMA/magnetism.eu, Nature Careers...): campos em ingles "Rotulo : valor".
_ROTULOS_EN = [
    ("Instituição", r"lab\s*/\s*company|host institution|institution|university|employer|organi[sz]ation"),
    ("Local", r"location|place of work|work location"),
    ("Remuneração", r"yearly income|annual salary|salary|remuneration|stipend|income"),
    ("Início", r"starting date|start date|expected start(?:ing)? date|start of (?:the )?position"),
    ("Duração", r"duration|contract length|length of (?:the )?contract|contract duration|appointment term"),
    ("Contato", r"informal enquiries|informal inquiries|contact person|contact|enquiries"),
    ("Site do grupo", r"group website|group web ?page|lab website|website"),
]
_FIM_EN = (r"(?:lab\s*/\s*company|host institution|institution|university|employer|organi[sz]ation|location|"
           r"place of work|yearly income|annual salary|salary|remuneration|stipend|income|starting date|start date|"
           r"duration|contract length|informal enquiries|informal inquiries|contact person|contact|enquiries|"
           r"group website|website|expiration|application deadline|deadline|closing date|description of the offer|"
           r"job description|description|requirements|qualifications|how to apply)\s*:")


# Documentos que a vaga pede (pos-doc no Brasil ou no exterior)
_DOCUMENTOS = [
    ("CV", r"\bcv\b|curriculum vitae|\bresume\b|curriculo(?! lattes)"),
    ("currículo Lattes", r"lattes"),
    ("carta de apresentação", r"cover letter|motivation letter|letter of motivation|letter of interest|"
                              r"carta de (?:apresentacao|motivacao|intencao|interesse)"),
    ("cartas de recomendação", r"(?:recommendation|reference|referee|support) letters?|letters? of (?:recommendation|"
                               r"reference|support)|(?:names?|contacts?|contact details) (?:and [a-z ]+ )?of "
                               r"(?:two|three|2|3|at least two|at least three) (?:referees|references)|"
                               r"cartas? de (?:recomendacao|referencia)"),
    ("projeto ou plano de pesquisa", r"research (?:statement|proposal|plan|interests statement)|statement of research|"
                                     r"projeto de pesquisa|plano de (?:trabalho|pesquisa)|proposta de pesquisa"),
    ("lista de publicações", r"publication list|list of publications|lista de publicacoes|producao cientifica"),
    ("diplomas e históricos", r"transcripts?|copy of (?:the )?(?:phd|doctoral) (?:diploma|certificate)|"
                              r"diploma|historico escolar"),
]
_QUANTAS_CARTAS = re.compile(r"\b(two|three|2|3|duas|tres)\b[^.]{0,40}(?:letters?|referees?|references|cartas)")


def documentos_pedidos(norm):
    achados = []
    for nome, padrao in _DOCUMENTOS:
        if re.search(padrao, norm):
            if nome == "cartas de recomendação":
                m = _QUANTAS_CARTAS.search(norm)
                if m:
                    n = {"two": "2", "duas": "2", "three": "3", "tres": "3"}.get(m.group(1), m.group(1))
                    nome = f"{n} cartas de recomendação"
            achados.append(nome)
    return "; ".join(achados) if len(achados) >= 2 else None


def campos_em_ingles(orig):
    """{rotulo: valor} dos campos em ingles de uma vaga. Vazio se nao parecer vaga em ingles."""
    achados = {}
    for rotulo, padrao in _ROTULOS_EN:
        if rotulo in achados:
            continue
        for m in re.finditer(r"(?i)(?<![a-z])(?:" + padrao + r")\s*:\s*", orig):
            resto = orig[m.end():m.end() + 300]
            fim = re.search(r"(?i)\n|(?<![a-z])" + _FIM_EN, resto)
            valor = (resto[:fim.start()] if fim else resto[:200]).strip(" .;,|-–")
            if 2 <= len(valor) <= 200 and not re.match(r"(?i)\[?yyyy", valor):
                achados[rotulo] = re.sub(r"\s+", " ", valor)
                break
    m = re.search(r"(?i)expiration\s*:\s*(\d{4})-(\d{2})-(\d{2})", orig)
    if m:
        achados["_expira"] = f"até {m.group(3)}/{m.group(2)}/{m.group(1)} (expiration)"
    return achados if len([k for k in achados if not k.startswith("_")]) >= 2 else {}


def extrair(fonte, titulo, listagem=""):
    """Campos do resumo, na ordem em que aparecem no leitor."""
    orig, norm = preparar((fonte["pagina"] or "") + "\n" + (fonte["pdf"] or ""))
    # Para escolher a area de Fisica, "Educacao Fisica", "Disfuncoes Fisicas" etc.
    # sao apagadas (mesmo tamanho, as posicoes continuam batendo com o original).
    norm_f = FALSOS_FISICA_RE.sub(lambda m: " " * len(m.group(0)), norm)
    preferir = ["fisica"] if FISICA_RE.search(norm_f) else None
    campos = [
        ("Instituição", instituicao(titulo, orig, listagem)),
        ("Do que se trata", do_que_trata(fonte["pagina"], titulo)),
        ("Cargo e vagas", vagas(orig, norm_f, preferir)),
        ("Titulação exigida", titulacao(orig, norm_f, preferir)),
        ("Remuneração", remuneracao(orig, norm, preferir)),
        ("Regime", regime(norm)),
        ("Inscrições", evento(orig, norm, inicio_ou_fim=True, chaves=[r"periodo de inscric", r"inscricoes? (?:abertas|"
                                           r"(?:poderao ser|serao) (?:feitas|realizadas))",
                                           r"(?:se )?inscrever(?:-se)?|inscreva-se|inscritos? ate",
                                           r"inscricoes?", r"inscricao"])),
        ("Isenção da taxa", evento(orig, norm, [r"pedidos? de isencao", r"solicitacao de isencao",
                                                r"isencao"])),
        ("Taxa", taxa(orig, norm)),
        ("Etapas", etapas(norm)),
        ("Data da prova", evento(orig, norm, [r"aplicacao das? provas?", r"realizacao das? provas?",
                                              r"data da prova", r"provas? objetivas?",
                                              r"provas? escritas?", r"prova didatica",
                                              r"provas? (?:sera|serao) (?:realizadas?|aplicadas?)"])),
        ("Local da prova", local_prova(orig, norm)),
        ("Resultado final", evento(orig, norm, [r"resultado final", r"homologacao do resultado"])),
        ("Temas da prova", temas_prova(orig, norm_f, preferir)),
        ("Banca", banca(norm)),
    ]
    # vaga em ingles (pos-doc no exterior): "Deadline: 15 January 2027" vira o campo Inscricoes
    if not dict(campos).get("Inscrições"):
        prazo_en = prazo_em_ingles(orig)
        if prazo_en:
            campos = [(r, prazo_en if r == "Inscrições" else v) for r, v in campos]
    # vaga em ingles: laboratorio, cidade, salario, inicio, duracao, contato
    en = campos_em_ingles(orig)
    if en:
        if not dict(campos).get("Inscrições") and en.get("_expira"):
            campos = [(r, en["_expira"] if r == "Inscrições" else v) for r, v in campos]
        trocar = {"Instituição", "Remuneração"}
        campos = [(r, en[r] if r in trocar and en.get(r) else v) for r, v in campos]
        pos = next((i for i, (r, _) in enumerate(campos) if r == "Instituição"), 0) + 1
        extras = [(r, en[r]) for r in ("Local", "Início", "Duração", "Contato", "Site do grupo") if en.get(r)]
        campos = campos[:pos] + extras + campos[pos:]
    docs = documentos_pedidos(norm)
    if docs and not dict(campos).get("Documentos pedidos"):
        campos.append(("Documentos pedidos", docs))
    d = dict(campos)
    if d.get("Titulação exigida") and d.get("Titulação exigida") == d.get("Cargo e vagas"):
        m = re.search(r"(?i)requisitos?\s*(?:m[ií]nimos?)?\s*:\s*(.+)", d["Titulação exigida"])
        campos = [(r, (m.group(1).strip() if m else None) if r == "Titulação exigida" else v)
                  for r, v in campos]
    # Duas ou mais areas de Fisica: um item por area, no lugar dos campos gerais.
    areas = areas_de_fisica(orig, norm_f) if preferir else []
    if len(areas) >= 2:
        trocar = {"Cargo e vagas", "Titulação exigida", "Temas da prova"}
        campos = [(r, v) for r, v in campos if r not in trocar]
        posicao = next((i for i, (r, _) in enumerate(campos) if r == "Remuneração"), 2)
        campos.insert(posicao, (f"Vagas de Física ({len(areas)} áreas)",
                                [_texto_area(a) for a in areas]))
    return [(r, v) for r, v in campos if v]


# ------------------------------------------------- v160: oportunidades (editais de fomento e bolsas)
# Edital de agencia (CNPq, CAPES, FAPs, Serrapilheira) nao e concurso: o que importa e o que financia, quem
# pode pedir, quanto paga (por bolsa ou por proposta, separado do total da chamada), quantas bolsas e o prazo
# de submissao. Campo que nao aparece fica de fora (nada de texto solto da pagina no lugar).

OP_VERSAO = 1               # suba para refazer so os resumos de oportunidades

_ORGAOS_OP = ["FAPESB", "FAPITEC", "FAPEMA", "FAPEAL", "FACEPE", "FUNCAP", "FAPESQ", "FAPERN", "FAPEPI",
              "FAPESP", "FAPEMIG", "FAPERJ", "CNPq", "CAPES", "FINEP", "Serrapilheira", "ICTi", "Fiocruz", "Embrapa"]
_ORGAO_HOST = {"cnpq": "CNPq", "capes": "CAPES", "fapesb": "FAPESB", "fapitec": "FAPITEC", "fapema": "FAPEMA",
               "fapeal": "FAPEAL", "facepe": "FACEPE", "funcap": "FUNCAP", "fapesq": "FAPESQ", "fapern": "FAPERN",
               "fapepi": "FAPEPI", "serrapilheira": "Instituto Serrapilheira"}


def orgao_oportunidade(titulo, link=""):
    """Sigla da agencia pelo titulo ("Edital FAPESB/SECTI No 003/2026" -> "FAPESB/SECTI") ou pelo endereco."""
    for sigla in _ORGAOS_OP:
        m = re.search(rf"\b{re.escape(sigla)}(?:/[A-Z]{{2,10}})*\b", titulo or "", re.I)
        if m:
            achado = m.group(0)
            return "Instituto Serrapilheira" if sigla == "Serrapilheira" else (
                achado if achado.upper() == achado or "/" in achado else sigla)
    caminho = (link or "").lower()
    for chave, nome in _ORGAO_HOST.items():
        if chave in caminho:
            return nome
    return None


_OBJ_VERBO = (r"tem (?:por|como) (?:objeto|objetivo|finalidade)|objetiva(?:m)?|tem por fim|visa(?:m)?|"
              r"destina-se a|se destina a|tem o objetivo de")
_TITULO_OBJ = re.compile(r"(?:^|\n)[ \t]*(?:\d+(?:\.\d+)*\s*[.)\-–]?\s*)?(?:d[oa]s?\s+)?(?:objeto|objetivos?(?: geral)?|"
                         r"finalidade)\s*(?:da chamada|do edital)?\s*[:.\-–]?[ \t]*\n")
_NUM_ITEM = re.compile(r"^\s*(?:\d+(?:\.\d+)*\s*[.)\-–]?\s+|[a-z]\)\s*|[ivx]{1,4}\s*[-–)]\s*)")


def _sem_numero(frase):
    """"5.1 O prazo...", "a) Apoiar..." -> sem a numeracao do item."""
    if not frase:
        return frase
    f = re.sub(r"^(?:\d+(?:\.\d+)*\s*[.)\-–]?\s*)?[A-ZÀ-Ú]{4,}(?:\s+[A-ZÀ-Ú]{2,})*\s+(?=\d|[A-ZÀ-Ú][a-zà-ú])", "",
               frase.strip())                       # titulo da secao ("5. DURACAO") colado na frase
    f = _NUM_ITEM.sub("", f, count=1).strip()
    return (f[:1].upper() + f[1:]) if f else frase


def _ate_o_ponto(orig, ini, fim, limite=260):
    """Como frase_em_volta, mas ";" nao corta (listas de prazos e niveis dentro da mesma frase)."""
    esq, _ = _limites(orig, ini, fim)
    m = re.search(r"\.(?:\s|$)", orig[fim:fim + 500])
    dir_ = fim + (m.start() + 1 if m else 500)
    return cortar(sem_titulo_de_secao(orig[esq:dir_]).strip(" ;"), limite)


def _frase_apos(orig, pos, limite=320):
    """A frase que comeca logo depois de `pos` (pula numeracao de item)."""
    resto = orig[pos:]
    pulo = len(resto) - len(resto.lstrip())
    resto = resto.lstrip()
    m = _NUM_ITEM.match(resto)
    ini = pos + pulo + (m.end() if m else 0)
    if ini >= len(orig):
        return None
    return frase_em_volta(orig, ini, ini + 1, limite)


def objeto_oportunidade(orig, norm, pagina, titulo):
    cands = []
    for m in re.finditer(rf"\b(?:{_OBJ_VERBO})\b", norm):
        frase = frase_em_volta(orig, m.start(), m.end(), 420)
        fn = sem_acento(frase)
        if len(frase) < 40 or "r$" in fn[:40]:
            continue
        # "O CNPq torna publica a Chamada ..., que tem por objeto conceder bolsas" -> "Conceder bolsas"
        mv = re.search(rf"\b(?:{_OBJ_VERBO})\b\s*(?::\s*)?", fn)
        corte = frase[mv.end():] if mv else frase
        if len(corte) >= 40 and mv and mv.start() > 0:
            frase = corte[:1].upper() + corte[1:]
        cands.append((frase_completa(frase) >= 2, 0, m.start(), frase))
    for m in _TITULO_OBJ.finditer(norm):
        frase = _frase_apos(orig, m.end(), 420)
        if frase and len(frase) >= 40:
            cands.append((frase_completa(frase) >= 2, 1, m.start(), frase))
    if cands:
        cands.sort()
        return _sem_numero(cortar(sem_titulo_de_secao(cands[0][3]), 320))
    texto = do_que_trata(pagina, titulo)
    return texto


# Inicio de cada item de uma lista: "a)", "I -", "3.2.1.1", "-", "•"
_MARCA_ITEM = re.compile(r"(?:(?<=\n)|(?<=;\s)|(?<=:\s)|(?<=^))[ \t]*(?:[a-z]\)|\([a-z]\)|[ivx]{1,4}\s*[-–)]|[-•●▪]"
                         r"|\d+(?:\.\d+){2,}\.?)\s+")
# Linha que abre outra secao: "4. RECURSOS", "3.3 Da proposta", "DOS RECURSOS FINANCEIROS"
_TITULO_SECAO = re.compile(r"\n[ \t]*(?:\d{1,2}(?:\.\d{1,2})?\s*[.)\-–]?\s+[A-ZÀ-Ú]|[A-ZÀ-Ú][A-ZÀ-Ú ,/]{8,}\n)")
_CHAVES_QUEM = [r"criterios de elegibilidade", r"requisitos (?:e compromissos )?(?:obrigatorios )?(?:do|da|dos|das|para o|para a|para)"
                r" (?:proponentes?|candidat\w*|bolsistas?|coordenador\w*|pesquisador\w*|equipe|inscricao|participacao|concorrer)",
                r"(?:poderao|podem|podera|pode) (?:submeter|participar|se candidatar|concorrer|apresentar propostas?|"
                r"se inscrever|pleitear)", r"sao elegiveis", r"publico[- ]alvo", r"quem pode (?:participar|se inscrever|concorrer)",
                r"(?:o|a) (?:proponente|candidat[oa]) deve(?:ra)?(?: atender| preencher| possuir| ter| ser)?",
                r"requisitos? (?:do|da) (?:proponente|candidat\w*)", r"elegibilidade"]
_SINAL_QUEM = re.compile(r"doutor|mestr|graduad|vinculo|pesquisador|residente|brasileir|estrangeir|lattes|bolsista|"
                         r"estudante|instituic|empresa|matriculad|docente|professor|nacionalidade|domicil|sediad")


def _itens_apos(orig, ini, fim_max):
    trecho = orig[ini:fim_max]
    marcas = list(_MARCA_ITEM.finditer(trecho))
    if not marcas or marcas[0].start() > 260:
        return []
    itens = []
    for i, mk in enumerate(marcas[:8]):
        fim = marcas[i + 1].start() if i + 1 < len(marcas) else len(trecho)
        texto = trecho[mk.end():fim]
        corte = _TITULO_SECAO.search(texto)
        parar = bool(corte)
        if corte:
            texto = texto[:corte.start()]
        fim_linha = re.search(r"[.;]\s*\n", texto)     # item acaba no ";" ou "." do fim da linha
        if fim_linha:
            parar = parar or bool(texto[fim_linha.end():].strip())
            texto = texto[:fim_linha.start()]
        texto = limpar(texto).strip(" ;,.")
        texto = re.sub(r"(?:;|,)?\s+(?:e|ou)$", "", texto).strip(" ;,")
        if len(texto) >= 8 and not texto.endswith(":") and not re.search(r"(?i)itens abaixo|seguintes requisitos", texto):
            itens.append(cortar(texto[:1].upper() + texto[1:], 170))
        if parar or len(itens) >= 6:
            break
    return itens


def quem_pode(orig, norm):
    melhores = []
    for k, chave in enumerate(_CHAVES_QUEM):
        for m in re.finditer(chave, norm):
            itens = _itens_apos(orig, m.end(), m.end() + 2200)
            itens = [x for x in itens if not REAIS_RE.search(x)]
            sinais = sum(bool(_SINAL_QUEM.search(sem_acento(x))) for x in itens)
            if len(itens) >= 2 and sinais:
                melhores.append((-sinais, k, m.start(), itens))
    if melhores:
        melhores.sort(key=lambda x: x[:3])
        return melhores[0][3]
    frase = frase_com(orig, norm, _CHAVES_QUEM, excluir=("r$",), limite=240)
    if frase and _SINAL_QUEM.search(sem_acento(frase)) and not frase.rstrip().endswith(":"):
        return frase
    return None


_REAL_ESCALA = re.compile(r"\s*(mil|milh(?:ao|oes)|bilh(?:ao|oes))\b")
_CLASSES_VALOR = [
    ("total", ("valor global", "valor total", "total de", "totalizando", "montante", "recursos financeiros",
               "orcamento", "disponibilizad", "sera(o) destinad", "serao destinad", "sera destinad", "dotacao",
               "investimento de", "recursos da ordem", "recursos no valor", "valor estimado", "global estimado",
               "aporte de", "em apoio")),
    ("proposta", ("cada proposta", "por proposta", "por projeto", "cada projeto", "valor maximo", "faixa",
                  "solicitar ate", "solicitar o valor", "limite de", "teto", "por pesquisador", "por grupo",
                  "por proponente", "cada proponente", "por beneficiario", "valor de ate", "propostas de ate",
                  "projetos de ate")),
    ("bolsa", ("mensalidade", "mensal", "bolsa no valor", "valor da bolsa", "valor das bolsas", "bolsa de",
               "bolsas de", "valor mensal")),
]
_ROTULO_VALOR = {"bolsa": "Bolsa", "proposta": "Por proposta", "total": "Total da chamada"}


def valores_oportunidade(orig, norm):
    achados = {"bolsa": [], "proposta": [], "total": []}
    vistos = set()
    for m in REAIS_RE.finditer(orig):
        antes = norm[max(0, m.start() - 130): m.start()]
        depois = norm[m.end(): m.end() + 70]
        if "taxa" in antes[-50:] or "inscricao" in antes[-30:] or "multa" in antes[-40:]:
            continue
        valor = re.sub(r"R\$\s?", "R$ ", m.group(0))
        esc = _REAL_ESCALA.match(depois)
        if esc:
            valor += " " + orig[m.end():m.end() + esc.end()].strip()
        if valor in vistos:
            continue
        mensal = re.match(r"[^.;\n]{0,40}?(?:mensa|por mes|ao mes|/mes)", depois) or re.search(
            r"(?:mensalidade|valor mensal|mensal de|mensais? de)[^.;\n]{0,30}$", antes)
        cands = []
        for cls, chaves in _CLASSES_VALOR:
            for k in chaves:
                p = antes.rfind(k)
                if p >= 0:
                    cands.append((p, cls))
        cls = max(cands)[1] if cands else None
        if mensal:
            cls = "bolsa"
        elif cls == "bolsa" and not mensal:
            # "bolsas" perto de um valor grande e o orcamento das bolsas, nao o valor de cada uma
            num = float(re.sub(r"[^\d,]", "", m.group(0)).replace(",", ".") or 0)
            cls = "total" if (num >= 30000 or esc) else "bolsa"
        if cls is None:
            continue
        # "Linha 1 (Bolsas DT) ... R$ x": diz de que parte da chamada e o valor
        rot = re.search(r"linhas?\s+(\d+(?:\s*(?:e|,)\s*\d+)*)[^.;]{0,90}$", antes)
        extra = ""
        if rot and cls == "total":
            extra = f" (linha{'s' if re.search(r'\d\D+\d', rot.group(1)) else ''} {rot.group(1)})"
        if cls == "bolsa" and mensal:
            extra = " por mês"
        vistos.add(valor)
        if len(achados[cls]) < 3:
            achados[cls].append(valor + extra)
    saida = []
    for cls in ("bolsa", "proposta", "total"):
        if achados[cls]:
            vals = achados[cls]
            pre = "até " if cls == "proposta" else ""
            saida.append(f"{_ROTULO_VALOR[cls]}: {pre}" + (" e ".join(vals) if len(vals) <= 2 else
                                                           ", ".join(vals[:-1]) + " e " + vals[-1]))
    return saida or None


_QTD_RE = re.compile(r"\b(?:ate|no maximo|serao (?:concedid\w+|selecionad\w+|apoiad\w+|contemplad\w+|financiad\w+)|"
                     r"apoiar|selecionar|conceder|contemplar|financiar|aprovad\w+|oferta de|oferece|serao ofertad\w+|"
                     r"total de)\s+(?:no maximo\s+|ate\s+|de\s+)?(\d{1,4})\s*(?:\([a-z ]+\)\s*)?"
                     r"(?:novas?\s+)?(bolsas?|bolsistas|projetos|propostas|pesquisador\w*|vagas|cotas|candidat\w+|"
                     r"jovens cientistas|cientistas|grupos)\b")


def quantidade_oportunidade(orig, norm):
    for m in _QTD_RE.finditer(norm):
        frase = frase_em_volta(orig, m.start(), m.end(), 240)
        fn = sem_acento(frase)
        if re.search(r"cada proponente|por proponente|por cpf|uma unica|apenas uma|apenas 1|por pesquisador|"
                     r"por instituic|reserva|pessoas? com deficiencia|cotas? para", fn):
            continue
        return _sem_numero(frase)
    return None


def duracao_oportunidade(orig, norm):
    rx = re.compile(r"\b(?:prazo (?:maximo )?de (?:execucao|vigencia|duracao)|duracao|vigencia (?:das? bolsas?|"
                    r"dos? projetos?|maxima)|(?:serao|sera) concedidas? (?:pelo prazo|por um periodo|por ate|por)|"
                    r"periodo de (?:execucao|vigencia))")
    for m in rx.finditer(norm):
        frase = _ate_o_ponto(orig, m.start(), m.end(), 260)
        if re.search(r"\d+\s*(?:\([a-z ]+\)\s*)?(?:meses|anos?)\b", sem_acento(frase)):
            return _sem_numero(frase)
    return None


def prazo_oportunidade(orig, norm):
    periodo = evento(orig, norm, inicio_ou_fim=True, chaves=[
        r"periodo de (?:submissao|inscric|envio)", r"inscricoes? (?:abertas|(?:poderao ser|serao) (?:feitas|realizadas))",
        r"inscricoes?:", r"submissao de propostas?:", r"recebimento das propostas"])
    if periodo and re.search(r"\s(?:a|ate|e|-|–)\s", sem_acento(periodo)):
        return periodo
    limite = evento(orig, norm, chaves=[
        r"data limite (?:para )?(?:a )?(?:submissao|envio|inscric|apresentacao)",
        r"prazo (?:final |limite )?(?:para )?(?:a )?(?:submissao|envio|inscric|apresentacao)",
        r"(?:submissao|envio) (?:das|de) propostas?(?: ate)?", r"inscricoes? (?:ate|vao ate|seguem ate|encerram)",
        r"(?:submeter|enviar) (?:as |suas )?propostas? ate"])
    if limite:
        return limite if re.match(r"(?i)\s*(?:at[eé]|a partir)", limite) or re.search(r"\s(?:a|até|ate)\s", limite) \
            else "até " + limite
    return periodo


def _ano_passado(valor, agora=None):
    anos = [int(a) for a in re.findall(r"\b(20\d{2})\b", valor or "")]
    ano_atual = datetime.datetime.fromtimestamp(agora or time.time()).year
    return bool(anos) and max(anos) < ano_atual


def extrair_oportunidade(fonte, titulo, listagem="", link=""):
    """v160: campos de um edital de fomento ou chamada de bolsas."""
    orig, norm = preparar((fonte["pagina"] or "") + "\n" + (fonte["pdf"] or ""))
    resultado = evento(orig, norm, [r"resultado final", r"divulgacao do resultado final", r"homologacao do resultado final"])
    if _ano_passado(resultado):
        resultado = None               # resultado de edital antigo citado na pagina
    campos = [
        ("Instituição", orgao_oportunidade(titulo, link)),
        ("Do que se trata", objeto_oportunidade(orig, norm, fonte["pagina"], titulo)),
        ("Quem pode participar", quem_pode(orig, norm)),
        ("Valores", valores_oportunidade(orig, norm)),
        ("Quantidade", quantidade_oportunidade(orig, norm)),
        ("Duração", duracao_oportunidade(orig, norm)),
        ("Inscrições", prazo_oportunidade(orig, norm)),
        ("Resultado final", resultado),
    ]
    return [(r, v) for r, v in campos if v]


def pagina_basta_oportunidade(campos):
    achados = {r for r, _ in campos}
    return {"Inscrições", "Valores", "Quem pode participar"} <= achados


# ---------------------------------------------------------- formatacao

def para_html(campos, fonte):
    if not campos:
        return ""
    def valor(v):
        if isinstance(v, list):
            return "<ul>" + "".join(f"<li>{html.escape(str(x))}</li>" for x in v) + "</ul>"
        return html.escape(str(v))
    itens = "".join(f"<li><b>{html.escape(r)}:</b> {valor(v)}</li>" for r, v in campos)
    origem = (["página"] if fonte.get("pagina") else []) + (["PDF do edital"] if fonte.get("pdfs") else [])
    todos = fonte.get("pdfs_citados") or fonte.get("pdfs", [])
    links = "".join(f' <a href="{html.escape(u)}">[PDF {i}]</a>'
                    for i, u in enumerate(todos, 1))
    return (f"<ul>{itens}</ul><p><i>Extraído automaticamente de: {', '.join(origem)}."
            f"{links} Confira sempre no edital.</i></p>")


# ------------------------------------------------------------ orquestracao



def enriquecer(itens, cfg, estado, novos=frozenset(), primeira_vez=False):
    """Resume os itens do feed (pagina; PDFs so quando a pagina nao basta).

    - Na primeira geracao do feed: so os RESUMOS_PRIMEIRA_VEZ mais novos; os
      outros entram sem resumo e ficam assim (o leitor nao atualizaria depois).
    - Depois: todo item que ainda nao tem resumo e resumido, sem limite.
    Cada link e resumido uma unica vez (cache), mesmo que apareca em varios feeds.
    `novos`: links que acabaram de aparecer no feed; vem antes dos demais.
    """
    cache = estado.setdefault("_resumos", {})
    estado.pop("_ia", None)   # resto da versao com IA
    for it in itens:
        it["_max_pdfs"] = cfg.get("max_pdfs")
        it["_tipo_resumo"] = cfg.get("resumo")      # v160: "oportunidade" usa o extrator de editais de fomento
    ordem = sorted(itens, key=lambda it: it.get("link") not in novos)   # novos primeiro
    nome = cfg.get("nome")
    # 1) decide quem sera resumido agora (na 1a geracao, so os mais novos)
    fila, sem_resumo, ja_na_fila, refazer = [], 0, set(), 0
    for it in ordem:
        link = it.get("link")
        if not link or link in ja_na_fila or it.get("_sem_resumo"):
            continue
        reg = cache.get(link)
        if reg is not None and reg.get("sem_resumo") and link in novos and not primeira_vez:
            reg = None      # ficou sem resumo em outro feed; aqui e novo: resume agora
        if reg is not None:
            # resumo de versao antiga, ou item que ficou sem resumo na primeira
            # geracao do feed: refaz aos poucos, ate REFAZER_POR_VEZ por feed por execucao
            velho = ((reg.get("html") or reg.get("sem_resumo")) and reg.get("versao", 0) < VERSAO) or (
                # falha passageira (site fora, 429): tenta de novo depois de 12 h
                reg.get("erro") and not reg.get("html") and reg.get("quando", 0) < time.time() - 12 * 3600) or (
                # vaga no exterior lida antes de existirem os campos em ingles (cidade, laboratorio...)
                re.search(r"magnetism\.eu|nature\.com/naturecareers", link) and not reg.get("en_v2")) or (
                # v160: oportunidade lida com os campos de concurso: refaz com os campos de edital de fomento
                it.get("_tipo_resumo") == "oportunidade" and reg.get("op_v", 0) < OP_VERSAO and
                (reg.get("html") or reg.get("sem_resumo")))
            if not (velho and not primeira_vez and refazer < REFAZER_POR_VEZ):
                continue
            refazer += 1
        if primeira_vez and len(fila) >= RESUMOS_PRIMEIRA_VEZ:
            cache[link] = {"html": "", "quando": time.time(), "sem_resumo": True}
            sem_resumo += 1
        else:
            fila.append(it)
            ja_na_fila.add(link)
    # 2) resume em paralelo: o tempo e quase todo de download de paginas e PDFs
    if fila:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=EM_PARALELO) as pool:
            for it, registro in zip(fila, pool.map(_resumir_seguro, fila)):
                antigo = cache.get(it["link"]) or {}
                if registro.get("erro") and not registro.get("html") and antigo.get("html") \
                        and not registro.get("fora_do_ar"):
                    # v160: refazer falhou (site fora do ar agora): fica o resumo antigo, tenta de novo depois
                    continue
                cache[it["link"]] = registro
    # 3) poe o resumo na descricao
    for it in ordem:
        link = it.get("link")
        registro = cache.get(link) if link else None
        if registro and registro.get("html"):
            original = it.get("descricao") or ""
            it["descricao_html"] = registro["html"] + (
                f"<p><b>Da listagem:</b> {html.escape(original)}</p>" if original else "")
    if sem_resumo:
        print(f"[RESUMO] {nome}: primeira geração do feed; {sem_resumo} itens além dos "
              f"{RESUMOS_PRIMEIRA_VEZ} mais novos entraram sem resumo")

    limite = time.time() - 120 * 86400
    for link in [k for k, v in cache.items() if v.get("quando", 0) < limite]:
        del cache[link]
    return {it.get("link") for it in itens}


# ------------------------------------------------- checagem do conteudo

# Formas de escrever a area de Fisica num edital. "Educacao fisica" e apagada
# antes; "pessoa fisica" (CPF) nao casa com nenhuma destas.
FISICA_RE = re.compile(
    r"\b(?:em|de|da) fisica\b|\bfisica (?:geral|basica|experimental|teorica|aplicada|"
    r"moderna|classica|computacional|estatistica|matematica|nuclear|medica|quantica|"
    r"da materia|do estado solido|de materiais|ambiental|e astronomia)|\(fisica\)|"
    r"[:\-\u2013/] ?fisica\b|\bfisica ?[\-\u2013:/(]|\bphysics\b|"
    r"(?:^|[\n|\t])\s*fisica\b")             # celula de tabela: "Fisica" no inicio da linha


# Usos de "fisica" que nao sao a area de Fisica.
FALSOS_FISICA_RE = re.compile(
    r"\b(?:educacao|ed\.|pessoas?|atividades?|deficiencias?|integridade|aptidao|capacidade|"
    r"estrutura|presenca|forma|geografia|midia|copia|via|avaliacao|condicao|saude|"
    r"terapia|reabilitacao|seguranca|area|planta|localizacao|disfunc\w*|limitac\w*|"
    r"exercicios?|violencia|agressao|agressoes|lesoes?|incapacidade|ocupacional) fisicas?\b")


def _tem(texto, termos):
    return any(t in texto for t in termos)


# "Bacharelado em Fisica", "Bacharel em Fisica", "Fisica (Bacharelado)".
BACH_FISICA_RE = re.compile(r"bachar\w*[\s():,\-\u2013]*(?:(?:em|de)\s+)?fisica|"
                            r"fisica[\s,\-\u2013]*\(?\s*bachar")


def _so_bacharelado(norm, m):
    """True so quando o proprio requisito de Fisica e "bacharelado em Fisica"
    e nao ha licenciatura por perto. "Bacharelado em Quimica" na linha vizinha
    da tabela nao conta mais (antes, qualquer "bachar" a 300 caracteres contava)."""
    perto = norm[max(0, m.start() - 60): m.end() + 40]
    if not BACH_FISICA_RE.search(perto):
        return False
    return "licenciatura" not in norm[max(0, m.start() - 300): m.end() + 300]


def _exigido(texto_norm, termos):
    """Algum dos termos aparece como palavra inteira (UFS nao casa com UFSC)."""
    for termo in termos:
        if re.search(r"(?<![a-z0-9])" + re.escape(sem_acento(termo)) + r"(?![a-z0-9])", texto_norm):
            return True
    return False


def _avaliar_texto(texto, regra):
    """Devolve dict com: fisica (area ok), regiao (termo exigido achado),
    destaque e trecho. "licenciatura": a mencao a Fisica nao vale quando o
    requisito da propria vaga e so "bacharelado em Fisica"."""
    orig, norm = preparar(texto or "")
    norm = FALSOS_FISICA_RE.sub(lambda m: " " * len(m.group(0)), norm)
    t = re.sub(r"\s+", " ", norm)
    trecho, ok = "", False
    if regra.get("fisica"):
        for m in FISICA_RE.finditer(norm):
            if regra.get("licenciatura") and _so_bacharelado(norm, m):
                continue
            ok = True
            ini, fim = max(0, m.start() - 160), m.end() + 160
            trecho = "..." + re.sub(r"\s+", " ", orig[ini:fim]).strip() + "..."
            break
    if not ok and _tem(t, [sem_acento(x) for x in regra.get("termos", [])]):
        ok = True
    if not regra.get("fisica") and not regra.get("termos"):
        ok = True                       # sem regra de area: qualquer item serve
    exigir = regra.get("exigir") or []
    return {"fisica": ok, "regiao": (not exigir) or _exigido(t, exigir),
            "destaque": _tem(t, [sem_acento(x) for x in regra.get("destacar", [])]),
            "trecho": trecho}


def _checar_link(item, regra):
    """Abre a pagina (e, se ela nao bastar, os PDFs) e diz se o item interessa."""
    fonte = reunir(item["link"], item.get("_max_pdfs"))
    if len(fonte["pagina"]) < 200 and not fonte["pdfs_citados"] and not fonte["pdf"]:
        # pagina em branco ou de bloqueio: nao conclui nada, tenta de novo depois
        raise ValueError("página sem conteúdo legível")
    r = _avaliar_texto(item.get("titulo", "") + "\n" + fonte["pagina"], regra)
    falta = not (r["fisica"] and r["regiao"] and (r["destaque"] or not regra.get("destacar")))
    if falta and fonte["pdfs_citados"]:
        ler_pdfs(fonte)
    if fonte["pdf"]:
        r2 = _avaliar_texto(fonte["pdf"], regra)
        if r2["fisica"] and not r["fisica"]:
            r["trecho"] = r2["trecho"]
        for k in ("fisica", "regiao", "destaque"):
            r[k] = r[k] or r2[k]
    return {"ok": r["fisica"] and r["regiao"], "destaque": r["destaque"],
            "trecho": r["trecho"], "quando": time.time()}


def verificar_conteudo(itens, cfg, estado):
    """Mantem so os itens cujo conteudo (pagina + PDFs) bate com a regra do feed.

    Cada link e aberto uma unica vez; o resultado fica guardado. Itens que
    casam com "destacar" ganham uma estrela no titulo.
    """
    base = cfg["verificar_conteudo"]

    def regra_de(it):
        # Cada pagina do feed pode exigir termos proprios (ex.: so Nordeste).
        return dict(base, exigir=it.get("_exigir") or base.get("exigir") or [])

    def assinatura_de(it):
        # Se a regra mudar (no codigo ou no feeds.yml), o item e checado de novo.
        return hashlib.sha1(json.dumps([REGRA_VERSAO, regra_de(it)], sort_keys=True,
                                       ensure_ascii=False).encode()).hexdigest()[:10]
    regra = base
    cache = estado.setdefault("_conteudo", {})
    for it in itens:
        it["_max_pdfs"] = cfg.get("max_pdfs")
    faltam = [it for it in itens if not it.get("_sem_checagem")
              and cache.get(it["link"], {}).get("assinatura") != assinatura_de(it)]
    if faltam:
        from concurrent.futures import ThreadPoolExecutor

        def seguro(it):
            try:
                return _checar_link(it, regra_de(it))
            except Exception as exc:
                print(f"[CONTEUDO] não consegui abrir {it['link']}: {exc}")
                return None     # tenta de novo na proxima execucao
        falhas = 0
        with ThreadPoolExecutor(max_workers=EM_PARALELO) as pool:
            for it, res in zip(faltam, pool.map(seguro, faltam)):
                if res is None:
                    falhas += 1
                    it["_nao_abriu"] = True   # v170: fica a leitura anterior (se houver); nova tentativa na proxima rodada
                else:
                    res["assinatura"] = assinatura_de(it)
                    cache[it["link"]] = res
                    if not res["ok"]:
                        _FONTES.pop(it["link"], None)   # libera memoria
        sites = {_host(it["link"]) for it in faltam}
        if falhas == len(faltam) and falhas >= 3 and len(sites) >= 2:
            # nenhum edital abriu, de sites diferentes: rede fora do ar. Melhor manter
            # o feed anterior do que publicar um feed vazio ou incompleto. Se as falhas
            # sao todas de UM site (pagina com links de login, site bloqueando), so os
            # itens dele ficam de fora (e voltam a ser tentados na proxima rodada).
            raise RuntimeError(f"nenhum dos {falhas} itens abriu")
        if falhas:
            print(f"[CONTEUDO] {cfg.get('nome', '')}: {falhas} itens não abriram; valem a leitura anterior ou o "
                  "título e o resumo, e a página é tentada de novo na próxima rodada")
    mantidos = []
    for it in itens:
        if it.get("_sem_checagem"):
            mantidos.append(it)         # fonte ja filtrada (ex.: edital de FAP)
            continue
        res = cache.get(it["link"])
        if not res and it.get("_nao_abriu") and "news.google." not in it["link"]:
            # (Google Noticias fica de fora: o titulo da manchete foi justamente o que deixava passar lixo)
            # v170: pagina que nao abriu (429, 403, fora do ar) nao tira o item: sem leitura anterior, vale o que o
            # titulo e o resumo da fonte dizem (a pagina nao e guardada, entao e lida de novo na proxima rodada)
            r = _avaliar_texto(it.get("titulo", "") + "\n" + re.sub(r"<[^>]+>", " ", it.get("descricao") or ""), regra_de(it))
            if r["fisica"] and r["regiao"]:
                it["_so_titulo"] = True
                mantidos.append(it)
            continue
        if not res or not res["ok"]:
            continue
        if res.get("trecho") and regra.get("mostrar_trecho"):
            it["descricao"] = f"Trecho sobre Física: {res['trecho']}"
        if res.get("destaque") and regra.get("prefixo_destaque"):
            it["titulo"] = regra["prefixo_destaque"] + it["titulo"]
        mantidos.append(it)
    print(f"[CONTEUDO] {cfg['nome']}: {len(mantidos)} de {len(itens)} itens passaram "
          f"({len(faltam)} abertos agora)")
    limite = time.time() - 180 * 86400
    for link in [k for k, v in cache.items() if v.get("quando", 0) < limite]:
        del cache[link]
    return mantidos


def _resumir_seguro(item):
    try:
        return resumir_link(item)
    except Exception as exc:   # um item com problema nao derruba os outros
        print(f"[RESUMO] erro inesperado em {item.get('link')}: {exc}")
        return {"html": "", "quando": time.time(), "erro": str(exc)[:200]}


MES_NUM = {m: i for i, m in enumerate(MESES.split("|"), 1)}


def fim_das_inscricoes(valor, referencia=None):
    """(timestamp do ultimo dia, e_periodo) a partir do campo "Inscricoes".
    Sem ano escrito ("ate o dia 23 de dezembro"): usa o ano de `referencia`
    (quando o resumo foi feito) ou o seguinte, se a data ficaria mais de 60
    dias antes dela. None quando nao da para saber (datas estranhas)."""
    if not valor:
        return None
    v = sem_acento(valor)
    datas = []
    for m in re.finditer(r"(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?", v):
        d, mes, ano = int(m.group(1)), int(m.group(2)), m.group(3)
        datas.append([d, mes, int(ano) if ano else None])
    for m in re.finditer(rf"(\d{{1,2}})(?:o)?\s+de\s+({MESES})(?:\s+de\s+(\d{{4}}))?", v):
        datas.append([int(m.group(1)), MES_NUM[m.group(2)], int(m.group(3)) if m.group(3) else None])
    if not datas:
        return None
    # "13/04 a 20/04/2026": a primeira data herda o ano da ultima
    ano_final = next((d[2] for d in reversed(datas) if d[2]), None)
    if ano_final is None:
        ref = datetime.datetime.fromtimestamp(referencia or time.time())
        d, mes, _ = datas[-1]
        ano_final = ref.year
        try:
            if datetime.datetime(ano_final, mes, d) < ref - datetime.timedelta(days=60):
                ano_final += 1
        except ValueError:
            return None
    d, mes, ano = datas[-1]
    ano = ano or ano_final
    if ano < 100:
        ano += 2000
    try:
        quando = datetime.datetime(ano, mes, d, 23, 59).timestamp()
    except ValueError:
        return None
    # v156: data de uma lei ou resolucao citada no texto ("Resolucao de 28/12/2012") nao e prazo
    if quando < (referencia or time.time()) - 2 * 365 * 86400:
        return None
    return quando, len(datas) >= 2 or bool(re.search(r"\bate\b", v))


_NAV_BLOG = re.compile(r"(?i)^(?:postagem|postagens|post|posts|mensagem|artigo)s? (?:mais )?(?:recentes?|antigas?|"
                       r"anterior(?:es)?|seguintes?|novas?)$|^(?:p[aá]gina inicial|in[ií]cio|home|pr[oó]xim[ao]s?|"
                       r"anterior|newer posts?|older posts?|leia mais|veja mais|ler mais|saiba mais|continue lendo|"
                       r"compartilhar|coment[aá]rios?)$")
_BLOGS = ("blogspot.", "wordpress.com", "medium.com", "tumblr.com", "wixsite.com", "webnode.")


def _rotulos_remuneracao(texto):
    """v158: "R$ x (remuneracao) + R$ y (vencimento) + ... (remuneracao)" -> sem rotulo repetido e sem "+"
    (os valores nao se somam)."""
    partes = [p.strip() for p in re.split(r"\s\+\s", texto) if p.strip()]
    if len(partes) < 2:
        return texto
    vistos, saida = set(), []
    for p in partes:
        m = re.search(r"\(([^)]+)\)\s*$", p)
        rot = m.group(1).lower() if m else p
        if rot in vistos:
            continue
        vistos.add(rot)
        saida.append(p)
    return " · ".join(saida)


def arrumar_campos(campos):
    """v158: limpa campos lidos (tambem os guardados em leituras antigas)."""
    d = dict(campos)
    saida = []
    for rotulo, valor in campos:
        if isinstance(valor, str):
            v = valor.strip()
            if rotulo == "Data da prova" and v == (d.get("Inscrições") or "").strip():
                continue                  # prova = periodo de inscricao: leitura errada
            if rotulo == "Do que se trata":
                outros = " ".join(x for r, x in campos if r != rotulo and isinstance(x, str))
                if v[:1].islower() or (len(v) > 40 and v[:60] in outros):
                    continue              # comeca no meio da frase ou repete Cargo e vagas
                v = re.sub(r"\s+[-–|:]\s+\S{0,3}(\.\.\.|…)$", "", v)   # cortado pela fonte (" - D...")
            if rotulo == "Remuneração":
                v = _rotulos_remuneracao(v)
                m = re.match(r"(?i)^from\s+(.+?)\s+to\s+(.+)$", v)
                if m:
                    v = f"de {m.group(1)} a {m.group(2)}"
                v = re.sub(r"(?i)\bper month\b", "por mês", v)
                v = re.sub(r"(?i)\bper (?:year|annum)\b", "por ano", v)
                v = re.sub(r"(?i)\bgross\b", "bruto", v)
            if rotulo == "Inscrições" and "(expiration)" in v:
                v = re.sub(r"^até\s+", "anúncio expira em ", v.replace(" (expiration)", ""))
            valor = v
        saida.append((rotulo, valor))
    return saida


def campos_do_registro(registro):
    """Campos (rotulo, valor) de um resumo; resumos antigos so tem o HTML."""
    registro = registro or {}
    if registro.get("campos"):
        return arrumar_campos([tuple(c) for c in registro["campos"]])
    campos = []
    for m in re.finditer(r"<li><b>(.*?):</b>\s*(.*?)</li>(?=<li><b>|</ul>)", registro.get("html") or "", re.S):
        valor = m.group(2)
        if valor.startswith("<ul>"):
            valor = [html.unescape(x) for x in re.findall(r"<li>(.*?)</li>", valor, re.S)]
        else:
            valor = html.unescape(re.sub(r"<[^>]+>", "", valor))
        campos.append((html.unescape(m.group(1)), valor))
    return arrumar_campos(campos)


def data_do_campo(registro, rotulo):
    """(timestamp, e_periodo) da data de um campo do resumo, ou None."""
    valor = dict(campos_do_registro(registro)).get(rotulo)
    if not valor or isinstance(valor, list):
        return None
    return fim_das_inscricoes(valor, (registro or {}).get("quando"))


def prazo(registro):
    """Fim das inscricoes: o guardado ou, em resumo antigo, lido do HTML."""
    fim = (registro or {}).get("fim_inscricao")
    if fim and fim[0] and fim[0] < time.time() - 2 * 365 * 86400:
        fim = None                      # v156: resumo antigo guardou data de lei citada (ex.: 2012)
    return tuple(fim) if fim else data_do_campo(registro, "Inscrições")


def _plausivel(quando, agora):
    return agora - 5 * 365 * 86400 < quando < agora + 2 * 365 * 86400


def encerrado(registro, agora=None):
    """O resumo indica inscricoes ja encerradas? Periodo completo: encerrado
    depois do ultimo dia. Data unica (pode ser so o inicio): so depois de 45 dias.
    Datas absurdas (mais de 2 anos no futuro ou 5 no passado) sao ignoradas."""
    agora = agora or time.time()
    # pagina da vaga fora do ar (404/410): a vaga foi encerrada ou removida
    if (registro or {}).get("fora_do_ar") or "Link fora do ar" in ((registro or {}).get("html") or ""):
        return True
    fim = prazo(registro)
    if fim:
        quando, periodo = fim
        if not _plausivel(quando, agora):
            return False
        folga = 86400 if periodo else 45 * 86400
        return quando + folga < agora
    # sem data de inscricao: se a prova ou o resultado final ja passaram, as inscricoes acabaram
    for rotulo in ("Resultado final", "Data da prova"):
        d = data_do_campo(registro, rotulo)
        if d and _plausivel(d[0], agora) and d[0] + 86400 < agora:
            return True
    return False


def resumir_link(item):
    link, titulo = item["link"], item.get("titulo", "")
    try:
        fonte = reunir(link, item.get("_max_pdfs"))
    except Exception as exc:
        print(f"[RESUMO] não consegui abrir {link}: {exc}")
        codigo = getattr(getattr(exc, "response", None), "status_code", None)
        aviso = ""
        if codigo in (404, 410):
            aviso = ("<p><i>Link fora do ar (erro {}): a vaga ou o edital pode ter sido "
                     "encerrado ou removido.</i></p>").format(codigo)
        return {"html": aviso, "quando": time.time(), "versao": VERSAO, "erro": str(exc)[:200],
                "fora_do_ar": codigo in (404, 410)}
    oportunidade = item.get("_tipo_resumo") == "oportunidade"
    if oportunidade:
        campos = extrair_oportunidade(fonte, titulo, item.get("descricao", ""), link)
        basta = pagina_basta_oportunidade(campos)
    else:
        campos = extrair(fonte, titulo, item.get("descricao", ""))
        basta = pagina_basta(campos, fonte, titulo)
    if fonte["pdfs_citados"] and not fonte.get("pdfs_lidos") and not basta:
        ler_pdfs(fonte)          # a pagina nao tinha o essencial: agora le os PDFs
        if fonte["pdf"]:
            campos = (extrair_oportunidade(fonte, titulo, item.get("descricao", ""), link) if oportunidade
                      else extrair(fonte, titulo, item.get("descricao", "")))
    if len((fonte["pagina"] or "") + (fonte["pdf"] or "")) < 150:
        print(f"[RESUMO] página sem texto legível: {cortar(titulo, 70)}")
        return {"html": "", "quando": time.time(), "versao": VERSAO, "erro": "sem texto"}
    print(f"[RESUMO] {len(campos)} campos ({'com PDF' if fonte['pdfs'] else 'só página'}): "
          f"{cortar(titulo, 70)}")
    agora = time.time()
    return {"html": para_html(campos, fonte), "quando": agora, "versao": VERSAO, "en_v1": True, "en_v2": True,
            "op_v": OP_VERSAO if oportunidade else 0,
            "campos": [[r, v] for r, v in campos],
            "pdfs": (fonte.get("pdfs_citados") or fonte.get("pdfs") or [])[:8],
            "inscricao": fonte.get("inscricao") or [],
            "kw": fonte.get("kw") or [],
            "fim_inscricao": fim_das_inscricoes(dict(campos).get("Inscrições"), agora)}
