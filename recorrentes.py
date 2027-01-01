"""Temas mais recorrentes nas listas que o site publica.

- Artigos: TODOS os artigos lidos das revistas (nao so os 5 publicados por dia).
- Pos-docs e Outras oportunidades: itens da aba Oportunidades, separados (concursos nao entram).

Cada item e classificado num vocabulario fixo de assuntos (portugues e ingles) pelo
titulo e pela descricao, no dia em que aparece. O item em si nao fica guardado: so a
contagem de cada tema por dia, por 6 meses, e, enquanto o item ainda aparece na fonte,
uma marca curta para nao conta-lo de novo. A pagina de temas mostra os 2 anos (6 meses por dia,
o resto somado por semana) e os ultimos 30 dias; com 60 dias de historico, setas dizem o que subiu ou caiu no ultimo
mes em relacao a media do periodo.

Temas descobertos (lista que cresce sozinha): alem do vocabulario fixo, cada item da as suas
palavras-chave (as que a revista manda no RSS, as da pagina da vaga) e as expressoes de 2 a 3
palavras do titulo e do resumo. Uma expressao que nao cabe em nenhum assunto especifico e aparece
em itens suficientes nos ultimos 30 dias (artigos: 8; vagas: 4), sem ser generica demais, vira
"tema descoberto" (marcado com ✦ na pagina), com o historico dos dias em que ja aparecia.
Tema descoberto que passa 60 dias sem aparecer sai da lista.
"""
import hashlib
import json
import re
import time
import unicodedata

JANELA_DIAS = 183      # 6 meses: contagem por dia (colunas e setas)
RECENTE_DIAS = 30
HISTORICO_SEMANAS = 104   # 2 anos: contagem e grafico; o que passa de 6 meses fica somado por semana
MAXIMO = 120     # mostra todos os assuntos que apareceram

