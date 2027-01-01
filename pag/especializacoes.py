"""v161: Fisica > Especializacoes. Lista curada (especializacoes.yml, na raiz do repositorio) com marcadores
de preco, carga horaria, duracao, EAD, TCC, instituicao e inscricao, separada sozinha em grupos pelo filtro do
Diego (100% EAD, 360 h, cerca de 6 meses), mais os editais novos achados nas paginas oficiais monitoradas
(feed "Especializacoes - editais oficiais", aba especializacoes).

Cores dos marcadores (as mesmas variaveis da paleta, cada uma com um so sentido):
  esp-m ok      cor principal: bate com o seu filtro (100% EAD, 360 h, ate 6 meses, gratuito, inscricao aberta)
  esp-m fora    cinza neutro (nao o cinza de lido): fica fora do filtro ou e so informacao
  esp-m aviso   vermelho de aviso: falta confirmar no edital ou prazo curto
Os nomes de uma parte ficam visiveis nas outras: o paginas.py os compartilha ao importar."""
import datetime
import hashlib
import re
from urllib.parse import urlsplit
from pathlib import Path

import yaml

ARQ_ESPECIALIZACOES = Path(__file__).resolve().parent.parent / "especializacoes.yml"

GRUPOS_ESP = [
    ("filtro", "No seu filtro: 100% EAD, 360 h e até 6 meses",
     "EAD confirmado na página oficial, carga de 360 h (o mínimo de uma especialização) e dá para terminar em até 6 meses."),
    ("quase", "Quase: falta confirmar o EAD ou a carga horária",
     "360 h e 6 meses, mas a página oficial deixa dúvida sobre atividade presencial ou não diz a carga horária."),
    ("publicas", "Gratuitas, em instituições públicas, 100% EAD",
     "Entram por edital, com turma de tempos em tempos. Nenhuma tem inscrição aberta agora; a próxima é acompanhada."),
    ("publicas_conf", "Gratuitas, em instituições públicas, EAD a confirmar",
     "O edital fala em polo de apoio presencial ou em encontros possíveis sem dizer se são obrigatórios. "
     "Leia o edital da próxima turma antes de se inscrever."),
    ("longas", "Particulares mais longas ou acima de 360 h",
     "100% EAD, mas com mais de 360 h ou mais de 6 meses."),
]
# v162: paginas oficiais lidas pelo feed "Especializacoes - editais oficiais" (texto da pagina)
FONTES_VIGIA_ESP = ("IFMG (EAD), IFSC, DEaD/UERN, UFRPE EAD, UVA (UAB), UEPA (UAB), UFCA (CEAD), IFFar, "
                    "IF Sertão PE, UFRB (Ciência é 10!), UNIFAL, Unesp (CDeP3) e UFPA (NITAE)")
_AREA_ESP = {"fisica": "Física", "ciencias": "Ciências", "matematica": "Matemática", "astronomia": "Astronomia",
             "quimica": "Química", "correlata": "Área correlata"}


def ler_especializacoes(arq=None):
    """Le o especializacoes.yml; arquivo ausente ou quebrado vira lista vazia (o site nao cai por isso)."""
    try:
        dados = yaml.safe_load(Path(arq or ARQ_ESPECIALIZACOES).read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError) as exc:
        print(f"[ESPECIALIZACOES] não consegui ler o especializacoes.yml: {exc}")
        return {"cursos": [], "links": []}
    cursos = [c for c in dados.get("cursos") or [] if isinstance(c, dict) and c.get("curso") and url_segura(c.get("url"))
              and igc_ok(c)]
    # v163: a lista de cortados saiu do site e do repositorio (fica so no relatorio em PDF)
    return {"cursos": cursos,
            "links": [l for l in dados.get("links") or [] if isinstance(l, dict) and url_segura(l.get("url"))]}


def publica_gratis(c):
    """Instituicao publica e curso gratuito (custo 0)."""
    return c.get("tipo") == "publica" and c.get("custo") == 0


