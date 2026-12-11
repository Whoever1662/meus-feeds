"""Temas que mais caem nos concursos de Fisica.

A cada atualizacao, pega alguns editais de Fisica do site que ainda nao foram
lidos, baixa os PDFs do edital por inteiro, acha o programa (conteudo
programatico, relacao de pontos) da vaga de Fisica e classifica cada ponto em
assuntos fixos (Lagrangiana, eletrostatica, postulados da MQ, bandas...).
O resultado fica guardado no estado (por 2 anos), entao a contagem vai
crescendo mesmo depois que o edital sai do site. A pagina docs/temas.html mostra
quais assuntos aparecem em mais editais.
"""
import datetime
import re
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urljoin, urlparse

import resumir

VERSAO = 3              # suba para reler todos os editais com regras novas
POR_RODADA = 20         # editais do site lidos (PDF inteiro) por atualizacao
GUARDAR_DIAS = 730      # quanto tempo cada edital lido conta na estatistica
REPETIR_VAZIO_DIAS = 20  # edital sem programa achado: tenta de novo depois disso
POR_RODADA_PCI = 30     # concursos do PCI lidos (PDF inteiro) por atualizacao
SIMULTANEOS = 4         # concursos lidos ao mesmo tempo (o intervalo por site continua valendo)
# As paginas do PCI sao as do seu feed de concursos de Fisica (feeds.yml), com as
# mesmas regras dele: sem prefeituras, municipios, consorcios e sem os que so
# tem Educacao Fisica. Entram tambem os ja encerrados (o programa continua valendo
# para a estatistica). O programa so conta se estiver numa secao de Fisica.