# Vocabulario generico, usado quando criterios.yml nao traz "assuntos".
# A lista de verdade fica em criterios.yml:
#     assuntos:                       # [nome, expressao regular]; texto sem acento, minusculo
#       - ["Assunto A", "termo1|termo2"]
#     assuntos_gerais:                # o geral so conta se nenhum especifico apareceu
#       "Assunto geral": ["Especifico 1", "Especifico 2"]
ASSUNTOS_PADRAO = [
    ('Magnetismo', 'magnet'),
    ('Materiais 2D / van der Waals', '\\b2d (?:material|magnet|semicond)|two-dimensional|bidimension|van der waals|graphene|grafeno|\\bmos2\\b|tmd'),
    ('Materiais quânticos e topológicos', 'quantum material|materiais quanticos|topolog|weyl|dirac'),
    ('Supercondutividade', 'supercondu'),
    ('Informação e computação quântica', 'qubit|quantum comput|quantum information|computacao quantica|informacao quantica|quantum technolog|tecnologias quanticas'),
    ('Dinâmica ultrarrápida / THz', 'ultrafast|ultrarrapid|terahertz|\\bthz\\b|femtosecond|femtossegund'),
    ('Fotônica, ótica e plasmônica', 'photonic|fotonic|optical|optica|\\botica|laser|plasmon|metamaterial|metassuperf|metasurface'),
    ('Filmes finos e crescimento', 'thin films?|filmes? finos?|epitax|sputter|\\bmbe\\b|pulsed laser|heterostructur|heteroestrutur|multilayer|multicamada'),
    ('Nanofabricação e dispositivos', 'nanofabric|lithograph|litograf|cleanroom|sala limpa|device|dispositiv'),
    ('Ferroelétricos e multiferroicos', 'ferroelectr|ferroeletr|multiferroic|multiferroico|piezo'),
    ('Óxidos e perovskitas', '\\boxides?\\b|\\boxidos?\\b|perovskit'),
    ('Semicondutores', 'semicondu'),
    ('IA e aprendizado de máquina', 'machine learning|deep learning|neural network|redes? neura|artificial intelligence|inteligencia artificial|aprendizado de maquina|\\bai\\b|\\bia\\b|\\bllm'),
    ('Raios X, síncrotron e nêutrons', 'x-ray|raios?[- ]x|synchrotron|sincrotron|neutron|neutron|sirius|xmcd|arpes'),
    ('Energia (baterias, solar, hidrogênio)', 'batter|bateri|energy storage|armazenamento de energia|photovolt|fotovolt|solar|hydrogen|hidrogenio|fuel cell|celulas? a combustivel|electrochem|eletroquim|catalys|catalis'),
    ('Biomedicina e saúde', 'biomedic|medical|medic|saude|cancer|hyperthermia|hipertermia|drug|farmac|clinic|biolog'),
    ('Física estatística e sistemas complexos', 'statistical physics|fisica estatistica|complex systems?|sistemas complexos|non-equilibrium|fora do equilibrio'),
    ('Altas energias, astro e cosmologia', 'astrophys|astrofis|cosmolog|high energy|altas energias|particle physics|yang-mills|gravitation|gravitac'),
    ('Efeitos Hall (anômalo, topológico, quântico)', 'hall effect|efeito hall|anomalous hall|hall anomalo|quantum hall|topological hall'),
    ('Transporte elétrico', 'electronic transport|electrical transport|transporte eletr|resistivit|resistividad|conductance|condutancia|mobility|mobilidade'),
    ('Fônons e transporte térmico', 'phonon|fonon|thermal conductiv|condutividade termica|thermal transport|transporte termico|heat transport'),
    ('Interfaces e heteroestruturas', 'interfac|heterostructur|heteroestrutur|superlattice|superrede'),
    ('Fortemente correlacionados e muitos corpos', 'strongly correlated|fortemente correlac|many[- ]body|muitos corpos|hubbard|kondo|\\bmott\\b|heavy fermion'),
    ('Transições de fase e criticalidade', 'phase transition|transic(?:ao|oes) de fase|critical behavio|criticalidade|critical exponent|expoente critico'),
    ('Microscopia (STM, AFM, MFM, TEM)', 'microscop|\\bstm\\b|\\bafm\\b|\\bmfm\\b|\\btem\\b|\\bsem\\b(?= image)|lorentz micro|electron holograph'),
    ('Espectroscopia (Raman, IR, Brillouin)', 'raman|infrared|infravermelh|spectroscop|espectroscop|brillouin|\\bbls\\b|photoemission|fotoemiss'),
    ('Pontos quânticos e nanocristais', 'quantum dots?|pontos? quanticos?|nanocrystal|nanocrist'),
    ('Optoeletrônica e éxcitons', 'exciton|excit[oô]n|optoelectron|optoeletron|photodetector|fotodetector|light[- ]emitting|\\bleds?\\b|electroluminesc'),
    ('Ótica quântica e emaranhamento', 'quantum optic|otica quantica|single[- ]photon|foton unico|entangle|emaranhament|squeez|cavity qed|circuit qed'),
    ('Átomos frios e íons aprisionados', 'cold atom|atomos frios|ultracold|bose[- ]einstein|optical lattice|trapped ion|ion trap|rydberg'),
    ('Matéria mole, polímeros e coloides', 'soft matter|materia mole|polymer|polimer|colloid|coloid|liquid crystal|cristal liquido|hydrogel|hidrogel|\\bgels?\\b'),
    ('Biofísica', 'biophys|biofisic|protein|proteina|\\bdna\\b|membran|molecular motor'),
    ('Fluidos e turbulência', 'turbulen|hydrodynamic|hidrodinamic|navier|fluid dynamic|dinamica de fluidos'),
    ('Dinâmica não linear, caos e sólitons', 'chaos|chaotic|\\bcaos\\b|caotic|nonlinear dynamic|dinamica nao linear|soliton|soliton|bifurcat|bifurcac'),
    ('Física de plasmas', '\\bplasma(?!on|s? membran)|plasmas\\b|tokamak|fusion plasma'),
    ('Física médica e radiação', 'medical physics|fisica medica|radiotherap|radioterap|dosimetr|radiolog|radiation therapy|protecao radiologica'),
    ('Clima, ambiente e sustentabilidade', 'climat|clima\\b|environment|ambient|sustainab|sustentab|carbon capture|captura de carbono'),
    ('Engenharia', 'engenharia|engineering|engineer'),
    ('Química', 'chemistry|quimica|chemical|quimic'),
    ('Inovação e transferência de tecnologia', 'inovac|innovation|startup|empreend|transferencia de tecnologia|technology transfer|patente|patent'),
    ('Gestão e administração', 'gestao|administrac|management|project manager|gerente|coordenac'),
    ('Física nuclear e de partículas', 'nuclear|particle physics|fisica de particulas|hadron|neutrino'),
    ('Software, dados e computação', 'software|desenvolvimento de sistemas|python|\\bdados\\b|data science|ciencia de dados|analytics|\\bbi\\b|cloud|nuvem|computacao|computing|programac|devops|backend|frontend'),
    ('Cooperação internacional', 'cooperac|internacional|international|bilateral|intercambio|exchange program'),
    ('Ensino e divulgação', '\\bensino\\b|teaching|educacao|educacional|divulgac|outreach'),
]

# versao antiga da contagem (lista anterior, guardada em criterios.yml): preserva o historico
_HASH_DA_VERSAO_5 = "81317cf979"


def _id(nome):
    """Codigo curto e fixo do assunto (pelo nome): mudar a ordem da lista nao baralha a contagem."""
    return "a" + hashlib.sha1(nome.encode()).hexdigest()[:6]


_ID2NOME = {}


def configurar(lista=None, gerais=None):
    """Define o vocabulario (de criterios.yml, se houver) e recalcula as expressoes."""
    global ASSUNTOS, _ASSUNTOS_RE, _INDICE, _GERAIS, VERSAO
    ASSUNTOS = [(str(n), str(p)) for n, p in (lista or ASSUNTOS_PADRAO)]
    _ASSUNTOS_RE = [(nome, re.compile(p)) for nome, p in ASSUNTOS]
    _INDICE = {nome: i for i, (nome, _) in enumerate(ASSUNTOS)}
    _GERAIS = {str(g): set(map(str, esp or [])) for g, esp in (gerais or {}).items()}
    global _ID2NOME
    _ID2NOME = {_id(nome): nome for nome, _ in ASSUNTOS}
    h = hashlib.sha1(json.dumps([list(x) for x in ASSUNTOS], ensure_ascii=False).encode()).hexdigest()[:10]
    VERSAO = 5 if h == _HASH_DA_VERSAO_5 else f"6-{h}"   # lista mudou: a contagem recomeca


configurar()


def _norm(texto):
    texto = unicodedata.normalize("NFKD", texto or "")
    return "".join(c for c in texto if not unicodedata.combining(c)).lower()