def igc_ok(c):
    """Regra do Diego (19/12/2026): so instituicoes com IGC 4 ou 5; IGC 3 so se for conhecida no pais inteiro.
    v162: publica e gratuita entra sem corte de IGC (Diego, 19/12/2026)."""
    if publica_gratis(c):
        return True
    igc = c.get("igc") if isinstance(c.get("igc"), dict) else {}
    try:
        nota = int(igc.get("nota"))
    except (TypeError, ValueError):
        return False
    return nota >= 4 or (nota == 3 and bool(igc.get("nacional")))


def _data_esp(txt):
    try:
        return datetime.date.fromisoformat(str(txt))
    except (TypeError, ValueError):
        return None


def _meses(c):
    m = c.get("meses")
    if isinstance(m, (list, tuple)) and m and all(isinstance(x, (int, float)) for x in m):
        return int(min(m)), int(max(m))
    return None


def grupo_esp(c):
    """Grupo do curso pelo filtro: 100% EAD, 360 h, ate 6 meses."""
    carga, meses = c.get("carga_horaria"), _meses(c)
    cabe = (carga in (None, 360)) and (meses is None or meses[0] <= 6)
    if c.get("tipo") == "publica":
        return "publicas" if c.get("ead") == "sim" else "publicas_conf"
    if cabe and c.get("ead") == "sim" and carga == 360 and meses:
        return "filtro"
    if cabe:
        return "quase"
    return "longas"


def _inscricao_esp(c, hoje_=None):
    """(texto, classe) da inscricao: continua, aberta ate, abre em, encerrada em, sem edital."""
    h = hoje_ or hoje()
    ins = c.get("inscricao")
    if ins == "continua":
        return "Matrícula contínua", "ok"
    if isinstance(ins, dict):
        ini, fim = _data_esp(ins.get("inicio")), _data_esp(ins.get("fim"))
        if ini and h < ini:
            return f"Inscrições abrem em {ini:%d/%m/%Y}", "ok"
        if fim and h <= fim:
            dias = (fim - h).days
            falta = "termina hoje" if dias == 0 else "falta 1 dia" if dias == 1 else f"faltam {dias} dias"
            return f"Inscrições abertas até {fim:%d/%m/%Y} · {falta}", "aviso" if dias <= 7 else "ok"
        if fim:
            return f"Inscrições encerradas em {fim:%d/%m/%Y}", "fora"
    return "Sem edital aberto", "fora"


def _marcas_esp(c):
    """Lista de (texto, classe, dica) dos marcadores do cartao."""
    marcas = []
    igc = c.get("igc") or {}
    if igc.get("nota") is not None:
        ano = f" ({igc['ano']})" if igc.get("ano") else ""
        dica = f"Índice Geral de Cursos do MEC. Fonte: {igc.get('fonte') or 'não informada'}"
        dica = dica if igc.get("fonte") else "Índice Geral de Cursos do MEC"
        if int(igc["nota"]) >= 4:
            marcas.append((f"IGC {igc['nota']}{ano}", "ok", dica))
        elif publica_gratis(c):
            marcas.append((f"IGC {igc['nota']}{ano}", "fora", dica + ". Pública e gratuita: não passa pelo corte de IGC."))
        else:
            marcas.append((f"IGC {igc['nota']}{ano}", "fora", dica))
    elif publica_gratis(c):
        marcas.append(("IGC não exigido · pública", "fora",
                       igc.get("fonte") or "Pública e gratuita: não passa pelo corte de IGC (IGC não encontrado)."))
    custo = c.get("custo")
    if custo == 0:
        marcas.append(("Gratuito", "ok", c.get("custo_texto") or ""))
    elif isinstance(custo, (int, float)):
        valor = f"{custo:,.0f}".replace(",", ".")
        marcas.append((c.get("custo_marca") or f"R$ {valor} no total", "fora", c.get("custo_texto") or ""))
    else:
        marcas.append(("Preço não informado", "fora", c.get("custo_texto") or ""))
    carga = c.get("carga_horaria")
    if carga == 360:
        marcas.append(("360 h", "ok", "o mínimo de uma especialização lato sensu"))
    elif isinstance(carga, (int, float)) and carga > 360:
        marcas.append((f"{int(carga)} h · acima de 360", "fora", ""))
    elif isinstance(carga, (int, float)):
        marcas.append((f"{int(carga)} h · não vale como especialização", "aviso", "especialização exige 360 h ou mais"))
    else:
        marcas.append(("Carga horária não informada", "aviso", ""))
    meses = _meses(c)
    if meses:
        txt = f"{meses[0]} meses" if meses[0] == meses[1] else f"{meses[0]} a {meses[1]} meses"
        marcas.append((txt if meses[0] <= 6 else f"Longo · {txt}", "ok" if meses[0] <= 6 else "fora",
                       "tempo mínimo e máximo para concluir" if meses[0] != meses[1] else ""))
    else:
        marcas.append(("Duração não informada", "fora", ""))
    if c.get("ead") == "sim":
        marcas.append(("100% EAD", "ok", c.get("ead_nota") or ""))
    else:
        marcas.append(("EAD a confirmar", "aviso", c.get("ead_nota") or ""))
    tcc = {"sim": "Com TCC", "nao": "Sem TCC", "opcional": "TCC opcional"}.get(c.get("tcc"), "TCC não informado")
    marcas.append((tcc, "fora", "alguns editais só pontuam especialização com TCC"))
    if c.get("restricao"):
        marcas.append((c["restricao"], "aviso", c.get("publico") or ""))
    return marcas



