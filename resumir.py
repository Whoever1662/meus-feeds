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

import hashlib
import html
import io
import json
import re
import time
import unicodedata
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

VERSAO = 4                  # suba quando mudar as regras, para refazer os resumos
RESUMOS_PRIMEIRA_VEZ = 30   # na 1a geracao de um feed, resume so os 30 mais novos;
                            # depois disso, todo item novo e resumido, sem limite
MAX_PDF_BYTES = 25 * 1024 * 1024
MAX_PDF_PAGINAS = 120
MAX_PDFS = 10               # le todos os PDFs da pagina do item (edital primeiro), ate 10
REGRA_VERSAO = 3            # mude para checar de novo todos os itens
EM_PARALELO = 4             # itens resumidos ao mesmo tempo (downloads em paralelo)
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
             "”": '"'}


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
    return re.sub(r"\s+", " ", texto or "").strip()


def cortar(texto, limite):
    texto = limpar(texto)
    return texto if len(texto) <= limite else texto[:limite].rsplit(" ", 1)[0] + "..."


def sem_titulo_de_secao(texto):
    """Tira "2. DOS REQUISITOS:" / "DAS VAGAS:" do comeco da frase."""
    return re.sub(r"^\s*(?:\d+(?:\.\d+)*\s*[.)-]?\s*)?D[AO]S?\s+[A-ZÀ-Ú ]{3,40}:\s*", "", texto or "")


def frase_em_volta(orig, ini, fim, limite=240):
    """A frase (ou linha) que contem o trecho [ini, fim)."""
    esq = max(orig.rfind(".", 0, ini), orig.rfind("\n", 0, ini), orig.rfind(";", 0, ini))
    dir_cands = [p for p in (orig.find(".", fim), orig.find("\n", fim), orig.find(";", fim))
                 if p != -1]
    dir_ = min(dir_cands) if dir_cands else len(orig)
    # evita cortar em "R$ 1.000,00" ou "Nº 1.234": se o ponto e de numero, segue adiante
    while dir_ < len(orig) - 1 and orig[dir_] == "." and orig[dir_ + 1].isdigit():
        prox = [p for p in (orig.find(".", dir_ + 1), orig.find("\n", dir_ + 1)) if p != -1]
        dir_ = min(prox) if prox else len(orig)
    return cortar(sem_titulo_de_secao(orig[esq + 1:dir_]), limite)


# ------------------------------------------------------------- leitura

def _corpo_pagina(sopa):
    for lixo in sopa(["script", "style", "noscript", "nav", "header", "footer", "aside",
                      "form", "button", "svg"]):
        lixo.decompose()
    return (sopa.select_one(".texto-dou") or sopa.select_one(".post-body")
            or sopa.select_one("#content-core") or sopa.select_one("article")
            or sopa.select_one("main") or sopa.body or sopa)


def texto_da_pagina(html_pagina):
    corpo = _corpo_pagina(BeautifulSoup(html_pagina, "html.parser"))
    linhas = [limpar(l) for l in corpo.get_text("\n").split("\n")]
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
        return ("edital" not in rotulo and "abertura" not in rotulo,
                any(k in rotulo for k in ("retific", "resultado", "gabarito", "homolog")))

    vistos, ordem = set(), []
    for url, rotulo in sorted(achados, key=prioridade):
        if url not in vistos:
            vistos.add(url)
            ordem.append(url)
    return ordem[:MAX_PDFS]


def texto_do_pdf(url):
    from pypdf import PdfReader
    _pausa_por_site(url)
    resp = requests.get(url, headers=CABECALHOS, timeout=60, stream=True)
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
    return "\n".join(partes)


_FONTES = {}   # paginas ja abertas nesta execucao (checagem e resumo usam a mesma)
_TRAVA = __import__("threading").Lock()
_ULTIMO = {}


def _pausa_por_site(url, intervalo=0.7):
    """Mesmo com downloads em paralelo, no maximo ~1,5 pedido por segundo ao mesmo site."""
    from urllib.parse import urlsplit
    host = urlsplit(url).netloc.lower()
    with _TRAVA:
        agora = time.time()
        vez = max(agora, _ULTIMO.get(host, 0) + intervalo)
        _ULTIMO[host] = vez
    if vez > agora:
        time.sleep(vez - agora)