def assuntos(texto):
    """Assuntos de um item. Um assunto geral (assuntos_gerais) so entra se nenhum dos
    especificos dele apareceu (para nao contar tudo duas vezes)."""
    t = _norm(texto)
    achados = [nome for nome, rx in _ASSUNTOS_RE if rx.search(t)]
    for geral, especificos in _GERAIS.items():
        if geral in achados and especificos & set(achados):
            achados.remove(geral)
    return achados


# ---------------------------------------------------------------- temas descobertos
_STOP = set("""a an the of in on at to for from by with and or as is are be been being was were this that these those
it its into via over under between among than then thus also not no we our us their there here which who whom whose
what when where how can may might will would should could do does did has have had using use used based new novel
both each other such some any all more most less very via toward towards upon within without about after before
during per non de da do das dos e em no na nos nas para por com sem um uma uns umas o os as ao aos à às que se sua seu
suas seus sobre entre ate até ou como mais menos pela pelo pelas pelos este esta estes estas esse essa isso
""".split())
_GENERICAS = set("""study studies result results method methods approach approaches analysis model models system systems
effect effects property properties performance data case cases role state states temperature field fields energy
high low large small strong weak first second two three one single multiple different various several new novel
recent general simple efficient effective enhanced improved robust significant possible potential direct
experimental experiment experiments theoretical theory numerical simulation simulations measurement measurements
observation evidence quality range scale structure structures process processes material materials sample samples
time rate order phase phases response function functions control mechanism mechanisms application applications
work paper report letter review perspective article research researcher researchers science scientific physics physical
edital editais inscricao inscricoes vaga vagas bolsa bolsas processo seletivo selecao candidato candidatos programa
projeto projetos pesquisa pesquisador pesquisadores universidade federal estadual instituto nacional chamada publica
data prazo resultado nivel superior area areas curso cursos campus servidor servidores concurso concursos
position positions postdoc postdoctoral fellow fellowship job jobs university institute department group lab laboratory
applications apply candidate candidates contract salary deadline large giant huge small tiny ultra highly fast slow
broad narrow observation observed demonstration demonstrated realization realized unusual emergent emerging tunable
controlled induced driven mediated dependent
remain remains remained challenging challenge challenges""".split())
_FRASES_GENERICAS = {"room temperature", "ground state", "phase diagram", "electric field", "first time", "et al",
                     "long range", "short range", "time resolved", "high resolution", "wide range", "real space",
                     "large scale", "low cost", "high quality", "two dimensional", "three dimensional",
                     "one dimensional", "processo seletivo", "nivel superior", "full time", "part time"}
MIN_ITENS = {"artigos": 8, "posdoc": 4, "oportunidades": 4}   # itens em 30 dias para virar tema
FATIA_MAX = 0.15          # presente em mais de 15% dos itens = generico demais
NOVOS_POR_RODADA = 3
MAX_DESCOBERTOS = 40
MAX_FRASES = 4000


# v153: codigos de categoria do arXiv (cond-mat.mtrl-sci, quant-ph, physics.optics...) nao sao temas
_ARXIV = re.compile(r"(physics|eess|cs|math|stat|q-bio|q-fin|econ|nlin)(\s+[a-z]{2,}(-[a-z]+)?)?")
_ARXIV_PALAVRAS = {"cond-mat", "mtrl-sci", "str-el", "mes-hall", "supr-con", "stat-mech", "dis-nn", "quant-ph",
                   "quant-gas", "app-ph", "atom-ph", "chem-ph", "comp-ph", "flu-dyn", "plasm-ph", "class-ph",
                   "ins-det", "data-an", "bio-ph", "gr-qc", "math-ph", "hep-th", "hep-ph", "hep-ex", "hep-lat",
                   "nucl-th", "nucl-ex", "astro-ph", "soft-matter"}


# v157: nome de revista e linha de citacao ("Advanced Functional Materials, Volume 36, Issue 98, 7 December 2026.")
# nao sao temas: a revista nova entrava inteira como "✦ Advanced functional"
_CITACAO = re.compile(r"[A-Z][\w&'\- ]{2,80},\s*Volume\s+\d+,\s*Issue\s+\d+[^.]*\.?|\bEarly ?View\b|\bAccepted Article\b"
                      r"|\bPublication date:.*?(?=Source:|$)|\bSource:\s*[^,]{3,90}(?:,\s*Volume\s+\d+)?|\bAuthor\(s\):.*$")
_REVISTA = re.compile(r"\badvanced (functional|energy|optical|electronic|science|quantum|physics|materials|photonics|"
                      r"intelligent|sustainable|healthcare|engineering|theory|sensor|devices)\b|\bnature (communications|physics|"
                      r"materials|nanotechnology|electronics|photonics)\b|\bphysical review\b|\bscientific reports\b|"
                      r"\bapplied physics letters\b|\bjournal of (applied|magnetism)\b|\bnano letters\b|\bacs nano\b|"
                      r"\bsmall methods\b|\bsmall structures\b|\bnpj\b|\bsensors and actuators\b|\bmagnetism and magnetic\b")


def sem_citacao(texto):
    return _CITACAO.sub(" ", texto or "")


# v159: pedacos de expressao fixa ("van der", "der waals") e restos de nome de revista ("cells advanced")
# apareciam como temas novos (✦ Van der, ✦ Der waals, ✦ Cells advanced, ✦ Condensed matter and materials;
# "remains challenging" saiu pelas palavras genericas)
_FRAGMENTO = re.compile(r"\b(?:van|der)\b|^advanced\b|\badvanced$|^condensed matter and\b")