# ---------------------------------------------------------------- v163: cursos da lista viram itens do site
# Cada curso da lista conferida com inscricao aberta, abrindo ou continua vira uma entrada do site (aba
# especializacoes), com Seguir, Ocultar, lido, +N, ficha, calendario e feed como os outros itens. Curso com edital
# encerrado sai da lista (vai para um bloco fechado, "Edital encerrado"), a nao ser que a vigia ou o Google
# Noticias tragam o edital novo dele: ai os dois viram um cartao so, com o prazo do edital novo.
_NIVEL_ESP = {5: "total", 4: "alto", 3: "médio", 2: "baixo", 1: "baixo"}
_TOKENS_ESP = ("fisica", "ciencias", "matematica", "astronomia", "quimica", "natureza", "terra", "oceanica",
               "computacional", "modelagem", "estatistica", "divulgacao", "10", "tendencias", "metodologias")
FUSO_ESP = datetime.timezone(datetime.timedelta(hours=-3))


def _sa(t):
    import unicodedata
    return unicodedata.normalize("NFKD", str(t or "")).encode("ascii", "ignore").decode().lower()


def _tokens(t):
    t = _sa(t).replace("ciencia ", "ciencias ").replace("ciencia,", "ciencias,")
    return {w for w in _TOKENS_ESP if re.search(r"(?<![a-z0-9])" + re.escape(w) + r"(?![a-z0-9])", t)}


def _dominio(url):
    host = urlsplit(url or "").netloc.lower().removeprefix("www.")
    partes = host.split(".")
    if re.search(r"\.[a-z]{2}\.gov\.br$", host):
        return ".".join(partes[-4:])
    if re.search(r"\.(?:edu|gov|com|org|net)\.br$", host):
        return ".".join(partes[-3:])
    return ".".join(partes[-2:])


def id_esp(c):
    return "esp-" + hashlib.sha1(f"{c.get('url')}|{c.get('curso')}".encode("utf-8")).hexdigest()[:12]


def estado_inscricao(c, h=None):
    """continua | abre | aberta | encerrada | sem_edital."""
    h = h or hoje()
    ins = c.get("inscricao")
    if ins == "continua":
        return "continua"
    if isinstance(ins, dict):
        ini, fim = _data_esp(ins.get("inicio")), _data_esp(ins.get("fim"))
        if ini and h < ini:
            return "abre"
        if fim and h <= fim:
            return "aberta"
        if fim:
            return "encerrada"
    return "sem_edital"


