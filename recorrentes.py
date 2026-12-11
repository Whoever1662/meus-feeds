"""Temas mais recorrentes nas listas que o site publica.

- Artigos: TODOS os artigos lidos das revistas (nao so os 5 publicados por dia).
- Pos-docs e Outras oportunidades: itens da aba Oportunidades, separados (concursos nao entram).

Cada item e classificado num vocabulario fixo de assuntos (portugues e ingles) pelo
titulo e pela descricao, no dia em que aparece. O item em si nao fica guardado: so a
contagem de cada tema por dia, por 6 meses, e, enquanto o item ainda aparece na fonte,
uma marca curta para nao conta-lo de novo. A pagina de temas mostra os 6 meses e os
ultimos 30 dias; com 60 dias de historico, setas dizem o que subiu ou caiu no ultimo
mes em relacao a media do periodo.
"""
import hashlib
import re
import time
import unicodedata

JANELA_DIAS = 183      # 6 meses
RECENTE_DIAS = 30
MAXIMO = 120     # mostra todos os assuntos que apareceram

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
    # --- mais assuntos de magnetismo e materiais
    ("Anisotropia e exchange bias", r"anisotrop|exchange bias|exchange coupling|acoplamento de troca"),
    ("Dzyaloshinskii-Moriya e magnetismo quiral", r"dzyaloshinskii|\bdmi\b|chiral magnet|magnetismo quiral|helimagnet"),
    ("Frustração, spin ice e líquidos de spin", r"frustrat|frustrac|spin ice|spin liquid|liquidos? de spin|kagome|"
                                                r"pyrochlore|pirocloro|triangular lattice"),
    ("Torque spin-órbita e chaveamento", r"spin[- ]orbit torque|\bsot\b|spin[- ]transfer torque|\bstt\b|"
                                         r"magnetization switching|chaveamento|switching"),
    ("Orbitrônica", r"orbitronic|orbital hall|orbital torque|orbital angular momentum|orbitronica"),
    ("Magnetorresistência e spin valves", r"magnetoresist|magnetorresist|spin valve|\bgmr\b|\btmr\b|\bamr\b"),
    ("Efeitos Hall (anômalo, topológico, quântico)", r"hall effect|efeito hall|anomalous hall|hall anomalo|"
                                                     r"quantum hall|topological hall"),
    ("Magnetocalórico", r"magnetocaloric|magnetocalor"),
    ("Magnetoelástico e ondas acústicas", r"magnetostrict|magnetostric|magnetoelastic|magnetoelast|"
                                          r"magnetoacoustic|surface acoustic|acoustic wave|onda acustica"),
    ("Ímãs permanentes e ferritas", r"permanent magnet|imas? permanentes?|hard magnet|ferrite|ferrita|coercivit|"
                                    r"coercivid|nd2fe14b|smco"),
    ("Ligas de Heusler e ligas magnéticas", r"heusler|soft magnetic|amorphous|amorf|permalloy|\bnife\b|"
                                            r"\bcofeb\b|magnetic alloy|ligas? magnetic"),
    ("Manganitas e magnetorresistência colossal", r"manganit|colossal magnetores|double perovskite"),
    ("Terras raras", r"rare[- ]earth|terras? raras?|lanthan|lantan|gadolin|\bdy\b"),
    ("Magnetismo molecular e MOFs", r"single[- ]molecule magnet|molecular magnet|spin[- ]crossover|"
                                    r"metal[- ]organic|\bmofs?\b|magnetismo molecular|coordination polymer"),
    ("Ferrofluidos e nanopartículas magnéticas", r"ferrofluid|magnetic nanopartic|nanoparticulas? magnetic|"
                                                 r"magnetic fluid|fluido magnetico"),
    ("Micro-ondas, RF e cavidades", r"microwave|micro-?ondas|radio[- ]?frequenc|radiofrequenc|\brf\b|resonator|"
                                    r"ressonador|cavity|cavidade|coplanar|waveguide|guia de onda"),
    ("Transporte elétrico", r"electronic transport|electrical transport|transporte eletr|resistivit|resistividad|"
                            r"conductance|condutancia|mobility|mobilidade"),
    ("Fônons e transporte térmico", r"phonon|fonon|thermal conductiv|condutividade termica|thermal transport|"
                                    r"transporte termico|heat transport"),
    ("Termoeletricidade", r"thermoelectr|termoeletr|peltier"),
    ("Interfaces e heteroestruturas", r"interfac|heterostructur|heteroestrutur|superlattice|superrede"),
    ("Rashba e acoplamento spin-órbita", r"rashba|edelstein|spin[- ]orbit coupling|acoplamento spin[- ]orbita|"
                                        r"spin[- ]momentum locking"),
    # --- outras areas da fisica
    ("Fortemente correlacionados e muitos corpos", r"strongly correlated|fortemente correlac|many[- ]body|"
                                                   r"muitos corpos|hubbard|kondo|\bmott\b|heavy fermion"),
    ("Transições de fase e criticalidade", r"phase transition|transic(?:ao|oes) de fase|critical behavio|"
                                           r"criticalidade|critical exponent|expoente critico"),
    ("Fase de Berry e geometria", r"berry phase|berry curvature|fase de berry|geometric phase|fase geometrica|"
                                  r"differential geometry|geometria diferencial|gauge field"),
    ("Microscopia (STM, AFM, MFM, TEM)", r"microscop|\bstm\b|\bafm\b|\bmfm\b|\btem\b|\bsem\b(?= image)|"
                                         r"lorentz micro|electron holograph"),
    ("Espectroscopia (Raman, IR, Brillouin)", r"raman|infrared|infravermelh|spectroscop|espectroscop|brillouin|"
                                              r"\bbls\b|photoemission|fotoemiss"),
    ("Pontos quânticos e nanocristais", r"quantum dots?|pontos? quanticos?|nanocrystal|nanocrist"),
    ("Optoeletrônica e éxcitons", r"exciton|excit[oô]n|optoelectron|optoeletron|photodetector|fotodetector|"
                                  r"light[- ]emitting|\bleds?\b|electroluminesc"),
    ("Ótica quântica e emaranhamento", r"quantum optic|otica quantica|single[- ]photon|foton unico|entangle|"
                                       r"emaranhament|squeez|cavity qed|circuit qed"),
    ("Átomos frios e íons aprisionados", r"cold atom|atomos frios|ultracold|bose[- ]einstein|optical lattice|"
                                         r"trapped ion|ion trap|rydberg"),
    ("Matéria mole, polímeros e coloides", r"soft matter|materia mole|polymer|polimer|colloid|coloid|"
                                           r"liquid crystal|cristal liquido|hydrogel|hidrogel|\bgels?\b"),
    ("Biofísica", r"biophys|biofisic|protein|proteina|\bdna\b|membran|molecular motor"),
    ("Fluidos e turbulência", r"turbulen|hydrodynamic|hidrodinamic|navier|fluid dynamic|dinamica de fluidos"),
    ("Dinâmica não linear, caos e sólitons", r"chaos|chaotic|\bcaos\b|caotic|nonlinear dynamic|"
                                            r"dinamica nao linear|soliton|soliton|bifurcat|bifurcac"),
    ("Física de plasmas", r"\bplasma(?!on|s? membran)|plasmas\b|tokamak|fusion plasma"),
    ("Física médica e radiação", r"medical physics|fisica medica|radiotherap|radioterap|dosimetr|radiolog|"
                                 r"radiation therapy|protecao radiologica"),
    ("Geofísica e paleomagnetismo", r"geophys|geofisic|paleomagnet|rock magnet|seismic|sismic"),
    ("Clima, ambiente e sustentabilidade", r"climat|clima\b|environment|ambient|sustainab|sustentab|"
                                           r"carbon capture|captura de carbono"),
    # --- vagas em geral
    ("Engenharia", r"engenharia|engineering|engineer"),
    ("Química", r"chemistry|quimica|chemical|quimic"),
    ("Inovação e transferência de tecnologia", r"inovac|innovation|startup|empreend|transferencia de tecnologia|"
                                               r"technology transfer|patente|patent"),
    ("Gestão e administração", r"gestao|administrac|management|project manager|gerente|coordenac"),
    ("Física nuclear e de partículas", r"nuclear|particle physics|fisica de particulas|hadron|neutrino"),
    ("Software, dados e computação", r"software|desenvolvimento de sistemas|python|\bdados\b|data science|"
                                     r"ciencia de dados|analytics|\bbi\b|cloud|nuvem|computacao|computing|"
                                     r"programac|devops|backend|frontend"),
    ("Cooperação internacional", r"cooperac|internacional|international|bilateral|intercambio|exchange program"),
    ("Ensino e divulgação", r"\bensino\b|teaching|educacao|educacional|divulgac|outreach"),
]
_ASSUNTOS_RE = [(nome, re.compile(p)) for nome, p in ASSUNTOS]
_INDICE = {nome: i for i, (nome, _) in enumerate(ASSUNTOS)}
VERSAO = 5        # suba ao mudar a lista ASSUNTOS (a contagem guarda o numero de cada assunto)
_ESPECIFICOS_DE_MAGNETISMO = {nome for nome, _ in ASSUNTOS[:ASSUNTOS.index(
    next(x for x in ASSUNTOS if x[0] == "Magnetismo (geral)"))]} | {
    "Anisotropia e exchange bias", "Dzyaloshinskii-Moriya e magnetismo quiral",
    "Frustração, spin ice e líquidos de spin", "Torque spin-órbita e chaveamento", "Magnetorresistência e spin valves",
    "Magnetocalórico", "Magnetoelástico e ondas acústicas", "Ímãs permanentes e ferritas",
    "Ligas de Heusler e ligas magnéticas", "Manganitas e magnetorresistência colossal", "Magnetismo molecular e MOFs",
    "Ferrofluidos e nanopartículas magnéticas", "Magneto-ótica", "Geofísica e paleomagnetismo"}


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
    """(lista, total em 6 meses, total em 30 dias, ha tendencia?).
    lista = [(assunto, itens em 6 meses, itens em 30 dias, seta)], seta "▲", "▼" ou ""."""
    dias = grupo.setdefault("dias", {})

    def dia(atras):
        return time.strftime("%Y-%m-%d", time.gmtime(agora - 3 * 3600 - atras * 86400))
    corte, recente = dia(JANELA_DIAS), dia(RECENTE_DIAS)
    for d in [d for d in dias if d < corte]:
        del dias[d]
    semestre, mes, total, total_mes = {}, {}, 0, 0
    for d, v in dias.items():
        total += v["n"]
        if d > recente:
            total_mes += v["n"]
        for i, c in v["t"].items():
            nome = ASSUNTOS[int(i)][0]
            semestre[nome] = semestre.get(nome, 0) + c
            if d > recente:
                mes[nome] = mes.get(nome, 0) + c
    # seta: a fatia do assunto no ultimo mes comparada com a fatia no semestre
    tendencia = bool(dias) and min(dias) <= dia(60) and total_mes > 0
    lista = []
    for nome, c in semestre.items():
        c30, seta = mes.get(nome, 0), ""
        if tendencia and total > total_mes:
            fatia_mes, fatia_resto = c30 / total_mes, (c - c30) / (total - total_mes)
            if c30 >= 3 and fatia_mes > fatia_resto * 1.3:
                seta = "▲"
            elif c - c30 >= 3 and fatia_mes < fatia_resto * 0.7:
                seta = "▼"
        lista.append((nome, c, c30, seta))
    lista.sort(key=lambda x: (-x[1], x[0]))
    return lista[:MAXIMO], total, total_mes, tendencia