# (grande area, assunto, termos sem acento). Um ponto pode cair em mais de um assunto.
# Os marcados com "cls" so contam se o ponto NAO for de quantica, e os "qt" so se for.
ASSUNTOS = [
    ("Mecânica", "Cinemática e leis de Newton", r"cinematica|leis de newton|dinamica da particula|atrito|"
     r"movimento retilineo|movimento circular|lancamento|referenciais nao inerciais|forcas? (?:de|e) movimento"),
    ("Mecânica", "Trabalho, energia e conservação", r"trabalho e energia|energia mecanica|conservacao da energia|"
     r"teorema do trabalho|energia potencial|energia cinetica|potencia mecanica"),
    ("Mecânica", "Momento linear, colisões e sistemas de partículas", r"momento linear|quantidade de movimento|colis|"
     r"impulso|sistemas? de particulas|centro de massa"),
    ("Mecânica", "Rotação e corpo rígido", r"corpo rigido|rotac|momento de inercia|torque|tensor de inercia|"
     r"cls:momento angular|giroscop|piao"),
    ("Mecânica", "Gravitação e forças centrais", r"gravita|kepler|forcas? centra|problema de dois corpos|orbita"),
    ("Mecânica", "Oscilações", r"cls:oscila|pendulo|movimento harmonico simples|\bmhs\b|pequenas oscilacoes|"
     r"modos normais|oscilacoes acopladas|amortecid|forcad"),
    ("Mecânica", "Mecânica lagrangiana e hamiltoniana", r"lagrang|hamiltonian[ao] (?:classic|da mecanica)|"
     r"formulacao hamiltoniana|principio variacional|euler-lagrange|transformacoes canonicas|colchetes? de poisson|"
     r"hamilton-jacobi|vinculos|coordenadas generalizadas|principio de hamilton|minima acao"),
    ("Mecânica", "Fluidos", r"fluido|hidrostatic|hidrodinamic|bernoulli|empuxo|arquimedes|viscosidade"),
    ("Mecânica", "Relatividade", r"relatividade|transformac(?:ao|oes) de lorentz|quadrivetor|dilatacao do tempo|"
     r"contracao do comprimento|espaco-tempo|cinematica relativistica|dinamica relativistica"),
    ("Eletromagnetismo", "Eletrostática", r"eletrostatic|lei de coulomb|campo eletrico|lei de gauss|"
     r"potencial eletrico|capacit|dieletric|equacao de (?:laplace|poisson)|metodo das imagens|multipol"),
    ("Eletromagnetismo", "Circuitos e corrente elétrica", r"circuito|corrente eletrica|resistor|resistencia eletrica|"
     r"lei de ohm|kirchhoff|\brlc\b|\brc\b|corrente alternada|forca eletromotriz"),
    ("Eletromagnetismo", "Magnetostática", r"magnetostatic|campo magnetico|lei de ampere|biot.savart|"
     r"forca de lorentz|potencial vetor|dipolo magnetico"),
    ("Eletromagnetismo", "Indução e equações de Maxwell", r"inducao|lei de faraday|lei de lenz|indutanc|"
     r"equacoes de maxwell|corrente de deslocamento"),
    ("Eletromagnetismo", "Ondas eletromagnéticas e radiação", r"ondas eletromagneticas|radiacao eletromagnetica|"
     r"vetor de poynting|guias? de onda|radiacao de dipolo|potenciais retardados|radiacao de cargas|"
     r"propagacao de ondas em meios|formula de larmor"),
    ("Eletromagnetismo", "Campos em meios materiais", r"meios materiais|materia (?:magnetizada|polarizada)|"
     r"magnetizacao|polarizacao eletrica|diamagnet|paramagnet|histerese|susceptibilidade"),
    ("Ondas e Ótica", "Ondas mecânicas e som", r"ondas mecanicas|ondas em cordas|ondas sonoras|\bsom\b|acustic|"
     r"efeito doppler|ondas estacionarias|equacao de onda|batimento"),
    ("Ondas e Ótica", "Ótica geométrica", r"otica geometrica|optica geometrica|reflexao|refracao|lentes|espelhos|"
     r"instrumentos oticos"),
    ("Ondas e Ótica", "Ótica física", r"interferencia|difracao(?! de raios)|polarizacao da luz|otica fisica|"
     r"optica fisica|coerencia|redes de difracao|fenda dupla"),
    ("Termodinâmica e Estatística", "Leis da termodinâmica", r"termodinamica|primeira lei|segunda lei|terceira lei|"
     r"entropia|maquinas? termicas?|carnot|potenciais termodinamicos|energia livre|entalpia|relacoes de maxwell|"
     r"transicoes de fase"),
    ("Termodinâmica e Estatística", "Calor, temperatura e gases", r"\bcalor\b(?!\s+especifico\s+(?:de|dos)\s+solidos)|(?<!baixas )temperatura|dilatacao termica|"
     r"calorimetria|gases? ideais?|gas ideal|teoria cinetica|equacao de estado|van der waals|conducao termica"),
    ("Termodinâmica e Estatística", "Mecânica estatística", r"mecanica estatistica|ensembles?|funcao de particao|"
     r"microcanonic|canonic|distribuicao de (?:boltzmann|maxwell)|fermi-dirac|bose-einstein|"
     r"estatisticas? quanticas?|equiparticao|gas de (?:fermi|bose)|condensacao de bose"),
    ("Mecânica Quântica", "Fundamentos e postulados", r"postulados|mecanica quantica|equacao de schrodinger|"
     r"funcao de onda|principio da incerteza|operadores|notacao de dirac|observaveis|espaco de hilbert|"
     r"evolucao temporal|representacao de (?:schrodinger|heisenberg)|estados quanticos"),
    ("Mecânica Quântica", "Problemas 1D e oscilador quântico", r"pocos? de potencial|barreira de potencial|"
     r"tunelamento|degrau de potencial|qt:oscilador harmonico|particula livre|potenciais unidimensionais|"
     r"problemas unidimensionais|uma dimensao"),
    ("Mecânica Quântica", "Momento angular, spin e átomo de hidrogênio", r"qt:momento angular|(?<!ondas de )\bspin\b|"
     r"atomo de hidrogenio|harmonicos esfericos|adicao de momentos?|potencial central|stern-gerlach|"
     r"estrutura fina"),
    ("Mecânica Quântica", "Métodos aproximados", r"teoria de perturbac|perturbac|metodo variacional|\bwkb\b|"
     r"regra de ouro|aproximac"),
    ("Mecânica Quântica", "Partículas idênticas e espalhamento", r"particulas identicas|principio de exclusao|"
     r"pauli|espalhamento quantico|teoria de espalhamento|secao de choque|aproximacao de born"),
    ("Física Moderna", "Origens da física quântica", r"efeito fotoeletrico|corpo negro|compton|modelo de bohr|"
     r"de broglie|dualidade|(?<!difracao de )raios x|modelos atomicos|espectros atomicos|fisica moderna"),
    ("Física Moderna", "Física nuclear e de partículas", r"nuclear|nucleo atomico|radioatividade|decaimento|fissao|"
     r"fusao|particulas elementares|modelo padrao"),
    ("Física do Estado Sólido", "Estrutura cristalina e difração", r"redes? cristalina|estrutura cristalina|"
     r"redes? reciproca|difracao de raios|bravais|zonas? de brillouin|cristalografi|simetria cristalina"),
    ("Física do Estado Sólido", "Fônons e propriedades térmicas de sólidos", r"fonon|vibracoes da rede|"
     r"vibracoes cristalinas|calor especifico (?:de|dos) solidos|debye|modelo de einstein|condutividade termica"),
    ("Física do Estado Sólido", "Elétrons em sólidos e bandas", r"eletrons? livres|gas de eletrons|bandas? de energia|"
     r"teoria de bandas|bloch|semicondutor|metais|isolantes|massa efetiva|superficie de fermi|"
     r"aproximacao (?:de|do) eletron|ligacao forte|tight.binding"),
    ("Física do Estado Sólido", "Magnetismo em sólidos", r"ferromagnet|antiferromagnet|ferrimagnet|ondas de spin|"
     r"magnons?|interacao de troca|modelo de heisenberg|ressonancia (?:magnetica|ferromagnetica|paramagnetica)|"
     r"dominios magneticos|anisotropia magnetica"),
    ("Física do Estado Sólido", "Supercondutividade", r"supercondu"),
    ("Física do Estado Sólido", "Transporte, efeito Hall e dielétricos", r"efeito hall|condutividade eletrica|"
     r"transporte eletronico|magnetorresist|propriedades oticas dos solidos|propriedades dieletricas|plasmons?"),
    ("Física do Estado Sólido", "Técnicas experimentais", r"tecnicas? experimenta|criogeni|baixas temperaturas|"
     r"vacuo|instrumentacao|espectroscopi|caracterizacao|microscopi|magnetometri|medidas? (?:eletricas|magneticas)|"
     r"analise de dados|incertezas?|tratamento de dados"),
    ("Matemática para Física", "Métodos matemáticos", r"calculo vetorial|equacoes diferenciais|series de fourier|"
     r"transformadas? (?:de fourier|de laplace)|funcoes especiais|algebra linear|tensor|numeros complexos|"
     r"metodos matematicos|funcoes de green|variaveis complexas"),
    ("Ensino", "Ensino de Física e didática", r"ensino de fisica|didatica|aprendizagem|curriculo|\bbncc\b|"
     r"experimentacao no ensino|historia da fisica|historia e filosofia|ensino de ciencias|avaliacao da aprendizagem"),
]
_QUANTICO = re.compile(r"quantic|schrodinger|operador|\bspin\b|autovalor|hilbert|harmonicos esfericos|"
                       r"atomo de hidrogenio|dirac")