def encaixe_esp(c):
    """(estrelas 1 a 5, motivos): quanto o curso bate com o filtro do Diego (100% EAD, 360 h, ate 6 meses,
    gratuito ou barato, Fisica). E a barra de afinidade do cartao."""
    n, mot = 0, []
    if c.get("ead") == "sim":
        n, mot = n + 1, mot + ["100% EAD"]
    if c.get("carga_horaria") == 360:
        n, mot = n + 1, mot + ["360 h"]
    m = _meses(c)
    if m and m[0] <= 6:
        n, mot = n + 1, mot + [f"{m[0]} meses"]
    custo = c.get("custo")
    if custo == 0:
        n, mot = n + 1, mot + ["gratuito"]
    elif isinstance(custo, (int, float)) and custo <= 1500:
        n, mot = n + 1, mot + ["até R$ 1.500"]
    if c.get("area") == "fisica":
        n, mot = n + 1, mot + ["Física"]
    if c.get("restricao"):
        n -= 1
    return max(1, min(5, n)), mot


def _ts(d, fim=False):
    return datetime.datetime(d.year, d.month, d.day, 23 if fim else 12, 59 if fim else 0, tzinfo=FUSO_ESP).timestamp()


def _registro_esp(c):
    inst, sig = c.get("instituicao") or "", c.get("sigla") or ""
    if sig and _sa(sig.split()[0]) not in _sa(inst):
        inst = f"{inst} ({sig})" if inst else sig       # v163: a busca acha "faveni", "unyleya"...
    campos = [("Instituição", inst)]
    if c.get("uf"):
        campos.append(("Local", c["uf"]))
    campos.append(("Tipo", "pública" if c.get("tipo") == "publica" else "particular"))
    area = _AREA_ESP.get(c.get("area"))
    if area:
        campos.append(("Área", area))
    if c.get("carga_horaria"):
        campos.append(("Carga horária", f"{int(c['carga_horaria'])} h"))
    m = _meses(c)
    if m:
        campos.append(("Duração", f"{m[0]} meses" if m[0] == m[1] else f"{m[0]} a {m[1]} meses"))
    if c.get("custo_texto"):
        campos.append(("Preço", c["custo_texto"]))
    if c.get("ead_nota"):
        campos.append(("Presença", c["ead_nota"]))
    tcc = {"sim": "com TCC", "nao": "sem TCC", "opcional": "TCC opcional"}.get(c.get("tcc"))
    if tcc:
        campos.append(("TCC", tcc))
    if c.get("publico"):
        campos.append(("Quem pode", c["publico"]))
    if (c.get("igc") or {}).get("fonte"):
        campos.append(("IGC", (f"{c['igc']['nota']} · " if c["igc"].get("nota") else "") + c["igc"]["fonte"]))
    if c.get("edital"):
        campos.append(("Edital", c["edital"]))
    if c.get("previsao"):
        campos.append(("Próxima turma", c["previsao"]))
    if c.get("obs"):
        campos.append(("Observação", c["obs"]))
    return {"campos": [list(x) for x in campos if x[1]]}


def _casa(auto, c):
    """O edital achado pela vigia (ou noticia) e deste curso da lista? Mesmo site (ou sigla no titulo, para o
    Google Noticias) e as palavras do curso batem; titulo sem nome de curso ("UVA abre selecao para oito cursos
    de especializacao") vale para todos os cursos daquele site."""
    titulo = auto.get("titulo") or ""
    if "news.google." in (auto.get("link") or ""):
        sig = c.get("sigla") or ""
        if not sig or not re.search(r"(?<![A-Za-z])" + re.escape(sig.split()[0]) + r"(?![A-Za-z])", titulo):
            return False
    elif _dominio(auto.get("link")) != _dominio(c.get("url")):
        return False
    ta, tc = _tokens(titulo), _tokens(c.get("curso"))
    if not ta:
        return "news.google." not in (auto.get("link") or "")
    return len(ta & tc) >= min(2, len(ta), len(tc))