def reunir(link, max_pdfs=None):
    """Abre a pagina do item. Devolve o texto dela e a lista de PDFs citados,
    ainda sem ler os PDFs (eles so sao lidos se a pagina nao bastar).
    A mesma pagina nao e baixada duas vezes na mesma execucao."""
    if link in _FONTES:
        return _FONTES[link]
    _pausa_por_site(link)
    resp = requests.get(link, headers=CABECALHOS, timeout=40)
    resp.raise_for_status()
    tipo = (getattr(resp, "headers", None) or {}).get("Content-Type", "")
    if link.lower().split("?")[0].endswith(".pdf") or "pdf" in tipo:
        fonte = {"pagina": "", "pdf": texto_do_pdf(link), "pdfs": [link], "pdfs_citados": [link]}
    else:
        resp.encoding = resp.apparent_encoding or resp.encoding
        pagina = texto_da_pagina(resp.text)
        fonte = {"pagina": pagina, "pdf": "", "pdfs": [],
                 "pdfs_citados": links_de_pdf(resp.text, link, pagina)[:max_pdfs or MAX_PDFS]}
    _FONTES[link] = fonte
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
                            (m.start(), fim)))
        if achados and not preferir:
            break
    if not achados:
        return None, None
    achados.sort()
    _, _, _, valor, pos = achados[0]
    return limpar(valor), pos


def evento(orig, norm, chaves, preferir=None):
    valor, pos = _primeiro_apos(orig, norm, chaves, PERIODO_RE, preferir=preferir)
    if valor:
        valor = re.sub(r"^(?:de|entre|De|Entre)\s+", "", valor)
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
    return " + ".join(partes) if partes else None


def taxa(orig, norm):
    valor, _ = _primeiro_apos(orig, norm, [r"taxa de inscric", r"valor da inscric", r"taxa:"],
                              REAIS_RE, janela=160)
    if valor:
        return valor
    if re.search(r"(nao ha|sem|isento de|gratuit)\w*\s+(cobranca de\s+)?taxa", norm) or \
            "inscricao gratuita" in norm or "inscricoes gratuitas" in norm:
        return "gratuita"
    return None


def vagas(orig, norm, preferir=None):
    achados = list(re.finditer(r"\b(\d{1,4})\s*(?:\([a-z ]+\)\s*)?vagas?\b", norm))
    if achados:
        escolhido = achados[0]
        if preferir:
            for m in achados:
                frase = sem_acento(frase_em_volta(orig, m.start(), m.end(), 400))
                if any(p in frase for p in preferir):
                    escolhido = m
                    break
        return frase_em_volta(orig, escolhido.start(), escolhido.end(), 200)
    m = re.search(r"cadastro de reserva|cadastro reserva", norm)
    return "cadastro de reserva" if m else None


def frase_com(orig, norm, chaves, excluir=(), preferir=None, limite=260):
    """A frase mais relevante que contem alguma chave."""
    melhores = []
    for chave in chaves:
        for m in re.finditer(chave, norm):
            frase = frase_em_volta(orig, m.start(), m.end(), limite)
            fn = sem_acento(frase)
            if len(frase) < 15 or any(e in fn for e in excluir):
                continue
            pontos = (0 if preferir and any(p in fn for p in preferir) else 1,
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
                      r"\bno campus\b", r"\bnos campi\b", r"campus (?:de|do|da)"], limite=200)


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
    escolhido = cabecalhos[0]
    if preferir:
        for c in cabecalhos:
            # a area costuma vir logo antes do cabecalho ("Area: Fisica ... Conteudo:")
            contexto = norm[max(0, c.start() - 250): c.start()]
            if any(p in contexto for p in preferir):
                escolhido = c
                break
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
    """Primeiro paragrafo informativo da pagina (para programas, bolsas, noticias)."""
    tit = sem_acento(titulo)[:40]
    for linha in (pagina or "").split("\n"):
        n = sem_acento(linha)
        if len(linha) < 90 or n.startswith(tit) or any(k in n for k in (
                "cookie", "javascript", "compartilh", "voltar", "menu", "acessibilidade",
                "publicado em", "atualizado em")):
            continue
        return cortar(linha, 300)
    return None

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