ANCORA = re.compile(
    r"conteudos? programaticos?|programas? (?:da|das|de|para a|para as) provas?|programa\s*:|"
    r"relacao (?:dos|de) pontos|lista de pontos|pontos? (?:para|da|das|de|do) (?:a |o )?(?:provas?|concurso|sorteio)|"
    r"temas? (?:para|da|das|de) (?:a )?provas?|ementas?\s*:|pontos? da prova (?:escrita|didatica)|"
    r"conhecimentos especificos|objetos? de avaliacao|relacao de temas|temas\s*:|"
    r"conteudos? (?:para|da|das|de) (?:a |as )?provas?|(?:^|\n)\s*programa\s*(?:\n|$)")
PARADA = re.compile(r"\n\s*(?:area|subarea|setor de estudo|setor|campo de conhecimento|disciplina|anexo\s+[ivx]+|"
                    r"bibliografia|referencias|sugestoes? bibliografic|cargo\s*:|perfil\s*:|lingua portuguesa|"
                    r"conhecimentos (?:gerais|pedagogicos|basicos)|legislacao|raciocinio logico|informatica|"
                    r"professor (?:de|da|do|educacao|pe[bi])|conhecimentos especificos)\b")
ITEM = re.compile(r"(?:^|\n|\s)(?:ponto\s+)?(\d{1,2})\s*[\.\)\-–:]\s+")


def _regex_assunto(padrao):
    """Separa os termos comuns dos 'cls:' (so fora de quantica) e 'qt:' (so em quantica)."""
    comum, cls, qt = [], [], []
    for parte in padrao.split("|"):
        (cls if parte.startswith("cls:") else qt if parte.startswith("qt:") else comum).append(
            parte.split(":", 1)[-1] if parte.startswith(("cls:", "qt:")) else parte)
    comp = lambda xs: re.compile("|".join(xs)) if xs else None   # noqa: E731
    return comp(comum), comp(cls), comp(qt)


_ASSUNTOS_RE = [(area, nome, *_regex_assunto(p)) for area, nome, p in ASSUNTOS]


def assuntos_do_ponto(ponto_norm):
    """Assuntos (area, nome) de um ponto do programa (texto sem acento, minusculo)."""
    quantico = bool(_QUANTICO.search(ponto_norm))
    achados = []
    for area, nome, comum, cls, qt in _ASSUNTOS_RE:
        if (comum and comum.search(ponto_norm)) or (cls and not quantico and cls.search(ponto_norm)) \
                or (qt and quantico and qt.search(ponto_norm)):
            achados.append((area, nome))
    return achados


# frase de regra da prova, nao assunto ("A Prova Didatica tera duracao de 50 minutos...")
_REGRA = re.compile(r"\b(?:minutos?|duracao|tolerancia|candidat|sorteio|sortead|banca|comissao|examinador|"
                    r"sera|serao|devera|deverao|horas?|pontuacao|nota|notas|peso|recurso|inscric|"
                    r"eliminatori|classificatori|apresentacao|realizad|aplicad|criterio|avaliad|"
                    r"prova (?:escrita|didatica|pratica|oral|de titulos))\b")


def ponto_valido(ponto):
    return not _REGRA.search(resumir.sem_acento(ponto).lower())


def _pontos(trecho):
    """Divide um programa em pontos ("1. Leis de Newton 2. Energia...")."""
    partes = ITEM.split("\n" + trecho)
    pontos = []
    if len(partes) >= 5:                         # lista numerada
        for i in range(2, len(partes), 2):
            pontos.append(partes[i])
    else:                                        # sem numeracao: por linha, ";" ou fim de frase
        pontos = re.split(r"\n|;|\.\s+(?=[A-ZÁÉÍÓÚÂÊÔÃÕÇ])", trecho)
    limpos = []
    for p in pontos:
        p = re.sub(r"\s+", " ", p).strip(" .;:-–")
        if 4 <= len(p) <= 400 and not p.isdigit() and ponto_valido(p):
            limpos.append(p[:220])
    return limpos[:40]