def especializacoes_no_site(entradas, agora=None):
    """v163: junta a lista conferida com o que a vigia e o Google Noticias trouxeram. Devolve as entradas da
    aba especializacoes ja fundidas (as outras abas passam como estao)."""
    h = hoje()
    cursos = ler_especializacoes()["cursos"]
    autos = [e for e in entradas if e.get("aba") == "especializacoes"]
    resto = [e for e in entradas if e.get("aba") != "especializacoes"]
    novos_editais = {}
    soltos = []
    for a in autos:
        alvos = [c for c in cursos if _casa(a, c)]
        if not alvos:
            soltos.append(a)
            continue
        for c in alvos:
            ant = novos_editais.get(id_esp(c))
            if not ant or ("news.google." in (ant.get("link") or "") and "news.google." not in (a.get("link") or "")):
                novos_editais[id_esp(c)] = a
    # dois avisos do mesmo edital (pagina oficial e Google Noticias): fica o da pagina oficial
    oficiais = [a for a in soltos if "news.google." not in (a.get("link") or "")]
    finais = []
    for a in soltos:
        if "news.google." in (a.get("link") or ""):
            ta = _tokens(a.get("titulo"))
            if any(o.get("_inst") and re.search(r"(?<![A-Za-z])" + re.escape(o["_inst"]) + r"(?![A-Za-z])", a.get("titulo") or "")
                   and len(ta & _tokens(o.get("titulo"))) >= 1 for o in oficiais):
                continue
        finais.append(a)
    lista = []
    for c in cursos:
        k = id_esp(c)
        st = estado_inscricao(c, h)
        novo_ed = novos_editais.get(k)
        if st in ("encerrada", "sem_edital") and not novo_ed:
            continue
        n, mot = encaixe_esp(c)
        ins = c.get("inscricao") if isinstance(c.get("inscricao"), dict) else {}
        ini, fim = _data_esp(ins.get("inicio")), _data_esp(ins.get("fim"))
        e = {"aba": "especializacoes", "etiqueta": "Lista conferida", "feed": "Especializações - lista conferida",
             "guid": k, "titulo": c["curso"], "link": url_segura(c.get("url")), "pontos": n, "estrelas": n,
             "nivel": _NIVEL_ESP[n], "motivos": mot, "ranking_nome": "Encaixe no seu filtro",
             "fim": _ts(fim, True) if st in ("aberta", "abre") and fim else None,
             "inicio": _ts(ini) if st == "abre" and ini else None,
             "registro": _registro_esp(c), "cargos": [], "pci_vagas": "", "pci_formacao": "", "salario_brl": None,
             "descricao_html": "", "publicado": _ts(_data_esp(c.get("conferido")) or h),
             "dias_sem_prazo": 0, "continua": st == "continua", "_esp": c, "_inst": c.get("sigla") or ""}
        if novo_ed:
            e["edital_novo"] = {"titulo": novo_ed.get("titulo"), "link": novo_ed.get("link"),
                                "noticia": "news.google." in (novo_ed.get("link") or "")}
            e["fim"], e["inicio"] = novo_ed.get("fim"), novo_ed.get("inicio")
            e["registro"]["campos"].insert(0, ["Edital novo", novo_ed.get("titulo") or ""])
            if url_segura(novo_ed.get("link")):
                e["registro"]["inscricao"] = [["Ver o edital novo", novo_ed["link"]]]
            e["continua"] = False
            if not e["fim"]:
                e["dias_sem_prazo"] = 7
        lista.append(e)
    return resto + lista + finais


def encerrados_esp(entradas):
    """Cursos da lista com edital encerrado e sem edital novo: so o nome e a proxima turma, num bloco fechado."""
    no_site = {e.get("guid") for e in entradas}
    h = hoje()
    return [c for c in ler_especializacoes()["cursos"]
            if id_esp(c) not in no_site and estado_inscricao(c, h) in ("encerrada", "sem_edital")]


def _card_lista_esp(e):
    """Cartao do curso da lista: o cartao padrao do site (Seguir, Ocultar, lido, ficha, afinidade) com os
    marcadores de preco, carga, duracao, EAD, TCC e IGC."""
    c = e["_esp"]
    marcas = _marcas_esp(c)
    extra = ("<ul class='esp-marcas'>" + "".join(
        f"<li class='esp-m {cl}'" + (f" title='{esc(d)}'" if d else "") + f">{esc(t)}</li>" for t, cl, d in marcas)
        + "</ul>")
    if e.get("edital_novo"):
        en = e["edital_novo"]
        extra += (f"<p class='esp-novo-ed'>{'Notícia' if en.get('noticia') else 'Edital novo'}: "
                  f"<a href='{esc(url_segura(en.get('link')) or '#')}' target='_blank' rel='noopener'>{esc(en.get('titulo') or '')}</a></p>")
    html_ = _card(e)
    i = html_.rfind("<div class='card-acoes'>")
    return html_[:i] + extra + html_[i:] if i > 0 else html_ + extra