# v170: rotulos de categoria de sites de noticias (FACEPE: "Ultimas Noticias", "Publico em geral") nao sao temas
_ROTULO_SITE = re.compile(r"\bnoticias?\b|\bultimas?\b|publico em geral|sem categoria|uncategori[sz]ed|\bdestaques?\b"
                          r"|^(geral|home|inicio|blog|imprensa|comunicados?|eventos?|editais|agenda|estudantes?|pesquisador(es)?|empresas?|instituicoes)$")


# v173 (Diego, 28/12/2026: "give rise" virou tema): verbos e ligacoes do ingles de resumo nunca formam um tema de fisica
_ACADEMICO = set("""give gives given giving rise rises lead leads leading due terms allow allows allowed allowing enable
enables enabled enabling show shows showed shown showing demonstrate demonstrates demonstrated reveal reveals revealed
provide provides provided providing find finds found finding obtain obtains obtained observe observes observed propose
proposes proposed report reports reported present presents presented investigate investigates investigated explore
explores explored achieve achieves achieved develop develops developed compare compared comparison respect regard
addition contrast paper work works here et al furthermore however moreover well known understanding insight insights
key important crucial remains remain make makes making made take takes taken arise arises arising associated related
consider considered considering result resulting resulted suggest suggests suggested indicate indicates indicated
account accounts lack leads novel recently respectively authors author available online findings establish
establishes established largely unexplored poorly understood promising platform correction corrections erratum
retraction overview perspective perspectives review while preserving preserve preserves concept concepts""".split())


def _e_categoria(frase):
    ws = frase.split()
    return bool(_ROTULO_SITE.search(frase)) or any(w in _ACADEMICO for w in ws) or any(w in _ARXIV_PALAVRAS for w in ws) or bool(_ARXIV.fullmatch(frase)) or bool(_REVISTA.search(frase)) \
        or bool(_FRAGMENTO.search(frase)) or all(w in _STOP or w in _GENERICAS for w in ws)


def _candidatas(texto, palavras):
    """Expressoes candidatas de um item: palavras-chave (1 a 4 palavras) e n-gramas de 2 e 3 palavras."""
    saida = set()
    for p in palavras or []:
        p = re.sub(r"[^a-z0-9\- ]+", " ", _norm(p)).strip()
        ws = p.split()
        if 1 <= len(ws) <= 4 and 4 <= len(p) <= 50 and not all(w in _STOP or w in _GENERICAS for w in ws):
            saida.add(" ".join(ws))
    for trecho in re.split(r"[.,;:()\[\]!?\"/]+", _norm(texto)):
        ws = [w for w in re.findall(r"[a-z0-9][a-z0-9\-]*", trecho)]
        for n in (2, 3):
            for i in range(len(ws) - n + 1):
                g = ws[i:i + n]
                if g[0] in _STOP or g[-1] in _STOP or any(w.isdigit() or len(w) < 3 for w in g):
                    continue
                if g[0] in _GENERICAS or g[-1] in _GENERICAS:    # "large kagome", "magnetic field"
                    continue
                saida.add(" ".join(g))
    return {f for f in saida if f not in _FRASES_GENERICAS and not _e_categoria(f)}


def _coberta(frase):
    """A expressao ja cabe num assunto especifico do vocabulario (os gerais nao contam)?"""
    return any(rx.search(frase) for nome, rx in _ASSUNTOS_RE if nome not in _GERAIS)


def _bate(frase, texto_norm, palavras_norm):
    return frase in palavras_norm or re.search(r"\b" + re.escape(frase) + r"\b", texto_norm) is not None


def _descobrir(grupo, nome_grupo, agora):
    """Promove expressoes frequentes a temas descobertos e tira os que sumiram."""
    frases, desc, dias = grupo.setdefault("frases", {}), grupo.setdefault("descobertos", {}), grupo["dias"]

    def dia(atras):
        return time.strftime("%Y-%m-%d", time.gmtime(agora - 3 * 3600 - atras * 86400))
    d30, d60 = dia(30), dia(60)
    total30 = sum(v["n"] for d, v in dias.items() if d > d30) or 1
    # saem: codigos de categoria do arXiv (v153) e 60 dias sem aparecer
    for f in [f for f in desc if _e_categoria(f)]:
        del desc[f]
    for f in [f for f in frases if _e_categoria(f)]:
        del frases[f]
    for f in [f for f in desc if not any(d > d60 for d in (frases.get(f) or {}))]:
        del desc[f]
    # entram: frequentes, especificas e ainda nao cobertas
    cands = []
    for f, por_dia in frases.items():
        n30 = sum(c for d, c in por_dia.items() if d > d30)
        generica = total30 >= 40 and n30 / total30 > FATIA_MAX     # so vale com itens suficientes
        if f in desc or n30 < MIN_ITENS.get(nome_grupo, 8) or generica or _coberta(f):
            continue
        if any(f in g or g in f for g in desc):
            continue
        cands.append((n30, f))
    for n30, f in sorted(cands, reverse=True):
        if len(desc) >= MAX_DESCOBERTOS or sum(1 for v in desc.values() if v.get("desde") == dia(0)) >= NOVOS_POR_RODADA:
            break
        if any(f in g or g in f for g in desc):
            continue
        desc[f] = {"desde": dia(0)}
        for d, c in (frases.get(f) or {}).items():      # traz o historico de quando ja aparecia
            if d in dias:
                dias[d]["t"]["d:" + f] = c
        print(f"[TEMAS] novo tema descoberto em {nome_grupo}: {f!r} ({n30} itens em 30 dias)")
    # poda: expressoes vistas uma vez so e antigas saem; teto de tamanho
    corte = dia(JANELA_DIAS)
    for f in list(frases):
        frases[f] = {d: c for d, c in frases[f].items() if d >= min(corte, d60) or f in desc}
        tot = sum(frases[f].values())
        if not frases[f] or (tot < 2 and max(frases[f]) < dia(3) and f not in desc):
            del frases[f]
    if len(frases) > MAX_FRASES:
        ordem = sorted(frases, key=lambda f: (f in desc, sum(frases[f].values())), reverse=True)
        for f in ordem[MAX_FRASES:]:
            del frases[f]