def extrair(fonte, titulo, listagem=""):
    """Campos do resumo, na ordem em que aparecem no leitor."""
    orig, norm = preparar((fonte["pagina"] or "") + "\n" + (fonte["pdf"] or ""))
    preferir = ["fisica"] if "fisica" in norm else None
    campos = [
        ("Instituição", instituicao(titulo, orig, listagem)),
        ("Do que se trata", do_que_trata(fonte["pagina"], titulo)),
        ("Cargo e vagas", vagas(orig, norm, preferir)),
        ("Titulação exigida", titulacao(orig, norm, preferir)),
        ("Remuneração", remuneracao(orig, norm, preferir)),
        ("Regime", regime(norm)),
        ("Inscrições", evento(orig, norm, [r"periodo de inscric", r"inscricoes? (?:abertas|"
                                           r"(?:poderao ser|serao) (?:feitas|realizadas))",
                                           r"inscricoes?"])),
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
        ("Temas da prova", temas_prova(orig, norm, preferir)),
        ("Banca", banca(norm)),
    ]
    # Duas ou mais areas de Fisica: um item por area, no lugar dos campos gerais.
    areas = areas_de_fisica(orig, norm) if preferir else []
    if len(areas) >= 2:
        trocar = {"Cargo e vagas", "Titulação exigida", "Temas da prova"}
        campos = [(r, v) for r, v in campos if r not in trocar]
        posicao = next((i for i, (r, _) in enumerate(campos) if r == "Remuneração"), 2)
        campos.insert(posicao, (f"Vagas de Física ({len(areas)} áreas)",
                                [_texto_area(a) for a in areas]))
    return [(r, v) for r, v in campos if v]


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
    ordem = sorted(itens, key=lambda it: it.get("link") not in novos)   # novos primeiro
    nome = cfg.get("nome")
    # 1) decide quem sera resumido agora (na 1a geracao, so os mais novos)
    fila, sem_resumo, ja_na_fila = [], 0, set()
    for it in ordem:
        link = it.get("link")
        if not link or link in cache or link in ja_na_fila or it.get("_sem_resumo"):
            continue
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
    r"[:\-\u2013/] ?fisica\b|\bfisica ?[\-\u2013:/(]|\bphysics\b")


# Usos de "fisica" que nao sao a area de Fisica.
FALSOS_FISICA_RE = re.compile(
    r"\b(?:educacao|ed\.|pessoas?|atividades?|deficiencias?|integridade|aptidao|capacidade|"
    r"estrutura|presenca|forma|geografia|midia|copia|via|avaliacao|condicao|saude|"
    r"terapia|reabilitacao|seguranca|area|planta|localizacao) fisicas?\b")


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
                    cache.pop(it["link"], None)
                else:
                    res["assinatura"] = assinatura_de(it)
                    cache[it["link"]] = res
                    if not res["ok"]:
                        _FONTES.pop(it["link"], None)   # libera memoria
        if falhas == len(faltam) and falhas >= 3:
            # nenhum edital abriu: site fora do ar ou bloqueando. Melhor manter
            # o feed anterior do que publicar um feed vazio ou incompleto.
            raise RuntimeError(f"nenhum dos {falhas} itens abriu")
    mantidos = []
    for it in itens:
        if it.get("_sem_checagem"):
            mantidos.append(it)         # fonte ja filtrada (ex.: edital de FAP)
            continue
        res = cache.get(it["link"])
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
        return {"html": aviso, "quando": time.time(), "versao": VERSAO, "erro": str(exc)[:200]}
    campos = extrair(fonte, titulo, item.get("descricao", ""))
    if fonte["pdfs_citados"] and not fonte.get("pdfs_lidos") and not pagina_basta(campos, fonte, titulo):
        ler_pdfs(fonte)          # a pagina nao tinha o essencial: agora le os PDFs
        if fonte["pdf"]:
            campos = extrair(fonte, titulo, item.get("descricao", ""))
    if len((fonte["pagina"] or "") + (fonte["pdf"] or "")) < 150:
        print(f"[RESUMO] página sem texto legível: {cortar(titulo, 70)}")
        return {"html": "", "quando": time.time(), "versao": VERSAO, "erro": "sem texto"}
    print(f"[RESUMO] {len(campos)} campos ({'com PDF' if fonte['pdfs'] else 'só página'}): "
          f"{cortar(titulo, 70)}")
    return {"html": para_html(campos, fonte), "quando": time.time(), "versao": VERSAO}