def _pts_auto(e):
    """Afinidade estimada pelo titulo de um edital ou noticia sem curso da lista (Fisica, EAD, gratuita)."""
    t = _sa(e.get("titulo"))
    n = 2 + bool(re.search(r"\bfisica\b", t)) + bool(re.search(r"\bead\b|a distancia|online", t)) \
        + bool(re.search(r"gratuit|\buab\b", t))
    return min(5, n)


def _card_auto(e):
    """Edital ou noticia sem curso da lista: afinidade estimada pelo titulo (Fisica, EAD, gratuita)."""
    n = _pts_auto(e)
    e = dict(e, estrelas=n, pontos=n, nivel=_NIVEL_ESP[n], ranking_nome="Encaixe no seu filtro",
             motivos=e.get("motivos") or [])
    return _card(e)



def _ordem_esp(c):
    """Inscricao aberta (ou abrindo) primeiro, depois sem restricao de publico, 100% EAD, o mais barato,
    a menor carga, Fisica antes das outras areas e o mais curto."""
    custo, carga = c.get("custo"), c.get("carga_horaria")
    _, cl = _inscricao_esp(c)
    aberta = c.get("inscricao") != "continua" and cl in ("ok", "aviso")
    return (not aberta, bool(c.get("restricao")), c.get("ead") != "sim", c.get("area") != "fisica",
            custo if isinstance(custo, (int, float)) else 9e9,
            carga if isinstance(carga, (int, float)) else 9e9,
            (_meses(c) or (99, 99))[0], c.get("curso") or "")