def _nome_descoberto(f):
    return "✦ " + f[:1].upper() + f[1:]


def _nome_da_chave(grupo, k):
    """Nome exibido de uma chave da contagem: assunto do vocabulario atual ou tema descoberto ainda ativo."""
    if k.startswith("d:"):
        return _nome_descoberto(k[2:]) if k[2:] in (grupo.get("descobertos") or {}) else None
    return _ID2NOME.get(k)


def _segunda(d):
    """Segunda-feira da semana do dia "AAAA-MM-DD" (chave das semanas)."""
    import datetime
    x = datetime.date.fromisoformat(d)
    return (x - datetime.timedelta(days=x.weekday())).isoformat()


def _por_semana(grupo):
    """{segunda-feira: {"n", "t"}} juntando as semanas guardadas e os dias recentes."""
    sem = {k: {"n": v["n"], "t": dict(v["t"])} for k, v in (grupo.get("semanas") or {}).items()}
    for d, v in (grupo.get("dias") or {}).items():
        w = sem.setdefault(_segunda(d), {"n": 0, "t": {}})
        w["n"] += v["n"]
        for k, c in v["t"].items():
            w["t"][k] = w["t"].get(k, 0) + c
    return sem


def _series(grupo, agora):
    """Por assunto: [(segunda-feira, fatia dos itens da semana com o assunto, itens do assunto)], 2 anos."""
    sem = _por_semana(grupo)
    ordem = [w for w in sorted(sem)[-HISTORICO_SEMANAS:] if sem[w]["n"]]
    series = {}
    for w in ordem:
        n = sem[w]["n"]
        for k, c in sem[w]["t"].items():
            nome = _nome_da_chave(grupo, k)
            if nome:
                series.setdefault(nome, {})[w] = (c / n, c)
    return {nome: [(w, *v.get(w, (0.0, 0))) for w in ordem] for nome, v in series.items()}


def _migrar(dados):
    """Formato 2: chaves pelo nome do assunto (antes, pela posicao na lista). Feito uma vez."""
    if dados.get("formato") == 2:
        return
    for g in ("artigos", "posdoc", "oportunidades"):
        for v in (dados.get(g) or {}).get("dias", {}).values():
            v["t"] = {(_id(ASSUNTOS[int(k)][0]) if k.isdigit() else k): c
                      for k, c in v["t"].items() if not (k.isdigit() and int(k) >= len(ASSUNTOS))}
    dados["formato"] = 2


SEMANA_DIAS = 7
SEMANA_POR_TEMA = 10      # artigos guardados por tema (os de mais estrelas)


def _semana(grupo, artigos, agora):
    """Artigos dos ultimos 7 dias por tema (so titulo, link, revista e estrelas; nada do texto).
    Cada artigo some da lista 7 dias depois de lido."""
    sem = grupo.setdefault("semana", {})          # chave curta -> [titulo, link, revista, estrelas, pontos, quando, temas]
    desc = grupo.get("descobertos") or {}
    for a in artigos:
        link = a.get("link")
        if not link:
            continue
        k = _chave(link)
        if k in sem:
            continue
        texto = sem_citacao(f"{a.get('titulo', '')} {a.get('descricao', '')}")
        palavras = a.get("palavras") or []
        temas = [_id(n) for n in assuntos(texto + " " + " ".join(palavras))]
        t_norm, p_norm = _norm(texto), {_norm(p) for p in palavras}
        temas += ["d:" + f for f in desc if _bate(f, t_norm, p_norm)]
        if temas:
            sem[k] = [str(a.get("titulo") or "")[:200], link, a.get("revista") or "", int(a.get("estrelas") or 1),
                      float(a.get("pontos") or 0), round(agora), temas]
    for k in [k for k, v in sem.items() if agora - v[5] > SEMANA_DIAS * 86400]:
        del sem[k]
    # por tema, so os de mais estrelas: o resto sai (o estado nao cresce)
    manter = set()
    por_tema = {}
    for k, v in sem.items():
        for t in v[6]:
            por_tema.setdefault(t, []).append((v[4], v[5], k))
    for t, lst in por_tema.items():
        manter.update(k for _, _, k in sorted(lst, reverse=True)[:SEMANA_POR_TEMA])
    for k in [k for k in sem if k not in manter]:
        del sem[k]