_DISCIPLINA_RE = re.compile(r"\b(fisica|quimica|biologia|matematica|ciencias|geografia|historia|"
                            r"portugues|ingles|espanhol|artes|filosofia|sociologia|engenharia|informatica|"
                            r"computacao|astronomia|pedagogia|letras)\b")


def _secao_de_fisica(norm, inicio, janela):
    """O programa e de Fisica? A disciplina citada por ultimo antes dele (ate 1500
    caracteres) tem de ser Fisica, ou ele mesmo comecar dizendo Fisica."""
    if re.search(r"\bfisica\b", janela[:200]):
        return True
    citadas = _DISCIPLINA_RE.findall(norm[max(0, inicio - 1500):inicio])
    return bool(citadas) and citadas[-1] == "fisica"


def programa_de_fisica(texto):
    """Acha o programa da vaga de Fisica no texto do edital. Devolve a lista de
    pontos (texto original) ou [] se nao achar com seguranca."""
    orig, norm = resumir.preparar(texto)
    norm_f = resumir.FALSOS_FISICA_RE.sub(lambda m: " " * len(m.group(0)), norm)
    melhor, melhor_nota = [], 0
    for m in ANCORA.finditer(norm_f):
        ini = m.end()
        fim_max = min(len(norm_f), ini + 9000)
        # o programa termina no proximo "Area:/Setor:/Bibliografia"; um cabecalho logo
        # depois da ancora (ex.: "Setor de estudo: Fisica...") faz parte dele
        fim, pos = fim_max, ini
        while True:
            parada = PARADA.search(norm_f, pos, fim_max)
            if not parada:
                break
            if len(norm_f[ini:parada.start()].strip()) >= 40:
                fim = parada.start()
                break
            pos = parada.end()
        janela = norm_f[ini:fim]
        assuntos = {a for linha in re.split(r"\n|;|\.\s", janela) for a in assuntos_do_ponto(linha)}
        if not _secao_de_fisica(norm_f, m.start(), janela):
            continue
        nota = len(assuntos)
        if len(assuntos) >= 3 and nota > melhor_nota:
            melhor, melhor_nota = _pontos(orig[ini:fim]), nota
    return melhor


def _universidade(titulo):
    t = resumir.sem_acento(titulo).lower()
    if re.search(r"\bif[a-z]{0,6}\b|instituto federal|seduc|secretaria|educacao basica|ebtt|cefet|colegio", t):
        return "IFs e redes estaduais"
    return "Universidades"


_RUIM_PDF = re.compile(r"resultado|gabarito|homolog|recurso|convocac|classifica|inscritos|deferid|"
                       r"isencao|cronograma|requerimento|formulario|declaracao|procuracao|atestado|laudo|"
                       r"barema|ficha|modelo de|termo de")
_BOM_PDF = re.compile(r"anexo|conteudo|programa|ponto|tema|ementa|bibliografia|edital|abertura|retifica")
_OUTRA_AREA = re.compile(r"quimica|biologia|matematica|historia|geografia|letras|portugues|ingles|pedagogia|"
                         r"direito|enfermagem|medicina|odontologia|farmacia|administracao|contabe|economia|"
                         r"computacao|informatica|engenharia|agronomia|veterinaria|zootecnia|artes|musica|"
                         r"filosofia|sociologia|psicologia|nutricao|educacao fisica")
# link de download que nao termina em .pdf (Drive, SIGRH "download?id=", Liferay...)
_DOWNLOAD = re.compile(r"download|arquivo|documento|/file/|drive\.google|attachment|/files/|getfile")
SUBPAGINAS = 3          # paginas de anexos/documentos do site oficial abertas por concurso
PDFS_MAXIMO = 16        # PDFs lidos por concurso, somando pagina, site oficial e subpaginas


def _nota_pdf(rotulo):
    """Ordem de leitura: o PDF de Fisica primeiro (concurso com um PDF por area),
    depois anexos de programa, depois o resto; resultado/formulario e outra area por ultimo."""
    rotulo = re.sub(r"[-_+./]|%20", " ", rotulo)        # "educacao-fisica.pdf" -> "educacao fisica pdf"
    r = rotulo.replace("educacao fisica", "educacao_fisica")
    if re.search(r"\bfisica\b", r):
        return 0
    if _RUIM_PDF.search(r):
        return 4
    if _OUTRA_AREA.search(rotulo):
        return 3
    if re.search(r"conteudo|programa|ponto|tema|ementa|bibliografia", r):
        return 1                  # o anexo do programa vem antes do edital de abertura
    return 1.5 if _BOM_PDF.search(r) else 2


