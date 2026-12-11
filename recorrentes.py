"""Temas mais recorrentes nas listas que o site publica.

- Artigos: TODOS os artigos lidos das revistas (nao so os 5 publicados por dia).
- Oportunidades: pos-docs, editais, bolsas e vagas da aba Oportunidades (concursos nao entram).

Cada item e classificado num vocabulario fixo de assuntos (portugues e ingles) pelo
titulo e pela descricao, no dia em que aparece. O item em si nao fica guardado: so a
contagem de cada tema por dia (60 dias) e, enquanto o item ainda aparece na fonte,
uma marca curta para nao conta-lo de novo. O quadro mostra os ultimos 30 dias e,
com 45 dias de historico, setas comparando com os 30 dias anteriores.
"""
import hashlib
import re
import time
import unicodedata

JANELA_DIAS = 30
MAXIMO = 15

# (assunto, termos). Texto comparado sem acento e em minusculas.
ASSUNTOS = [
    ("Magnetismo curvilíneo", r"curvilinear|curvilineo|curved magnet|curvature[- ](?:induced|driven)|geometry[- ]induced"),
    ("Cavity magnonics", r"cavity magnon|magnon[- ]polariton|magnon[- ]photon"),
    ("Mágnons / ondas de spin", r"magnon|spin waves?|ondas? de spin|magnonic"),
    ("Spintrônica", r"spintronic|spintronica|spin[- ]orbit|spin[- ]hall|spin current|corrente de spin|"
                    r"spin pumping|bombeamento de spin|spin[- ]transfer|spin[- ]polari[sz]"),
    ("Spin caloritrônica", r"spin seebeck|caloritronic|caloritronica|anomalous nernst|nernst"),
    ("Antiferromagnetos / altermagnetos", r"antiferromagn|altermagn"),
    ("Ressonância magnética (FMR, EPR, RMN)", r"ferromagnetic resonance|ressonancia ferromagnetica|\bfmr\b|"
                                               r"\bafmr\b|\bepr\b|\besr\b|\bnmr\b|\brmn\b|magnetic resonance|"
                                               r"ressonancia magnetica"),
    ("Magnetoimpedância (GMI)", r"magneto-?impedanc|magnetoimpedanc|\bgmi\b"),
    ("YIG / granadas", r"\byig\b|garnet|granada"),
    ("Skyrmions, paredes de domínio, vórtices", r"skyrmion|domain wall|parede de dominio|vortex|vortice|"
                                                r"spin textur|textura"),
    ("Memórias e junções túnel (MTJ, MRAM)", r"tunnel junction|juncao tunel|\bmtj\b|\bmram\b|racetrack"),
    ("Nanomagnetismo e nanoestruturas", r"nanomagnet|nanostruct|nanoestrutur|nanowire|nanofio|nanopartic|"
                                        r"nanoparticul|3d nano"),
    ("Magnetismo (geral)", r"magnet"),
    ("Materiais 2D / van der Waals", r"\b2d (?:material|magnet|semicond)|two-dimensional|bidimension|"
                                     r"van der waals|graphene|grafeno|\bmos2\b|tmd"),
    ("Materiais quânticos e topológicos", r"quantum material|materiais quanticos|topolog|weyl|dirac"),
    ("Supercondutividade", r"supercondu"),
    ("Informação e computação quântica", r"qubit|quantum comput|quantum information|computacao quantica|"
                                         r"informacao quantica|quantum technolog|tecnologias quanticas"),
    ("Sensores quânticos, NV, magnetometria", r"quantum sens|nv cent|centros? nv|magnetometr|magnetic sensor|"
                                              r"sensores? magnetic|sensing"),
    ("Computação neuromórfica / memristores", r"neuromorph|neuromorf|memrist|reservoir comput|"
                                              r"unconventional comput|in-memory comput"),
    ("Dinâmica ultrarrápida / THz", r"ultrafast|ultrarrapid|terahertz|\bthz\b|femtosecond|femtossegund"),
    ("Magneto-ótica", r"magneto-?optic|magneto-?otic|\bkerr\b|\bmoke\b|faraday rotation"),
    ("Fotônica, ótica e plasmônica", r"photonic|fotonic|optical|optica|\botica|laser|plasmon|metamaterial|"
                                     r"metassuperf|metasurface"),
    ("Filmes finos e crescimento", r"thin films?|filmes? finos?|epitax|sputter|\bmbe\b|pulsed laser|"
                                   r"heterostructur|heteroestrutur|multilayer|multicamada"),
    ("Nanofabricação e dispositivos", r"nanofabric|lithograph|litograf|cleanroom|sala limpa|device|"
                                      r"dispositiv"),
    ("Ferroelétricos e multiferroicos", r"ferroelectr|ferroeletr|multiferroic|multiferroico|piezo"),
    ("Óxidos e perovskitas", r"\boxides?\b|\boxidos?\b|perovskit"),
    ("Semicondutores", r"semicondu"),
    ("Simulação, DFT e micromagnetismo", r"first[- ]principles|primeiros principios|\bdft\b|density functional|"
                                         r"funcional da densidade|ab initio|micromagnet|simulat|simulac|"
                                         r"monte carlo|molecular dynamics|dinamica molecular|computational"),
    ("IA e aprendizado de máquina", r"machine learning|deep learning|neural network|redes? neura|"
                                    r"artificial intelligence|inteligencia artificial|aprendizado de maquina|"
                                    r"\bai\b|\bia\b|\bllm"),
    ("Raios X, síncrotron e nêutrons", r"x-ray|raios?[- ]x|synchrotron|sincrotron|neutron|neutron|sirius|xmcd|"
                                       r"arpes"),
    ("Baixas temperaturas e criogenia", r"cryogen|criogen|low temperatur|baixas? temperatura|millikelvin|"
                                        r"dilution refrig"),
    ("Energia (baterias, solar, hidrogênio)", r"batter|bateri|energy storage|armazenamento de energia|"
                                              r"photovolt|fotovolt|solar|hydrogen|hidrogenio|fuel cell|"
                                              r"celulas? a combustivel|electrochem|eletroquim|catalys|catalis"),
    ("Biomedicina e saúde", r"biomedic|medical|medic|saude|cancer|hyperthermia|hipertermia|drug|farmac|"
                            r"clinic|biolog"),
    ("Física estatística e sistemas complexos", r"statistical physics|fisica estatistica|complex systems?|"
                                                r"sistemas complexos|non-equilibrium|fora do equilibrio"),
    ("Altas energias, astro e cosmologia", r"astrophys|astrofis|cosmolog|high energy|altas energias|"
                                           r"particle physics|yang-mills|gravitation|gravitac"),
    ("Física nuclear e de partículas", r"nuclear|particle physics|fisica de particulas|hadron|neutrino"),
    ("Software, dados e computação", r"software|desenvolvimento de sistemas|python|\bdados\b|data science|"
                                     r"ciencia de dados|analytics|\bbi\b|cloud|nuvem|computacao|computing|"
                                     r"programac|devops|backend|frontend"),
    ("Cooperação internacional", r"cooperac|internacional|international|bilateral|intercambio|exchange program"),
    ("Ensino e divulgação", r"\bensino\b|teaching|educacao|educacional|divulgac|outreach"),
]
_ASSUNTOS_RE = [(nome, re.compile(p)) for nome, p in ASSUNTOS]
_INDICE = {nome: i for i, (nome, _) in enumerate(ASSUNTOS)}
VERSAO = 4        # suba ao mudar a lista ASSUNTOS (a contagem guarda o numero de cada assunto)
_ESPECIFICOS_DE_MAGNETISMO = {nome for nome, _ in ASSUNTOS[:12]}