def _semana_por_nome(grupo):
    """{nome exibido do tema: [(titulo, link, revista, estrelas)]}, mais estrelas primeiro."""
    saida = {}
    for v in (grupo.get("semana") or {}).values():
        for t in v[6]:
            nome = _nome_da_chave(grupo, t)
            if nome:
                saida.setdefault(nome, []).append(v)
    return {n: [(v[0], v[1], v[2], v[3]) for v in sorted(lst, key=lambda v: (-v[4], -v[5]))[:SEMANA_POR_TEMA]]
            for n, lst in saida.items()}


def _chave(link):
    return hashlib.sha1((link or "").encode()).hexdigest()[:12]


FOLGA_DIAS = 3     # a marca "ja contado" some 3 dias depois de o item sair da fonte


def _registrar(grupo, itens, agora):
    """Conta os temas de cada item novo no dia de hoje. Fica guardado so:
    dias[AAAA-MM-DD] = {"n": itens, "t": {numero do assunto: itens}} e uma marca
    curta por item ainda presente (para nao contar duas vezes)."""
    dias, contados = grupo.setdefault("dias", {}), grupo.setdefault("contados", {})
    frases, desc = grupo.setdefault("frases", {}), grupo.setdefault("descobertos", {})
    hoje = time.strftime("%Y-%m-%d", time.gmtime(agora - 3 * 3600))
    for item in itens:
        link, texto = item[0], item[1]
        palavras = item[2] if len(item) > 2 else []
        forte = len(item) > 3 and (item[3] or 0) >= 4          # item de 4 ou 5 estrelas
        if not link:
            continue
        chave = _chave(link)
        if chave not in contados:
            dia = dias.setdefault(hoje, {"n": 0, "t": {}})
            dia["n"] += 1
            chaves_item = []
            for nome in assuntos(sem_citacao(texto) + " " + " ".join(palavras or [])):
                k = _id(nome)
                dia["t"][k] = dia["t"].get(k, 0) + 1
                chaves_item.append(k)
            texto = sem_citacao(texto)
            t_norm, p_norm = _norm(texto), {_norm(p) for p in palavras or []}
            for f in _candidatas(texto, palavras):
                por_dia = frases.setdefault(f, {})
                por_dia[hoje] = por_dia.get(hoje, 0) + 1
            for f in desc:
                if _bate(f, t_norm, p_norm):
                    dia["t"]["d:" + f] = dia["t"].get("d:" + f, 0) + 1
                    chaves_item.append("d:" + f)
            if forte:                                  # quantos itens de 4-5 estrelas o tema teve no dia
                e = dia.setdefault("e", {})
                for k in chaves_item:
                    e[k] = e.get(k, 0) + 1
        contados[chave] = round(agora)
    for k in [k for k, v in contados.items() if agora - v > FOLGA_DIAS * 86400]:
        del contados[k]


def _contar(grupo, agora):
    """(lista, total em 2 anos, total em 30 dias, ha tendencia?).
    lista = [(assunto, itens em 2 anos, itens em 30 dias, seta, serie semanal, artigos da semana)]."""
    dias = grupo.setdefault("dias", {})

    def dia(atras):
        return time.strftime("%Y-%m-%d", time.gmtime(agora - 3 * 3600 - atras * 86400))
    corte, recente = dia(JANELA_DIAS), dia(RECENTE_DIAS)
    semanas = grupo.setdefault("semanas", {})
    for m, v in (grupo.pop("meses", None) or {}).items():   # v123 guardava por mes: vira a 1a semana do mes
        semanas.setdefault(_segunda(m + "-01"), v)
    for d in [d for d in dias if d < corte]:          # passou de 6 meses: soma na semana e apaga o dia
        w = semanas.setdefault(_segunda(d), {"n": 0, "t": {}})
        w["n"] += dias[d]["n"]
        for k, c in dias[d]["t"].items():
            w["t"][k] = w["t"].get(k, 0) + c
        del dias[d]
    limite = _segunda(dia(HISTORICO_SEMANAS * 7))
    for w in [w for w in semanas if w < limite]:
        del semanas[w]
    semestre, mes, total, total_mes = {}, {}, 0, 0
    for v in semanas.values():                        # 2 anos = semanas antigas + dias recentes
        total += v["n"]
        for i, c in v["t"].items():
            nome = _nome_da_chave(grupo, i)
            if nome:
                semestre[nome] = semestre.get(nome, 0) + c
    sete, fortes = {}, {}
    for d, v in dias.items():
        for i, c in (v.get("e") or {}).items():         # dias = ultimos 6 meses
            nome = _nome_da_chave(grupo, i)
            if nome:
                fortes[nome] = fortes.get(nome, 0) + c
        total += v["n"]
        if d > recente:
            total_mes += v["n"]
        for i, c in v["t"].items():
            nome = _nome_da_chave(grupo, i)
            if nome is None:
                continue
            semestre[nome] = semestre.get(nome, 0) + c
            if d > recente:
                mes[nome] = mes.get(nome, 0) + c
            if d > dia(7):
                sete[nome] = sete.get(nome, 0) + c       # total real da semana (a lista guarda so os 10 melhores)
    # seta: a fatia do assunto no ultimo mes comparada com a fatia no resto dos 2 anos
    tendencia = bool(dias) and (min(dias) <= dia(60) or bool(semanas)) and total_mes > 0
    series = _series(grupo, agora)
    semana = _semana_por_nome(grupo)
    lista = []
    for nome, c in semestre.items():
        c30, seta = mes.get(nome, 0), ""
        if tendencia and total > total_mes:
            fatia_mes, fatia_resto = c30 / total_mes, (c - c30) / (total - total_mes)
            if c30 >= 3 and fatia_mes > fatia_resto * 1.3:
                seta = "▲"
            elif c - c30 >= 3 and fatia_mes < fatia_resto * 0.7:
                seta = "▼"
        lista.append((nome, c, c30, seta, series.get(nome), semana.get(nome) or [], sete.get(nome, 0),
                      fortes.get(nome, 0)))
    lista.sort(key=lambda x: (-x[1], x[0]))
    return lista[:MAXIMO], total, total_mes, tendencia