def _ordenar_pdfs(urls_rotulos):
    vistos, saida = set(), []
    for url, rot in sorted(urls_rotulos, key=lambda x: _nota_pdf(x[1])):
        if url not in vistos:
            vistos.add(url)
            saida.append(url)
    return saida


_SITE_OFICIAL = re.compile(
    r"edital|concurso|selec|site oficial|pagina do|anexo|progep|prograd|progepe|cev|comperve|copeve|ccv|covest|"
    r"fundatec|cebraspe|fgv|vunesp|ibfc|idecan|\.edu\.br|\.gov\.br|\.edu/")
_REDES = re.compile(r"facebook|instagram|twitter|whatsapp|telegram|youtube|linkedin|google\.com/(?!drive)|"
                    r"apostila|cursinho|curso preparatorio|questoes de concurso|simulado")
_SUBPAGINA = re.compile(r"anexo|programa|conteudo|ponto|tema|documento|arquivo|edital|publica|"
                        r"física|fisica|area|setor")


def _pdfs_e_sites(link):
    """Abre a pagina do concurso. Devolve (texto, [PDFs ordenados], [sites oficiais],
    [subpaginas do mesmo site com cara de anexos/documentos])."""
    from bs4 import BeautifulSoup
    resumir._pausa_por_site(link)
    resp = resumir.baixar(link, headers=resumir.CABECALHOS, timeout=40)
    resp.raise_for_status()
    if link.lower().split("?")[0].endswith(".pdf") or "pdf" in resp.headers.get("Content-Type", "").lower():
        return "", [link], [], []
    resp.encoding = resp.apparent_encoding or resp.encoding
    sopa = BeautifulSoup(resp.text, "html.parser")
    pdfs, sites, subs, host = [], [], [], urlparse(link).netloc
    for a in sopa.find_all("a", href=True):
        href = a["href"]
        if href.startswith(("#", "mailto:", "javascript", "tel:")):
            continue
        url = urljoin(link, href).split("#")[0]
        rot = resumir.sem_acento(a.get_text(" ") + " " + (a.get("title") or "") + " " + href).lower()
        if _REDES.search(rot):
            continue
        mesmo_site = urlparse(url).netloc in ("", host)
        if ".pdf" in url.lower() or (_DOWNLOAD.search(href.lower()) and _BOM_PDF.search(rot)):
            pdfs.append((url, rot))
        elif not mesmo_site and _SITE_OFICIAL.search(rot):
            sites.append(url)
        elif mesmo_site and "pciconcursos" not in host and url.rstrip("/") != link.rstrip("/") \
                and _SUBPAGINA.search(rot) and not _RUIM_PDF.search(rot):
            subs.append((url, rot))
    texto = resumir.texto_da_pagina(resp.text)
    return texto, _ordenar_pdfs(pdfs), list(dict.fromkeys(sites))[:2], _ordenar_pdfs(subs)[:SUBPAGINAS]


def ler_programa(link, pdfs_extra=()):
    """Procura o programa de Fisica do concurso, que muitas vezes esta num PDF
    separado do edital: (1) PDFs da pagina (o de Fisica e os anexos primeiro);
    (2) o texto da pagina; (3) o site oficial citado e seus PDFs; (4) as
    subpaginas de anexos/documentos desse site (e da propria pagina).
    Devolve (pontos, fonte, motivo)."""
    try:
        texto, pdfs, sites, subs = _pdfs_e_sites(link)
    except Exception as exc:
        return [], "", f"página não abriu ({str(exc)[:50]})"
    tentados, lidos, sem_texto, nao_pdf = set(), 0, 0, []

    def tentar(urls):
        nonlocal lidos, sem_texto
        for url in urls:
            if url in tentados or len(tentados) >= PDFS_MAXIMO:
                continue
            tentados.add(url)
            try:
                conteudo = resumir.texto_do_pdf(url)
            except Exception:
                if ".pdf" not in url.lower():
                    nao_pdf.append(url)    # era uma pagina, nao um PDF: visita depois
                continue
            lidos += 1
            if len(conteudo.strip()) < 200:
                sem_texto += 1             # PDF escaneado (imagem): nao da para ler
                continue
            pontos = programa_de_fisica(conteudo)
            if pontos:
                return pontos, url
        return [], ""

    pontos, fonte = tentar(list(dict.fromkeys(pdfs + list(pdfs_extra))))
    if not pontos and texto:
        pontos = programa_de_fisica(texto)
        fonte = link if pontos else ""
    # paginas a visitar: site oficial e subpaginas de anexos (as do site oficial tambem)
    fila, visitadas = list(sites) + nao_pdf + subs, {link}
    while not pontos and fila and len(visitadas) <= 1 + 2 + 2 * SUBPAGINAS:
        pagina = fila.pop(0)
        if pagina in visitadas:
            continue
        visitadas.add(pagina)
        try:
            texto_p, pdfs_p, _, subs_p = _pdfs_e_sites(pagina)
        except Exception:
            continue
        pontos, fonte = tentar(pdfs_p)
        fila.extend(u for u in nao_pdf if u not in fila and u not in visitadas)
        if not pontos and texto_p:
            pontos = programa_de_fisica(texto_p)
            fonte = pagina if pontos else ""
        if pagina in sites:                       # do site oficial, desce um nivel
            fila.extend(subs_p)
    if pontos:
        return pontos, fonte, "ok"
    if not tentados and len(visitadas) == 1:
        if "pciconcursos" in link:
            return [], "", "o PCI só mostra os arquivos do edital num navegador; edital lido pelas páginas oficiais"
        return [], "", "sem PDF do edital na página"
    if lidos and sem_texto == lidos:
        return [], "", f"{lidos} PDF(s) escaneado(s), sem texto"
    return [], "", (f"{lidos} PDF(s) e {len(visitadas)} página(s) lidos, sem programa de Física "
                    "(programa ainda não publicado ou só prova de títulos)")


