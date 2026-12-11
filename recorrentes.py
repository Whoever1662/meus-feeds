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
import json
import re
import time
import unicodedata

JANELA_DIAS = 183      # 6 meses
RECENTE_DIAS = 30
MAXIMO = 120     # mostra todos os assuntos que apareceram

# Vocabulario generico, usado quando o secret MEUS_SEGREDOS nao traz "assuntos".
# A lista de verdade (com os assuntos de interesse) fica no secret:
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

# versao antiga da contagem (lista anterior, guardada no secret): preserva o historico
_HASH_DA_VERSAO_5 = "81317cf979"


def configurar(lista=None, gerais=None):
    """Define o vocabulario (do secret, se houver) e recalcula as expressoes."""
    global ASSUNTOS, _ASSUNTOS_RE, _INDICE, _GERAIS, VERSAO
    ASSUNTOS = [(str(n), str(p)) for n, p in (lista or ASSUNTOS_PADRAO)]
    _ASSUNTOS_RE = [(nome, re.compile(p)) for nome, p in ASSUNTOS]
    _INDICE = {nome: i for i, (nome, _) in enumerate(ASSUNTOS)}
    _GERAIS = {str(g): set(map(str, esp or [])) for g, esp in (gerais or {}).items()}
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