# v153: na pagina de temas de ARTIGOS os nomes aparecem em ingles (a contagem segue pelo nome em portugues,
# entao o historico nao se perde); Pos-docs e Oportunidades continuam em portugues
EM_INGLES = {
    "Magnetismo curvilíneo": "Curvilinear magnetism",
    "Superfícies curvas e potencial de da Costa": "Curved surfaces and the da Costa potential",
    "Buracos de minhoca e geometria efetiva": "Wormholes and effective geometry",
    "Cavity magnonics": "Cavity magnonics",
    "Mágnons / ondas de spin": "Magnons / spin waves",
    "Spintrônica": "Spintronics",
    "Spin caloritrônica": "Spin caloritronics",
    "Antiferromagnetos / altermagnetos": "Antiferromagnets / altermagnets",
    "Ressonância magnética (FMR, EPR, RMN)": "Magnetic resonance (FMR, EPR, NMR)",
    "Magnetoimpedância (GMI)": "Magnetoimpedance (GMI)",
    "YIG / granadas": "YIG / garnets",
    "Skyrmions, paredes de domínio, vórtices": "Skyrmions, domain walls, vortices",
    "Memórias e junções túnel (MTJ, MRAM)": "Memories and tunnel junctions (MTJ, MRAM)",
    "Nanomagnetismo e nanoestruturas": "Nanomagnetism and nanostructures",
    "Magnetismo (geral)": "Magnetism (general)",
    "Magnetismo": "Magnetism",
    "Materiais 2D / van der Waals": "2D / van der Waals materials",
    "Materiais quânticos e topológicos": "Quantum and topological materials",
    "Supercondutividade": "Superconductivity",
    "Informação e computação quântica": "Quantum information and computing",
    "Sensores quânticos, NV, magnetometria": "Quantum sensing, NV centers, magnetometry",
    "Computação neuromórfica / memristores": "Neuromorphic computing / memristors",
    "Dinâmica ultrarrápida / THz": "Ultrafast dynamics / THz",
    "Magneto-ótica": "Magneto-optics",
    "Fotônica, ótica e plasmônica": "Photonics, optics and plasmonics",
    "Filmes finos e crescimento": "Thin films and growth",
    "Nanofabricação e dispositivos": "Nanofabrication and devices",
    "Ferroelétricos e multiferroicos": "Ferroelectrics and multiferroics",
    "Óxidos e perovskitas": "Oxides and perovskites",
    "Semicondutores": "Semiconductors",
    "Simulação, DFT e micromagnetismo": "Simulation, DFT and micromagnetics",
    "IA e aprendizado de máquina": "AI and machine learning",
    "Raios X, síncrotron e nêutrons": "X-rays, synchrotron and neutrons",
    "Baixas temperaturas e criogenia": "Low temperatures and cryogenics",
    "Energia (baterias, solar, hidrogênio)": "Energy (batteries, solar, hydrogen)",
    "Biomedicina e saúde": "Biomedicine and health",
    "Física estatística e sistemas complexos": "Statistical physics and complex systems",
    "Altas energias, astro e cosmologia": "High energy, astrophysics and cosmology",
    "Anisotropia e exchange bias": "Anisotropy and exchange bias",
    "Dzyaloshinskii-Moriya e magnetismo quiral": "Dzyaloshinskii-Moriya and chiral magnetism",
    "Frustração, spin ice e líquidos de spin": "Frustration, spin ice and spin liquids",
    "Torque spin-órbita e chaveamento": "Spin-orbit torque and switching",
    "Orbitrônica": "Orbitronics",
    "Magnetorresistência e spin valves": "Magnetoresistance and spin valves",
    "Efeitos Hall (anômalo, topológico, quântico)": "Hall effects (anomalous, topological, quantum)",
    "Magnetocalórico": "Magnetocaloric effect",
    "Magnetoelástico e ondas acústicas": "Magnetoelastic effects and acoustic waves",
    "Ímãs permanentes e ferritas": "Permanent magnets and ferrites",
    "Ligas de Heusler e ligas magnéticas": "Heusler and magnetic alloys",
    "Manganitas e magnetorresistência colossal": "Manganites and colossal magnetoresistance",
    "Terras raras": "Rare earths",
    "Magnetismo molecular e MOFs": "Molecular magnetism and MOFs",
    "Ferrofluidos e nanopartículas magnéticas": "Ferrofluids and magnetic nanoparticles",
    "Micro-ondas, RF e cavidades": "Microwaves, RF and cavities",
    "Transporte elétrico": "Electrical transport",
    "Fônons e transporte térmico": "Phonons and thermal transport",
    "Termoeletricidade": "Thermoelectricity",
    "Interfaces e heteroestruturas": "Interfaces and heterostructures",
    "Rashba e acoplamento spin-órbita": "Rashba and spin-orbit coupling",
    "Fortemente correlacionados e muitos corpos": "Strongly correlated and many-body systems",
    "Transições de fase e criticalidade": "Phase transitions and criticality",
    "Fase de Berry e geometria": "Berry phase and geometry",
    "Microscopia (STM, AFM, MFM, TEM)": "Microscopy (STM, AFM, MFM, TEM)",
    "Espectroscopia (Raman, IR, Brillouin)": "Spectroscopy (Raman, IR, Brillouin)",
    "Pontos quânticos e nanocristais": "Quantum dots and nanocrystals",
    "Optoeletrônica e éxcitons": "Optoelectronics and excitons",
    "Ótica quântica e emaranhamento": "Quantum optics and entanglement",
    "Átomos frios e íons aprisionados": "Cold atoms and trapped ions",
    "Matéria mole, polímeros e coloides": "Soft matter, polymers and colloids",
    "Biofísica": "Biophysics",
    "Fluidos e turbulência": "Fluids and turbulence",
    "Dinâmica não linear, caos e sólitons": "Nonlinear dynamics, chaos and solitons",
    "Física de plasmas": "Plasma physics",
    "Física médica e radiação": "Medical physics and radiation",
    "Geofísica e paleomagnetismo": "Geophysics and paleomagnetism",
    "Clima, ambiente e sustentabilidade": "Climate, environment and sustainability",
    "Engenharia": "Engineering",
    "Química": "Chemistry",
    "Inovação e transferência de tecnologia": "Innovation and technology transfer",
    "Gestão e administração": "Management and administration",
    "Física nuclear e de partículas": "Nuclear and particle physics",
    "Software, dados e computação": "Software, data and computing",
    "Cooperação internacional": "International cooperation",
    "Ensino e divulgação": "Teaching and outreach",
}