def _guardar(guardados, link, titulo, guid, pontos, fonte, agora, motivo=""):
    assuntos = sorted({a for p in pontos for a in assuntos_do_ponto(resumir.sem_acento(p).lower())})
    guardados[link] = {"titulo": titulo, "link": link, "guid": guid, "quando": agora, "versao": VERSAO,
                       "pontos": pontos, "assuntos": [list(a) for a in assuntos], "fonte": fonte,
                       "grupo": _universidade(titulo), "motivo": motivo}
    return len(assuntos)


def _pendente(guardados, link, agora):
    ja = guardados.get(link)
    return not (ja and ja.get("versao") == VERSAO
                and (ja.get("pontos") or agora - ja["quando"] < REPETIR_VAZIO_DIAS * 86400))


def _ler_varios(tarefas, guardados, rotulo, log):
    """tarefas = [(link, titulo, guid, pdfs_extra, temas_da_pagina)]; le em paralelo."""
    agora = time.time()

    def um(t):
        link, titulo, guid, extra, temas_pagina = t
        pontos, fonte, motivo = ler_programa(link, extra)
        if not pontos and temas_pagina:
            # o campo "Temas da prova" do resumo so vale se for mesmo uma lista de assuntos de Fisica
            lista = [p.strip(" .") for p in re.split(r";|\n", temas_pagina) if len(p.strip()) > 3]
            lista = [p for p in lista if ponto_valido(p)][:40]
            if len({a for p in lista for a in assuntos_do_ponto(resumir.sem_acento(p).lower())}) >= 3:
                pontos, fonte, motivo = lista, "resumo da página", "ok (resumo)"
        n = _guardar(guardados, link, titulo, guid, pontos, fonte, agora, motivo)
        log(f"[TEMAS] {titulo[:60]}: {len(pontos)} pontos, {n} assuntos" + ("" if pontos else f" ({motivo})"))
        return bool(n)

    with ThreadPoolExecutor(SIMULTANEOS) as ex:
        achados = sum(ex.map(um, tarefas))
    if tarefas:
        log(f"[TEMAS] {rotulo}: {len(tarefas)} lidos nesta rodada, {achados} com programa de Física")


def coletar(entradas, estado, log=print):
    """Le (PDF inteiro) ate POR_RODADA editais de Fisica do site ainda nao lidos."""
    guardados = estado.setdefault("_temas", {})
    agora = time.time()
    for k in [k for k, v in guardados.items() if agora - v.get("quando", 0) > GUARDAR_DIAS * 86400]:
        del guardados[k]
    candidatos = []
    for e in entradas:
        if e["aba"] not in ("concursos", "acompanhando"):
            continue
        if not (e["etiqueta"] == "Física" or any("Física" in m for m in e.get("motivos") or [])):
            continue
        if len(e["titulo"]) < 15:          # titulo de menu ("notícias"), nao de edital
            continue
        if _pendente(guardados, e["link"], agora):
            candidatos.append(e)
    tarefas = []
    for e in sorted(candidatos, key=lambda e: -e["pontos"])[:POR_RODADA]:
        reg = e.get("registro") or {}
        extra = reg.get("pdfs") or re.findall(r'href="([^"]+)">\[PDF', reg.get("html") or "")
        temas_pagina = dict(resumir.campos_do_registro(reg)).get("Temas da prova")
        tarefas.append((e["link"], e["titulo"], e["guid"], extra,
                        temas_pagina if isinstance(temas_pagina, str) else ""))
    _ler_varios(tarefas, guardados, "site", log)


def concursos_do_pci(fontes, extrair, log=print):
    """Todos os concursos das paginas do PCI do seu feed que passam nas regras
    dele: [(link, titulo)]. fontes = [(url, cfg do feed)]; extrair = extrair_itens."""
    achados = {}
    for url, cfg in fontes:
        try:
            resumir._pausa_por_site(url)
            resp = resumir.baixar(url, headers=resumir.CABECALHOS, timeout=40)
            resp.raise_for_status()
            resp.encoding = resp.apparent_encoding or resp.encoding
            itens = extrair(resp.text, cfg)
        except Exception as exc:
            log(f"[TEMAS] PCI {url}: {str(exc)[:80]}")
            continue
        for it in itens:
            if it["link"] not in achados:
                achados[it["link"]] = it["titulo"]
    return list(achados.items())