def _painel_especializacoes(itens=None, dados=None):
    """Pagina Fisica > Especializacoes (v163): os cursos da lista e os editais novos sao itens do site, com a
    barra de busca e filtros, Seguir, Ocultar, lido e ficha; grupos pelo filtro do Diego; cursos de edital
    encerrado num bloco fechado; checklist antes de se matricular."""
    dados = dados if dados is not None else ler_especializacoes()
    itens = list(itens or [])
    lista = [e for e in itens if e.get("_esp")]
    auto = [e for e in itens if not e.get("_esp")]
    etiquetas = []
    for e in itens:
        if e["etiqueta"] not in etiquetas:
            etiquetas.append(e["etiqueta"])
    novos = sum(1 for e in itens if e.get("novo"))
    chips = [f"<button class='chip ativo' data-et=''>Todos <span class='n'>{len(itens)}</span></button>"]
    if novos:
        chips.append(f"<button class='chip' data-et='novo'>Novos hoje <span class='n'>{novos}</span></button>")
    # v164: lista unica, sem divisao em grupos, da maior afinidade para a menor (pedido do Diego). Com os grupos,
    # a busca e os filtros so pegavam o primeiro grupo (o script le uma lista por pagina).
    # v169 (pedido do Diego): o que e novo vem primeiro, para nao ficar embaixo dos cursos fixos da lista.
    # Ordem: novos de hoje; editais e noticias que a vigia achou; os cursos da lista conferida. Dentro de cada
    # grupo, da maior afinidade para a menor. Continua uma lista so (a busca e os filtros leem uma lista).
    def _grupo(e):
        return 0 if e.get("novo") else (1 if not e.get("_esp") else 2)

    def _chave(e):
        if e.get("_esp"):
            return (_grupo(e), -(e.get("pontos") or 0), _ordem_esp(e["_esp"]), 0)
        return (_grupo(e), -_pts_auto(e), (), e.get("fim") or 9e12)
    ordenados = sorted(lista + auto, key=_chave)
    _NOMES_G = {0: ("divisor novo-div", "Novos hoje"), 1: ("divisor esp-div", "Editais e notícias achados pela vigia"),
                2: ("divisor ant-div", "Cursos da lista conferida")}
    partes, atual = [], None
    for e in ordenados:
        g = _grupo(e)
        if g != atual:
            atual = g
            partes.append(f"<div class='{_NOMES_G[g][0]}'>{_NOMES_G[g][1]}</div>")
        partes.append(_card_lista_esp(e) if e.get("_esp") else _card_auto(e))
    blocos = [("<div class='lista lista-grade esp-lista'>" + "".join(partes) + "</div>")
              if ordenados else "<p class='vazio'>Nenhuma especialização agora.</p>"]
    enc = encerrados_esp(itens)
    fechado = ""
    if enc:
        fechado = ("<details class='esp-fora esp-enc'><summary>Edital encerrado: a vigia avisa quando abrir de novo "
                   f"<span class='qtd'>{len(enc)}</span></summary><ul>"
                   + "".join(f"<li><a href='{esc(url_segura(c.get('url')) or '#')}' target='_blank' rel='noopener'>"
                             f"{esc(c['curso'])}</a> · {esc(c.get('sigla') or c.get('instituicao') or '')}"
                             + (f" · {esc(_inscricao_esp(c)[0])}" if isinstance(c.get('inscricao'), dict) else "")
                             + (f"<br><small>{esc(c['previsao'])}</small>" if c.get("previsao") else "") + "</li>"
                             for c in sorted(enc, key=lambda c: (c.get("area") != "fisica", c.get("curso") or "")))
                   + "</ul></details>")
    checklist = ("<div class='esp-check'><h2>Antes de se matricular</h2><ul>"
                 "<li><b>Credenciamento e IGC:</b> a instituição precisa estar credenciada no MEC para EAD; confira o "
                 "credenciamento e o IGC no <a href='https://emec.mec.gov.br' target='_blank' rel='noopener'>e-MEC</a>.</li>"
                 "<li><b>Carga horária:</b> 360 h ou mais escritas no certificado e no histórico.</li>"
                 "<li><b>TCC:</b> prefira com TCC; alguns editais só pontuam especialização com TCC.</li>"
                 "<li><b>Nome do curso:</b> ligado a Ensino de Física, Ciências ou Educação.</li>"
                 "<li><b>Presença:</b> leia no edital ou no contrato se há prova, encontro ou defesa presencial.</li></ul></div>")
    links = ""
    if dados["links"]:
        links = ("<p class='legenda esp-links'>Onde mais procurar: " + " · ".join(
            f"<a href='{esc(url_segura(l['url']))}' target='_blank' rel='noopener'>{esc(l.get('nome') or l['url'])}</a>"
            for l in dados["links"]) + ".</p>")
    legenda = ("<p class='esp-legenda'>A barra mostra quanto o curso bate com o seu filtro (100% EAD, 360 h, até 6 meses, "
               "gratuito ou barato, Física). Marcadores: <span class='esp-m ok'>azul</span> bate com o filtro · "
               "<span class='esp-m fora'>cinza</span> fica fora dele ou é só informação · "
               "<span class='esp-m aviso'>vermelho</span> falta confirmar</p>"
               + "<p class='legenda esp-vigia'>Os cursos da lista conferida vêm com preço, carga e duração checados na "
                 "página oficial. As públicas gratuitas entram por edital, com turma de tempos em tempos: aqui só as de "
                 "inscrição aberta ou com edital novo; as outras ficam em Edital encerrado, no fim da página. Os editais "
                 "novos vêm das páginas de " + esc(FONTES_VIGIA_ESP) + " e do Google Notícias (resultado, convocação e "
                 "seleção de tutores ficam de fora); confira no edital se é 100% EAD.</p>")
    lista_html = (_ferramentas("especializacoes", itens, etiquetas, chips, ordem_padrao="novos")
                  + "<p class='conta-itens' aria-live='polite'></p>" + "".join(blocos)
                  + "<p class='sem-resultado' hidden>Nada sobrou com esta busca e estes filtros. "
                    "<button class='acao limpar-filtros'>Limpar busca e filtros</button></p>")
    return ("<section class='painel area-fisica' id='p-especializacoes'>" + _nav_area("especializacoes")
            + f"<p class='intro'>{INTRO['especializacoes']}</p>"
            + legenda
            + f"<div class='quadro-lista q-especializacoes'>{lista_html}</div>" + fechado + checklist + links + "</section>")