def _em_ingles(resultado):
    lista, total, total_mes, tendencia = resultado
    lista = [(EM_INGLES.get(x[0], x[0]),) + tuple(x[1:]) for x in lista]
    lista.sort(key=lambda x: (-x[1], x[0]))
    return lista, total, total_mes, tendencia


def atualizar(estado, artigos, entradas):
    """Registra os artigos lidos das revistas e os itens de Oportunidades e devolve
    {"artigos": (lista, total, tendencia), "oportunidades": (...)}."""
    agora = time.time()
    dados = estado.setdefault("_recorrentes", {})
    if dados.get("formato") != 2 and dados.get("versao") != VERSAO:
        dados.clear()                            # formato antigo com outra lista: nao da para converter
        dados.update({"versao": VERSAO, "artigos": {}, "posdoc": {}, "oportunidades": {}})
    _migrar(dados)                               # depois disso, mudar a lista de assuntos nao apaga nada
    dados["versao"] = VERSAO
    _registrar(dados["artigos"], [(a.get("link"), f"{a.get('titulo', '')} {a.get('descricao', '')}",
                                   a.get("palavras") or [], a.get("estrelas") or 1) for a in artigos], agora)
    posdoc, oport, vagas_pd, vagas_op = [], [], [], []
    for e in entradas:
        if e.get("aba") != "oportunidades":
            continue
        sobre = ""
        for rotulo, valor in (e.get("registro") or {}).get("campos") or []:
            if rotulo == "Do que se trata" and isinstance(valor, str):
                sobre = valor
        texto = f"{e.get('titulo', '')} {e.get('descricao', '')} {sobre}"
        # v170: num site institucional sem filtro (FACEPE) as "palavras-chave" sao categorias do site
        # ("Ultimas Noticias", "Estudante"): nao contam como tema; o texto da noticia continua contando
        kw = [] if e.get("sem_filtro") else (e.get("registro") or {}).get("kw") or []
        (posdoc if e_posdoc(e) else oport).append((e.get("link"), texto, kw, e.get("estrelas") or 1))
        (vagas_pd if e_posdoc(e) else vagas_op).append({
            "link": e.get("link"), "titulo": e.get("titulo"), "descricao": texto, "palavras": kw,
            "revista": e.get("etiqueta") or e.get("feed") or "", "estrelas": e.get("estrelas") or 1,
            "pontos": e.get("pontos") or 0})
    _registrar(dados["posdoc"], posdoc, agora)
    _registrar(dados["oportunidades"], oport, agora)
    for nome, itens in (("artigos", artigos), ("posdoc", vagas_pd), ("oportunidades", vagas_op)):
        try:
            _semana(dados[nome], itens, agora)        # itens da ultima semana por tema (somem em 7 dias)
        except Exception as exc:                 # noqa: BLE001
            print(f"[TEMAS] lista da semana falhou em {nome}: {exc}")
    for nome in ("artigos", "posdoc", "oportunidades"):
        try:
            _descobrir(dados[nome], nome, agora)
        except Exception as exc:                 # noqa: BLE001 - temas nunca derrubam a rodada
            print(f"[TEMAS] descoberta falhou em {nome}: {exc}")
    return {"artigos": _em_ingles(_contar(dados["artigos"], agora)),
            "posdoc": _contar(dados["posdoc"], agora),
            "oportunidades": _contar(dados["oportunidades"], agora)}


_POSDOC = re.compile(r"post-?doc|pos-?doc|pos-?doutor|postdoctoral|bolsa de pd\b|\bpdj\b|\bpds\b")


def e_posdoc(e):
    """Vaga de pos-doc (pela etiqueta da aba ou pelo titulo)."""
    return "pós-doc" in (e.get("etiqueta") or "").lower() or bool(_POSDOC.search(_norm(e.get("titulo"))))