POR_RODADA_OFICIAIS = 25   # concursos das paginas oficiais lidos por atualizacao
# alem das paginas oficiais do feeds.yml: portal onde a UFC publica os editais (FCPC)
OFICIAIS_EXTRA = [("https://centraldeconcursos.fcpc.ufc.br/", "UFC")]
_DOCENTE = re.compile(r"professor|docente|magisterio|ebtt|ensino basico|fisica|edital")
_NAO_CONCURSO = re.compile(r"resultado|homolog|gabarito|convoca|recurso|isencao|nomeac|posse|"
                           r"heteroident|aferic|discente|estudant|vestibular|monitoria|tecnico-administ")


def concursos_oficiais(fontes, log=print):
    """[(link, titulo)] das paginas oficiais: os concursos docentes listados em cada
    pagina (ou a propria pagina, se for a de um concurso que voce acompanha)."""
    from bs4 import BeautifulSoup
    achados = {}
    for url, rotulo, propria in fontes:
        if propria:                                   # pagina de UM concurso (acompanhando)
            achados.setdefault(url, rotulo)
            continue
        try:
            resumir._pausa_por_site(url)
            resp = resumir.baixar(url, headers=resumir.CABECALHOS, timeout=40)
            resp.raise_for_status()
        except Exception as exc:
            log(f"[TEMAS] {rotulo} {url}: {str(exc)[:80]}")
            continue
        resp.encoding = resp.apparent_encoding or resp.encoding
        for a in BeautifulSoup(resp.text, "html.parser").find_all("a", href=True):
            texto = re.sub(r"\s+", " ", a.get_text(" ")).strip()
            alvo = resumir.sem_acento(texto + " " + a["href"]).lower()
            if a["href"].startswith(("#", "mailto:", "javascript")) or len(texto) < 8:
                continue
            if _DOCENTE.search(alvo) and not _NAO_CONCURSO.search(alvo):
                link = urljoin(url, a["href"]).split("#")[0]
                achados.setdefault(link, f"{rotulo}: {texto[:150]}")
    return list(achados.items())


def coletar_oficiais(estado, fontes, log=print):
    """Le os editais (PDF inteiro, anexos, subpaginas) dos concursos docentes das paginas oficiais."""
    guardados = estado.setdefault("_temas", {})
    agora = time.time()
    lista = concursos_oficiais(list(fontes) + [(u, r, False) for u, r in OFICIAIS_EXTRA], log)
    pendentes = [(l, t) for l, t in lista if _pendente(guardados, l, agora)]
    _ler_varios([(l, t, None, (), "") for l, t in pendentes[:POR_RODADA_OFICIAIS]], guardados, "páginas oficiais", log)
    if lista:
        log(f"[TEMAS] páginas oficiais: {len(lista)} links de concursos docentes, "
            f"{max(0, len(pendentes) - POR_RODADA_OFICIAIS)} ainda na fila")


def temas_do_link(estado, link):
    """Para a ficha e o card: o que foi extraido do edital deste item (ou None)."""
    v = (estado.get("_temas") or {}).get(link)
    return v if v and v.get("assuntos") else None


def coletar_pci(estado, fontes, extrair, log=print):
    """Le os editais (PDF inteiro) de ate POR_RODADA_PCI concursos do PCI ainda nao lidos."""
    guardados = estado.setdefault("_temas", {})
    agora = time.time()
    lista = concursos_do_pci(fontes, extrair, log)
    pendentes = [(l, t) for l, t in lista if _pendente(guardados, l, agora)]
    _ler_varios([(l, t, None, (), "") for l, t in pendentes[:POR_RODADA_PCI]], guardados, "PCI", log)
    if lista:
        log(f"[TEMAS] PCI: {len(lista)} concursos nas páginas de Física, "
            f"{max(0, len(pendentes) - POR_RODADA_PCI)} ainda na fila")


# ---------------------------------------------------------------- pagina