def _norm(texto):
    texto = unicodedata.normalize("NFKD", texto or "")
    return "".join(c for c in texto if not unicodedata.combining(c)).lower()


def assuntos(texto):
    """Assuntos de um item. "Magnetismo (geral)" so entra se nenhum assunto magnetico
    mais especifico apareceu (para nao contar tudo duas vezes)."""
    t = _norm(texto)
    achados = [nome for nome, rx in _ASSUNTOS_RE if rx.search(t)]
    if "Magnetismo (geral)" in achados and _ESPECIFICOS_DE_MAGNETISMO & set(achados):
        achados.remove("Magnetismo (geral)")
    return achados


def _chave(link):
    return hashlib.sha1((link or "").encode()).hexdigest()[:12]


FOLGA_DIAS = 3     # a marca "ja contado" some 3 dias depois de o item sair da fonte


def _registrar(grupo, itens, agora):
    """Conta os temas de cada item novo no dia de hoje. Fica guardado so:
    dias[AAAA-MM-DD] = {"n": itens, "t": {numero do assunto: itens}} e uma marca
    curta por item ainda presente (para nao contar duas vezes)."""
    dias, contados = grupo.setdefault("dias", {}), grupo.setdefault("contados", {})
    hoje = time.strftime("%Y-%m-%d", time.gmtime(agora - 3 * 3600))
    for link, texto in itens:
        if not link:
            continue
        chave = _chave(link)
        if chave not in contados:
            dia = dias.setdefault(hoje, {"n": 0, "t": {}})
            dia["n"] += 1
            for nome in assuntos(texto):
                i = str(_INDICE[nome])
                dia["t"][i] = dia["t"].get(i, 0) + 1
        contados[chave] = round(agora)
    for k in [k for k, v in contados.items() if agora - v > FOLGA_DIAS * 86400]:
        del contados[k]