def atualizar(estado, artigos, entradas):
    """Registra os artigos lidos das revistas e os itens de Oportunidades e devolve
    {"artigos": (lista, total, tendencia), "oportunidades": (...)}."""
    agora = time.time()
    dados = estado.setdefault("_recorrentes", {})
    if dados.get("versao") != VERSAO:            # formato ou lista de assuntos mudou: recomeca
        dados.clear()
        dados.update({"versao": VERSAO, "artigos": {}, "posdoc": {}, "oportunidades": {}})
    _registrar(dados["artigos"], [(a.get("link"), f"{a.get('titulo', '')} {a.get('descricao', '')}")
                                  for a in artigos], agora)
    posdoc, oport = [], []
    for e in entradas:
        if e.get("aba") != "oportunidades":
            continue
        sobre = ""
        for rotulo, valor in (e.get("registro") or {}).get("campos") or []:
            if rotulo == "Do que se trata" and isinstance(valor, str):
                sobre = valor
        texto = f"{e.get('titulo', '')} {e.get('descricao', '')} {sobre}"
        (posdoc if e_posdoc(e) else oport).append((e.get("link"), texto))
    _registrar(dados["posdoc"], posdoc, agora)
    _registrar(dados["oportunidades"], oport, agora)
    return {"artigos": _contar(dados["artigos"], agora),
            "posdoc": _contar(dados["posdoc"], agora),
            "oportunidades": _contar(dados["oportunidades"], agora)}


_POSDOC = re.compile(r"post-?doc|pos-?doc|pos-?doutor|postdoctoral|bolsa de pd\b|\bpdj\b|\bpds\b")


def e_posdoc(e):
    """Vaga de pos-doc (pela etiqueta da aba ou pelo titulo)."""
    return "pós-doc" in (e.get("etiqueta") or "").lower() or bool(_POSDOC.search(_norm(e.get("titulo"))))