def pagina(estado, paginas_mod, contagem, atualizado):
    """HTML de docs/temas.html."""
    esc = paginas_mod.esc
    editais, fontes_vistas = [], set()
    for v in estado.get("_temas", {}).values():
        # o mesmo PDF achado por dois caminhos (pagina do CCV e portal da FCPC) conta uma vez
        chave = v.get("fonte") if v.get("fonte", "").startswith("http") else v["link"]
        if v.get("assuntos") and chave not in fontes_vistas:
            fontes_vistas.add(chave)
            editais.append(v)
    grupos = ["Todos", "Universidades", "IFs e redes estaduais"]
    blocos = []
    for g in grupos:
        lista = editais if g == "Todos" else [v for v in editais if v.get("grupo") == g]
        n = len(lista)
        conta = {}
        for v in lista:
            for area, nome in v["assuntos"]:
                conta.setdefault((area, nome), []).append(v)
        ordem_areas = []
        for area, _, _ in ASSUNTOS:
            if area not in ordem_areas:
                ordem_areas.append(area)
        partes = []
        if not n:
            partes.append("<p class='vazio'>Ainda não há editais com programa lido neste grupo. "
                          "O sistema lê até 8 editais de Física por atualização; volte em alguns dias.</p>")
        else:
            topo = sorted(conta.items(), key=lambda kv: -len(kv[1]))[:10]
            partes.append("<div class='secao'><h2>Os 10 assuntos que mais caem</h2><ol class='top-temas'>" + "".join(
                f"<li><span class='barra'><span style='width:{100 * len(vs) / n:.0f}%'></span></span>"
                f"<b>{esc(nome)}</b> <span class='pts'>{len(vs)} de {n} editais · {100 * len(vs) / n:.0f}%</span></li>"
                for (area, nome), vs in topo) + "</ol></div>")
            for area in ordem_areas:
                itens = sorted(((nome, vs) for (a, nome), vs in conta.items() if a == area), key=lambda x: -len(x[1]))
                if not itens:
                    continue
                linhas = []
                for nome, vs in itens:
                    exemplos = []
                    for v in vs[:6]:
                        ponto = next((p for p in v["pontos"]
                                      if (area, nome) in assuntos_do_ponto(resumir.sem_acento(p).lower())), "")
                        alvo = (f"href='e/{v['guid']}.html'" if v.get("guid")
                                else f"href='{esc(v['link'])}' target='_blank' rel='noopener'")
                        exemplos.append(f"<li><a {alvo}>{esc(v['titulo'][:90])}</a>"
                                        + (f"<br><span class='pts'>“{esc(ponto[:160])}”</span>" if ponto else "")
                                        + "</li>")
                    linhas.append(
                        f"<details class='tema'><summary><span class='barra'><span style='width:{100 * len(vs) / n:.0f}%'>"
                        f"</span></span><b>{esc(nome)}</b> <span class='pts'>{len(vs)} de {n} · "
                        f"{100 * len(vs) / n:.0f}%</span></summary><ul>{''.join(exemplos)}</ul></details>")
                partes.append(f"<div class='secao'><h2>{esc(area)}</h2>{''.join(linhas)}</div>")
        blocos.append(f"<section class='painel{' ativo' if g == 'Todos' else ''}' id='g-{grupos.index(g)}'>"
                      f"<p class='intro'>{n} editais com programa lido"
                      + (f" ({esc(g.lower())})" if g != "Todos" else "") + ".</p>" + "".join(partes) + "</section>")
    lidos = [v for v in estado.get("_temas", {}).values()]
    desde = min((v["quando"] for v in lidos), default=time.time())
    chips = "".join(f"<button class='chip{' ativo' if i == 0 else ''}' data-g='{i}'>{esc(g)}</button>"
                    for i, g in enumerate(grupos))
    css = (".barra{display:inline-block;width:120px;height:8px;border-radius:4px;background:var(--cinza2);"
           "margin-right:10px;vertical-align:1px;overflow:hidden}.barra span{display:block;height:100%;"
           "background:linear-gradient(90deg,var(--s4),var(--s5))}.top-temas{margin:0;padding-left:22px}"
           ".top-temas li{margin:7px 0}details.tema{padding:7px 0;border-bottom:1px solid var(--borda)}"
           "details.tema:last-child{border-bottom:0}details.tema summary{cursor:pointer}"
           "details.tema ul{margin:8px 0 4px;font-size:.88rem}details.tema li{margin:5px 0}"
           "@media (max-width:560px){.barra{width:70px}}")
    js = ("document.querySelectorAll('.chip[data-g]').forEach(function(c){c.onclick=function(){"
          "document.querySelectorAll('.chip[data-g]').forEach(function(x){x.classList.toggle('ativo',x==c)});"
          "document.querySelectorAll('.painel').forEach(function(p){p.classList.toggle('ativo',p.id=='g-'+c.dataset.g)})}});")
    corpo = (paginas_mod.cabecalho("", "concursos", contagem, atualizado)
             + f"<style>{css}</style><main><div class='ficha-topo'><a class='voltar' href='index.html#concursos'>← Física</a>"
             "<h1 class='serif'>Temas que mais caem</h1>"
             f"<p class='intro'>Assuntos dos programas de concursos de Física lidos pelo sistema desde "
             f"{datetime.datetime.fromtimestamp(desde).strftime('%d/%m/%Y')} ({len(lidos)} editais abertos, "
             f"{len(editais)} com programa encontrado), vindos do site, das páginas oficiais de concursos "
             "que o feed lê e da lista do PCI (sem prefeituras). Só contam programas de seções de Física. Cada assunto conta uma vez por edital. "
             "Clique num assunto para ver em quais editais ele caiu e como estava escrito.</p></div>"
             f"<div class='ferramentas'>{chips}</div>" + "".join(blocos)
             + "<p class='legenda'>Os programas são lidos dos PDFs dos editais e classificados por palavras-chave; "
               "confira sempre o edital. Cada edital conta por 2 anos.</p></main>")
    return paginas_mod.pagina("Temas que mais caem · Meus feeds", corpo, js)