def _contar(grupo, agora):
    dias = grupo.setdefault("dias", {})
    corte = time.strftime("%Y-%m-%d", time.gmtime(agora - 3 * 3600 - 2 * JANELA_DIAS * 86400))
    for d in [d for d in dias if d < corte]:
        del dias[d]
    meio = time.strftime("%Y-%m-%d", time.gmtime(agora - 3 * 3600 - JANELA_DIAS * 86400))
    atual, antes, total = {}, {}, 0
    for d, v in dias.items():
        alvo = atual if d > meio else antes
        if alvo is atual:
            total += v["n"]
        for i, c in v["t"].items():
            nome = ASSUNTOS[int(i)][0]
            alvo[nome] = alvo.get(nome, 0) + c
    tendencia = bool(dias) and min(dias) <= time.strftime(
        "%Y-%m-%d", time.gmtime(agora - 3 * 3600 - 45 * 86400))
    lista = sorted(((n, c, antes.get(n, 0)) for n, c in atual.items()), key=lambda x: (-x[1], x[0]))
    return lista[:MAXIMO], total, tendencia


def atualizar(estado, artigos, entradas):
    """Registra os artigos lidos das revistas e os itens de Oportunidades e devolve
    {"artigos": (lista, total, tendencia), "oportunidades": (...)}."""
    agora = time.time()
    dados = estado.setdefault("_recorrentes", {})
    if dados.get("versao") != VERSAO:            # formato ou lista de assuntos mudou: recomeca
        dados.clear()
        dados.update({"versao": VERSAO, "artigos": {}, "oportunidades": {}})
    _registrar(dados["artigos"], [(a.get("link"), f"{a.get('titulo', '')} {a.get('descricao', '')}")
                                  for a in artigos], agora)
    oport = []
    for e in entradas:
        if e.get("aba") != "oportunidades":
            continue
        sobre = ""
        for rotulo, valor in (e.get("registro") or {}).get("campos") or []:
            if rotulo == "Do que se trata" and isinstance(valor, str):
                sobre = valor
        oport.append((e.get("link"), f"{e.get('titulo', '')} {e.get('descricao', '')} {sobre}"))
    _registrar(dados["oportunidades"], oport, agora)
    return {"artigos": _contar(dados["artigos"], agora),
            "oportunidades": _contar(dados["oportunidades"], agora)}
