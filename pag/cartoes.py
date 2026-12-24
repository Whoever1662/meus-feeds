"""Cartoes e fichas: ficha de cada item (docs/e/), cartao de edital/pos-doc/oportunidade, campos de busca,
Seguindo (fichas dos concursos), paineis de itens e a barra de busca/filtros de cada secao.

Os nomes de uma parte ficam visiveis nas outras: o paginas.py os compartilha ao importar."""
import datetime
import hashlib
import html
import re
import time
import unicodedata as _ud
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

import recorrentes as rec_mod
import resumir


def _agenda(titulo, ts, detalhes=""):
    """Link do Google Agenda com um evento de dia inteiro."""
    dia = dia_de(ts)
    datas = f"{dia:%Y%m%d}/{dia + datetime.timedelta(days=1):%Y%m%d}"
    return ("https://calendar.google.com/calendar/render?action=TEMPLATE"
            f"&text={quote(titulo[:120])}&dates={datas}&details={quote(detalhes[:300])}")


def _nome_pdf(url):
    nome = url.rstrip("/").split("/")[-1].split("?")[0]
    if nome in ("file", "download", "@@download", "view"):
        nome = url.rstrip("/").split("/")[-3] if url.count("/") > 3 else nome
    nome = re.sub(r"\.pdf$", "", unquote(nome), flags=re.I).replace("_", " ").replace("-", " ").replace("+", " ")
    nome = re.sub(r"\s+", " ", nome).strip()
    # v158: nome cru de sistema (SEI 23090.026167 2026 81, hash, numero) vira um nome legivel
    palavras = [w for w in re.findall(r"[A-Za-zÀ-ú]{3,}", nome) if w.upper() not in ("SEI", "PDF", "DOC")]
    if len(palavras) < 2:
        return "Documento do edital (PDF)"
    return nome[:1].upper() + nome[1:70] + " (PDF)"


def _nomes_pdfs(pdfs):
    nomes = [_nome_pdf(u) for u in pdfs]
    rep = {n for n in nomes if nomes.count(n) > 1}
    cont, saida = {}, []
    for u, n in zip(pdfs, nomes):
        if n in rep:
            cont[n] = cont.get(n, 0) + 1
            n = n.replace(" (PDF)", f" {cont[n]} (PDF)")
        saida.append((u, n))
    return saida


def ficha(e, contagem, atualizado):
    """HTML da ficha de um item."""
    reg = e.get("registro") or {}
    campos = dict(resumir.campos_do_registro(reg))
    titulo = e["titulo"]
    fim = e.get("fim")
    topo = (f"<div class='ficha-topo'><a class='voltar' href='../../{rota(_aba_link(e))}'>← {esc(e['etiqueta'])}</a>"
            f"<h1 class='serif'>{esc(titulo)}</h1><div class='linha1'>"
            + (("<span>Notícia de especialização (Google Notícias): confira no edital se é pública, gratuita e 100% EAD</span>"
                if "news.google." in (e.get("link") or "") else
                "<span>Especialização da lista conferida na página oficial</span>" if e.get("_esp") else
                "<span>Edital de especialização, lido na página oficial</span>")
               if e.get("aba") == "especializacoes" else
               f"{afinidade(e['estrelas'], mini=True)}"
            + f"<span>{esc(e['ranking_nome'] if (e.get('nivel') or '').strip() else 'Afinidade')} "
              f"{esc(e['nivel'] if (e.get('nivel') or '').strip() else str(e['estrelas']) + ' de 5')}"
            + (f" · {e['pontos']} pontos" if (e.get('pontos') or 0) > 0 else "") + "</span>")
            + ("<span class='destaque'>DESTAQUE · 5 ESTRELAS</span>" if e["estrelas"] == 5 else "")
            + ("<span class='selo-novo'>NOVO HOJE</span>" if e.get("novo") else "") + selo_publicado(e, longo=True) + "</div></div>")

    # coluna lateral: prazo, botoes, estrelas, documentos
    lado = ["<div class='secao'><h2>Prazo</h2><div class='grande'>"
            + (selo_item(e) or "<span class='prazo nd'>não identificado</span>") + "</div>"]
    if url_segura(e["link"]):
        rot_pag = {"posdocs": "Abrir a página da vaga", "oportunidades": "Abrir a página da oportunidade",
                   "especializacoes": "Abrir a página do curso" if e.get("_esp") else "Abrir o edital",
                   "artigos": "Abrir o artigo"}.get(e.get("aba"), "Abrir a página do edital")
        lado.append(f"<a class='botao bt-oficial' href='{esc(url_segura(e['link']))}' target='_blank' rel='noopener'>{rot_pag} ↗</a>")
    # v138: so links do proprio orgao, de banca ou de site publico; nunca a URL crua no botao
    vistos_insc = set()
    for texto, url in reg.get("inscricao") or []:
        if url_segura(url) and url not in vistos_insc and resumir.link_de_inscricao_ok(url, e["link"]):
            vistos_insc.add(url)
            rot = resumir.rotulo_inscricao(texto)
            lado.append(f"<a class='botao' href='{esc(url_segura(url))}' title='{esc(url)}'>"
                        + (f"Inscrição: {esc(resumir.cortar(rot, 48))}" if rot else "Fazer a inscrição") + "</a>")
            if len(vistos_insc) >= 2:
                break
    if fim:
        lado.append(f"<a class='botao sec' href='{esc(_agenda('Prazo: ' + titulo, fim, e['link']))}'>"
                    "Pôr o prazo no Google Agenda</a>")
    # v158: Seguir tambem na ficha (o mesmo botao dos cartoes; o index.js cuida dele)
    sid = id_seguir(e)
    if sid:
        lado.append(f"<button class='botao sec seguir' data-f='{esc(sid)}'" + ("" if e.get("ficha") else " data-t='o'")
                    + " aria-pressed='false' title='Seguir: o item aparece em Seguindo e na Agenda'>☆ Seguir</button>")
        # v168: Copiar link do edital direto na ficha (o index.js, que esta pagina carrega, cuida do botao)
        if url_segura(e.get("link")):
            lado.append(f"<button class='botao sec copiar' data-href='{esc(url_segura(e['link']))}'>Copiar link do edital</button>")
    lado.append("</div>")
    if e.get("provas"):
        lado.append("<div class='secao' id='provas'><h2>Provas anteriores (PCI)</h2><ul class='provas-ficha'>"
                    + "".join(f"<li><a href='{esc(url_segura(l))}'>{esc(d)}</a><span class='pts'>{esc(o)} · {esc(str(a or ''))}"
                              + (f" · {esc(org)}" if org else "") + "</span></li>"
                              for d, o, a, org, l in e["provas"] if url_segura(l))
                    + f"</ul><p class='legenda'>Busca no PCI: “{esc(e.get('provas_busca', ''))}”.</p></div>")
    if e.get("motivos"):
        lado.append(f"<div class='secao'><h2>Por que afinidade {e['estrelas']} de 5</h2>"
                    "<div class='meta'>" + "".join(f"<span class='tag'>{esc(m)}</span>" for m in e["motivos"])
                    + "</div></div>")
    pdfs = [html.unescape(u) for u in (reg.get("pdfs") or re.findall(r'href="([^"]+)">\[PDF', reg.get("html") or ""))]
    pdfs = [u for u in pdfs if url_segura(u)]
    if pdfs:
        lado.append("<div class='secao'><h2>Documentos</h2><ul>"
                    + "".join(f"<li><a href='{esc(url_segura(u))}'>{esc(n)}</a></li>" for u, n in _nomes_pdfs(pdfs)) + "</ul></div>")

    # coluna principal
    meio = []
    if not campos:
        resumo = e.get("descricao_html") or ""
        resumo = re.sub(r"^(?:\s*<p><b>[^<]*</b> \(-?\d+ pontos\).*?</p>)+", "", resumo, flags=re.S)
        meio.append("<div class='secao'><h2>Resumo</h2>"
                    + (resumo or "<p>Este item ainda não foi lido. O sistema lê aos poucos os que ficaram "
                       "sem resumo; volte depois da próxima atualização.</p>") + "</div>")
    else:
        linhas = []
        for rotulo in DATAS:
            if campos.get(rotulo):
                d = resumir.data_do_campo(reg, rotulo)
                prova = rotulo == "Data da prova"
                if d and rotulo == "Inscrições" and not d[1]:
                    # data solta: e o inicio (ou nao da para saber), nao o prazo final
                    extra = (f"<span class='prazo nd'>início em {data_br(d[0])} · fim não identificado</span>")
                else:
                    extra = selo_prazo(d[0], "em" if prova else "até", "já passou" if prova else "encerrado") if d else ""
                linhas.append(f"<tr><td>{esc(rotulo)}</td><td>{esc(campos[rotulo])}<br>{extra}</td></tr>")
        if linhas:
            meio.append("<div class='secao'><h2>Datas importantes</h2><table class='datas'>"
                        + "".join(linhas) + "</table></div>")
        info = []
        for rotulo, valor in campos.items():
            if rotulo in DATAS or rotulo == "Temas da prova":
                continue
            if isinstance(valor, str) and (len(valor.strip(" .:")) < 4 or valor.rstrip().endswith(":")):
                continue                     # campo que veio vazio ("Pré-Requisitos:")
            if rotulo == "Titulação exigida" and isinstance(valor, str) and e.get("aba") != "farmacia" \
                    and re.search(r"(?i)medicina|resid[eê]ncia m[eé]dica|enfermagem|odontologia|nutri[cç][aã]o",
                                  valor) and not re.search(r"(?i)f[ií]sica", valor):
                continue                     # v158: titulacao de outra area (Medicina) num edital de Fisica
            if rotulo == "Do que se trata" and isinstance(valor, str):
                valor = resumir._sem_titulo(valor, e.get("titulo") or "")   # v157: leitura antiga que repetia o titulo
                if len(valor) < 60:
                    continue
            valor_html = ("<ul>" + "".join(f"<li>{esc(v)}</li>" for v in valor) + "</ul>"
                          if isinstance(valor, list) else esc(valor))
            if rotulo == "Remuneração" and e.get("salario_brl"):
                valor_html += (f"<br><b class='salario-brl'>{esc(e['salario_brl'])}</b> "
                               "<span class='pts'>(câmbio do BCE, aproximado)</span>")
            if rotulo == "Documentos pedidos" and isinstance(valor, str):
                valor_html = "<ul class='docs'>" + "".join(f"<li>{esc(v.strip())}</li>" for v in valor.split(";")) + "</ul>"
            info.append(f"<dt>{esc(rotulo)}</dt><dd>{valor_html}</dd>")
        if info:
            meio.append(f"<div class='secao'><h2>{'Sobre o curso' if e.get('_esp') else 'Sobre a oportunidade' if reg.get('op_v') else 'Sobre a vaga'}</h2><dl>"
                        + "".join(info) + "</dl></div>")
        temas = campos.get("Temas da prova") if e["aba"] in ("concursos", "farmacia", "acompanhando") else None
        if temas:
            lista = temas if isinstance(temas, list) else [t.strip(" .") for t in re.split(r";|\n", temas) if t.strip(" .")]
            lista = [t for t in lista if not resumir.frase_de_regra(t)]  # tira "a prova tera 50 minutos..."
            if lista:
                meio.append("<div class='secao'><h2>Temas da prova</h2><ul class='temas'>"
                            + "".join(f"<li>{esc(t)}</li>" for t in lista) + "</ul></div>")
    meio.append(("<p class='legenda'>Conferido à mão na página oficial do curso ou no edital. " if e.get("_esp") else
                 "<p class='legenda'>Extraído automaticamente da página e dos PDFs do edital. ")
                + "Confira sempre no edital oficial.</p>")
    corpo = (cabecalho("../../", e["aba"], contagem, atualizado) + "<main id='conteudo'>" + topo
             + f"<div class='grade'><div>{''.join(meio)}</div><aside class='lateral'>{''.join(lado)}</aside></div></main>")
    return pagina(titulo, corpo, ["index.js"] if id_seguir(e) else [], raiz="../../")


# ---------------------------------------------------------------- inicio

def _card_compacto(e):
    """Linha curta (aba Hoje): estrelas, titulo, fonte e prazo."""
    org, loc = _orgao_local(e)
    return (f"<div class='card compacto s{e['estrelas']}{' novo' if e.get('novo') else ''}' data-id='{e['guid']}' "
            f"data-s='{e['estrelas']}' data-pts='{e['pontos']}' data-ord='{0 if e.get('sem_filtro') else int(e.get('fim') or 0)}'"
            + attrs_busca(e.get("titulo") or "", org, loc, e.get("etiqueta") or "", " ".join(e.get("motivos") or []))
            + ">"
            "<button class='ocultar' aria-label='Ocultar este item neste navegador' "
            "title='Tirar este item do site (neste navegador)'>✕</button>"
            + afinidade(e["estrelas"], dica=f"afinidade {e['estrelas']} de 5" + (f" · {e['pontos']} pontos" if (e.get("pontos") or 0) > 0 else ""), mini=True)
            + f"<h3><a href='e/{e['guid']}/'>{esc(e['titulo'])}</a></h3>"
            f"<div class='meta'><span class='tag'>{esc(e['etiqueta'])}</span>"
            + selo_publicado(e) + selo_item(e) + "</div>"
            "</div>")


def _cargos_curto(cargos):
    """'PROFESSOR SUBSTITUTO - FÍSICA GERAL' -> 'Física geral'; junta os repetidos."""
    vistos = []
    for c in cargos:
        parte = c.split(" - ", 1)[-1] if " - " in c else c
        parte = parte.strip().capitalize()
        if parte not in vistos:
            vistos.append(parte)
    texto = " · ".join(vistos[:4]) + (f" · +{len(vistos) - 4}" if len(vistos) > 4 else "")
    return "Cargo: " + texto if len(vistos) == 1 else "Cargos: " + texto


def _selo_local(e):
    """Cidade e pais da vaga (pos-doc no exterior), se o resumo achou."""
    local = dict(resumir.campos_do_registro(e.get("registro") or {})).get("Local")
    return f"<span class='tag local'>📍 {esc(local[:60])}</span>" if isinstance(local, str) and local else ""


_ID_OK = re.compile(r"[A-Za-z0-9_-]{1,80}")


def id_seguir(e):
    """v140: o que se segue de um item: a ficha do concurso ou, em oportunidades e pos-docs, o proprio item."""
    k = e.get("ficha") or (e.get("guid") if e.get("aba") in ("oportunidades", "especializacoes") else "")   # v163
    return k if k and _ID_OK.fullmatch(str(k)) else ""




# ---------------------------------------------------------------- v143: indice de busca e filtros
# Cada cartao leva o texto ja normalizado dos campos uteis (titulo, orgao, local, cargos, etiqueta, motivos),
# mais estado, regiao, tipo de vaga e se tem salario. A busca e os filtros do site leem so esses atributos.

_UFS = {"AC": ("Acre", "N"), "AL": ("Alagoas", "NE"), "AP": ("Amapá", "N"), "AM": ("Amazonas", "N"),
        "BA": ("Bahia", "NE"), "CE": ("Ceará", "NE"), "DF": ("Distrito Federal", "CO"), "ES": ("Espírito Santo", "SE"),
        "GO": ("Goiás", "CO"), "MA": ("Maranhão", "NE"), "MT": ("Mato Grosso", "CO"), "MS": ("Mato Grosso do Sul", "CO"),
        "MG": ("Minas Gerais", "SE"), "PA": ("Pará", "N"), "PB": ("Paraíba", "NE"), "PR": ("Paraná", "S"),
        "PE": ("Pernambuco", "NE"), "PI": ("Piauí", "NE"), "RJ": ("Rio de Janeiro", "SE"),
        "RN": ("Rio Grande do Norte", "NE"), "RS": ("Rio Grande do Sul", "S"), "RO": ("Rondônia", "N"),
        "RR": ("Roraima", "N"), "SC": ("Santa Catarina", "S"), "SP": ("São Paulo", "SE"), "SE": ("Sergipe", "NE"),
        "TO": ("Tocantins", "N")}
REGIOES = {"NE": "Nordeste", "N": "Norte", "CO": "Centro-Oeste", "SE": "Sudeste", "S": "Sul",
           "BR": "Nacional", "EX": "Exterior"}


def norm(txt):
    """Sem acento, minusculas, hifen e pontuacao viram espaco (a mesma regra do comum.js)."""
    t = _ud.normalize("NFD", str(txt or ""))
    t = "".join(c for c in t if not _ud.combining(c)).lower()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", t).split())


# nomes mais longos primeiro ("mato grosso do sul" antes de "mato grosso")
_UF_NOMES = sorted(((norm(n), uf) for uf, (n, _) in _UFS.items()), key=lambda x: -len(x[0]))
_UF_SIGLA = re.compile(r"(?:[-/(,]\s*|\b(?:UF|IF|UFR|UE|UNI)\s?|\b(?:SEEC|SEDUC|SEDU|SEE|SES|SESA|SEC|SESAU)\s)(" + "|".join(_UFS) + r")\b|\b(" + "|".join(_UFS) + r")\)?$")
_PAISES = re.compile(r"\b(france|germany|spain|italy|portugal|usa|united states|uk|united kingdom|england|netherlands|"
                     r"switzerland|belgium|sweden|denmark|norway|finland|austria|poland|czech|japan|china|canada|"
                     r"australia|singapore|korea|ireland|israel|chile|argentina|mexico|exterior)\b")


# v157: siglas de instituicao cujo estado nao esta na sigla (ou em que a sigla engana:
# UESC e de Santa Cruz, na Bahia, nao de SC)
_SIGLA_INST = {"UESC": "BA", "UESB": "BA", "UEFS": "BA", "UNEB": "BA", "UFRB": "BA", "UFOB": "BA", "UFSB": "BA",
               "UNIVASF": "PE", "UFAPE": "PE", "UFRPE": "PE", "UFCG": "PB", "UFERSA": "RN", "UFCA": "CE",
               "UNILAB": "CE", "URCA": "CE", "UVA": "CE", "UFRA": "PA", "UFOPA": "PA", "UNIFESSPA": "PA",
               "UFLA": "MG", "UFV": "MG", "UFOP": "MG", "UFSJ": "MG", "UNIFAL": "MG", "UNIFEI": "MG",
               "UFTM": "MG", "UFVJM": "MG", "UFU": "MG", "UFJF": "MG", "UFABC": "SP", "UNICAMP": "SP",
               "UNIFESP": "SP", "UFSCAR": "SP", "UNESP": "SP", "USP": "SP", "ITA": "SP", "UFPEL": "RS",
               "UFSM": "RS", "FURG": "RS", "UNIPAMPA": "RS", "UFCSPA": "RS", "UFFS": "SC", "UTFPR": "PR",
               "UNILA": "PR", "UEM": "PR", "UEL": "PR", "UEPG": "PR", "UNIOESTE": "PR", "UNICENTRO": "PR",
               "UFGD": "MS", "UNB": "DF", "UFG": "GO", "UFCAT": "GO", "UFJ": "GO", "UNIFAP": "AP",
               "UFRR": "RR", "UERR": "RR", "UFAM": "AM", "UEA": "AM", "UFRJ": "RJ", "UFF": "RJ", "UERJ": "RJ",
               "UFRRJ": "RJ", "UNIRIO": "RJ", "UENF": "RJ", "CBPF": "RJ", "UFES": "ES", "UFS": "SE", "UNB": "DF"}
_SIGLA_INST_RE = re.compile(r"\b(" + "|".join(sorted(_SIGLA_INST, key=len, reverse=True)) + r")\b", re.I)


def ufs_de(texto):
    """Estados citados no texto (nome do estado ou sigla: 'UFPE', '- PE', '/PE')."""
    achou = []
    for m in _SIGLA_INST_RE.finditer(str(texto or "")):
        if m.group(1).upper() in ("UVA", "ITA", "UEA", "UEL", "UEM", "UFF", "UFS", "UFU", "UFV") and m.group(1) != m.group(1).upper():
            continue    # palavra comum escrita em minusculas ("uva", "ufs"): so vale a sigla em maiusculas
        uf = _SIGLA_INST[m.group(1).upper()]
        if uf not in achou:
            achou.append(uf)
    texto = _SIGLA_INST_RE.sub(lambda m: m.group(0) if m.group(1).upper() in ("UVA", "ITA", "UEA", "UEL", "UEM", "UFF", "UFS", "UFU", "UFV")
                               and m.group(1) != m.group(1).upper() else " ", str(texto or ""))
    n = " " + norm(texto) + " "
    bruto = str(texto or "").lower()
    for nome, uf in _UF_NOMES:
        # v156: "para" e quase sempre a preposicao; o Para so conta com acento ou como "do/no Para"
        if uf == "PA" and "pará" not in bruto and not re.search(r" (?:do|no|ao) para ", n):
            continue
        if f" {nome} " in n and uf not in achou:
            achou.append(uf)
            n = n.replace(f" {nome} ", " ")
    for m in _UF_SIGLA.finditer(str(texto or "")):
        uf = m.group(1) or m.group(2)
        if uf and uf not in achou:
            achou.append(uf)
    return achou[:3]


def regiao_de(texto, ufs=None):
    ufs = ufs if ufs is not None else ufs_de(texto)
    if ufs:
        return _UFS[ufs[0]][1]
    if _PAISES.search(norm(texto)):
        return "EX"
    return "BR"


_TIPOS_VAGA = [("posdoc", r"pos ?doc|postdoc|post doc|pdj|pds|pnpd|pos doutor"),
               ("bolsa", r"\bbolsa|fellowship|scholarship|\bprograma\b.*\bbolsa"),
               ("substituto", r"substitut|temporari|contrato temporario|\bpss\b|selecao simplificada"),
               ("visitante", r"visitante"),
               ("efetivo", r"efetiv|concurso publico|magisterio superior|professor adjunto|classe a\b|\bebtt\b")]


def tipos_vaga(texto):
    t = norm(texto)
    return [k for k, rx in _TIPOS_VAGA if re.search(rx, t)]


# siglas e nomes que a busca tambem acha (o texto do cartao ganha os dois)
_APELIDOS = [(r"\binstituto federal\b", "if"), (r"\bsubstitut", "subst"), (r"\bprofessor", "prof"),
             (r"\bpos doutor|\bpostdoc|\bpost doc", "posdoc pos doc"), (r"\buniversidade federal\b", "uf")]


def campos_busca(titulo, orgao="", local="", resto="", motivos=""):
    """(qt, qo, q, qm): titulo, orgao, tudo (com estado, regiao e apelidos) e motivos, ja normalizados."""
    todo = " ".join(x for x in (titulo, orgao, local, resto) if x)
    ufs = ufs_de(todo)
    extra = []
    for uf in ufs:
        extra += [uf.lower(), norm(_UFS[uf][0]), norm(REGIOES[_UFS[uf][1]])]
    n = norm(todo)
    for rx, ap in _APELIDOS:
        if re.search(rx, n):
            extra.append(ap)
    return norm(titulo), norm(orgao), " ".join([n] + extra), norm(motivos)


def attrs_busca(titulo, orgao="", local="", resto="", motivos="", tipo_txt=""):
    """Atributos data-* da busca e dos filtros (B2 e B6)."""
    qt, qo, q, qm = campos_busca(titulo, orgao, local, resto, motivos)
    todo = " ".join((titulo, orgao, local, resto))
    ufs = ufs_de(todo)
    reg = regiao_de(todo, ufs)
    tipos = tipos_vaga(tipo_txt or todo)
    return (f" data-qt='{esc(qt)}' data-qo='{esc(qo)}' data-q='{esc(q)}' data-qm='{esc(qm)}'"
            f" data-uf='{' '.join(ufs)}' data-reg='{reg}' data-tipo='{' '.join(tipos)}'")


def _orgao_local(e):
    campos = dict(resumir.campos_do_registro(e.get("registro") or {}))
    org = campos.get("Instituição") or campos.get("Órgão") or e.get("_inst") or ""
    loc = campos.get("Local") or ""
    return (_org_curto(org) if isinstance(org, str) else ""), (loc if isinstance(loc, str) else "")


def _org_curto(org):
    """v156: so o nome da instituicao ('Universidade Federal de Sergipe, através da Pró-Reitoria..., motivada pe'
    -> 'Universidade Federal de Sergipe'); se ainda ficar longo, corta numa palavra inteira com reticencias."""
    org = re.split(r",\s+(?:atrav[eé]s|por meio|por interm[eé]dio|representad|neste ato|no uso|motivad|torna|com sede|"
                   r"situad|inscrit|CNPJ)\b|\s+[-–]\s+(?:CNPJ|torna)\b", org.strip(), maxsplit=1, flags=re.I)[0].strip(" ,;")
    org = re.sub(r"\s+(?:n[º°o]\.?|N[º°o]\.?)$", "", org).strip(" ,;")   # v157: "CNPq nº" -> "CNPq"
    # v158: nome por extenso das agencias vira a sigla (e corrige "Cientifico" sem acento); "CNPq, o CISB e a SAAB"
    # perde os artigos
    org = re.sub(r"Conselho Nacional de Desenvolvimento Cient[ií]fico e Tecnol[oó]gico(?:\s*(?:[-–]\s*|\()CNPq\)?)?",
                 "CNPq", org, flags=re.I)
    org = re.sub(r"Coordena[cç][aã]o de Aperfei[cç]oamento de Pessoal de N[ií]vel Superior(?:\s*(?:[-–]\s*|\()CAPES\)?)?",
                 "CAPES", org, flags=re.I)
    org = re.sub(r"(,|\be)\s+(?:o|a|os|as)\s+(?=[A-ZÀ-Ú])", r"\1 ", org)
    if len(org) > 90:
        org = org[:89].rsplit(" ", 1)[0].rstrip(" ,;") + "…"
    return org


def _tambem_em(e):
    """v149: o mesmo edital achado em outras fontes (ver repetidos.py)."""
    outras = [(f, l) for f, l in (e.get("outras_fontes") or []) if url_segura(l)]
    if not outras:
        return ""
    return ("<p class='tambem'>Também em: " + ", ".join(
        f"<a href='{esc(l)}'>{esc(f or 'outra fonte')}</a>" for f, l in outras[:4]) + "</p>")


def _card(e, sem_estrelas=False):
    """v143: cartao com hierarquia: titulo; orgao e local com o prazo a direita; afinidade pequena e no maximo
    dois selos; motivos numa linha que abre ao tocar; Seguir e Ocultar numa linha de acoes no pe."""
    fim = e.get("fim") or 0
    selos = ("<span class='destaque'>DESTAQUE</span>" if not sem_estrelas and e["estrelas"] == 5 else "")
    selos += "<span class='selo-novo'>NOVO HOJE</span>" if e.get("novo") else ""
    selos += ("<span class='selo-quebrado' title='O link não abre há 2 dias ou mais; o edital pode ter mudado de endereço'>"
              "link fora do ar</span>" if e.get("link_quebrado") else "")   # v149
    sid = id_seguir(e)
    seguir = ""
    if sid:
        seguir = (f"<button class='seguir' data-f='{esc(sid)}'" + ("" if e.get("ficha") else " data-t='o'")
                  + " aria-pressed='false' title='Seguir: o item aparece em Seguindo e na Agenda'>☆ Seguir</button>")
    org, loc = _orgao_local(e)
    ufs = ufs_de(" ".join((e.get("titulo") or "", org, loc)))
    onde = loc or (", ".join(ufs) if ufs else "")
    linha_org = " · ".join(x for x in (org, onde[:60]) if x)
    cargos = e.get("cargos") or []
    attrs = attrs_busca(e.get("titulo") or "", org, loc,
                        " ".join([e.get("etiqueta") or "", " ".join(cargos), e.get("pci_vagas") or "",
                                  e.get("pci_formacao") or ""]), " ".join(e.get("motivos") or []),
                        " ".join([e.get("titulo") or "", e.get("etiqueta") or "", " ".join(cargos)]))
    afin = ("" if sem_estrelas else afinidade(e["estrelas"], e["pontos"] if (e.get("pontos") or 0) > 0 else None, f"{e['ranking_nome']} {e['nivel']}"))
    classe = "doc" if sem_estrelas else f"s{e['estrelas']}"
    sub = (afin + f"<span class='tag tag-et'>{esc(e['etiqueta'])}</span>" + selo_publicado(e)
           + (f"<span class='card-selos'>{selos}</span>" if selos else "")
           + (f"<a class='tag provas' href='e/{e['guid']}/#provas' title='Provas anteriores do mesmo órgão (PCI)'>"
              f"📝 {len(e['provas'])} prova{'s' if len(e['provas']) > 1 else ''}</a>" if e.get("provas") else "")
           + (f"<span class='tag salario' title='convertido pelo câmbio do BCE; valor bruto aproximado'>"
              f"{esc(e['salario_brl'])}</span>" if e.get("salario_brl") else ""))
    return (f"<div class='card v143 {classe}{' novo' if e.get('novo') else ''}{' andam' if e.get('andamento') else ''}' data-id='{e['guid']}' "
            f"data-et='{esc(e['etiqueta'])}' data-grp='{esc(e.get('aba') or '')}' data-s='{0 if sem_estrelas else e['estrelas']}' "
            f"data-pts='{e['pontos']}' data-ord='{0 if e.get('sem_filtro') else int(fim)}' data-visto='{int(e.get('visto') or 0)}'"
            f" data-sal='{1 if e.get('salario_brl') else 0}'{attrs}>"
            f"<h3><a href='e/{e['guid']}/'>{esc(e['titulo'])}</a></h3>"
            + (f"<div class='card-linha'><span class='card-org'>{esc(linha_org)}</span>{selo_item(e)}</div>"
               f"<div class='card-sub'>{sub}</div>" if linha_org else
               f"<div class='card-sub'>{selo_item(e)}{sub}</div>")
            + (f"<div class='cargos'>{esc(_cargos_curto(cargos))}"
               + (f"<span class='pci-vagas'> · {esc(e['pci_vagas'])}</span>" if e.get("pci_vagas") else "")
               + "</div>" if cargos else "")
            + (f"<p class='motivos' tabindex='0' title='Toque para ver todos os motivos'>{esc(' · '.join(e['motivos']))}</p>"
               if e.get("motivos") else "")
            + _tambem_em(e)
            # v168: sem o botao Abrir (o titulo ja abre a ficha); Seguir e Ocultar ficam numa linha curta
            + f"<div class='card-acoes'>{seguir}"
              "<button class='ocultar' aria-label='Ocultar este item neste navegador' "
              "title='Tirar este item do site (neste navegador)'>✕ Ocultar</button></div>"
            + "</div>")


def _com_divisores(ordem, novos):
    """Cartoes com um divisor "Novos hoje" antes dos novos e "Anteriores" depois.
    v158: concurso de inscricao encerrada (em andamento) vai para um grupo proprio no fim."""
    andam = [e for e in ordem if e.get("andamento")]
    abertos = [e for e in ordem if not e.get("andamento")]
    fim = ("<div class='divisor andam-div'>Inscrições encerradas · concurso em andamento</div>"
           + "".join(_card(e) for e in andam)) if andam else ""
    if not novos:
        return "".join(_card(e) for e in abertos) + fim
    return (f"<div class='divisor novo-div'>Novos hoje · {novos}</div>"
            + "".join(_card(e) for e in abertos if e.get("novo"))
            + "<div class='divisor ant-div'>Anteriores</div>" + "".join(_card(e) for e in abertos if not e.get("novo"))
            + fim)


def _bloco_preparo(nome, prep, ficha=False):
    """Topo da subaba: contagem regressiva, programa, topicos para marcar, provas anteriores."""
    if not prep:
        return ""
    partes = []
    etapas = prep.get("etapas") or []
    proxima = next(((t, n) for t, n in etapas if (dia_de(t) - hoje()).days >= 0), None)
    if etapas and (proxima or len(etapas) > 1):
        if proxima:
            dias = (dia_de(proxima[0]) - hoje()).days
            grande = ("<b>Hoje</b>" if dias == 0 else f"<b>{dias}</b>") + \
                     f"<span>{'' if dias == 0 else ('dia até' if dias == 1 else 'dias até')}: {esc(proxima[1])}</span>"
            partes.append(f"<div class='contagem'>{grande}<small>{data_br(proxima[0])}</small></div>")
        else:
            partes.append(f"<div class='contagem sem'><b>✓</b><span>etapas com data já passaram</span>"
                          f"<small>última: {esc(etapas[-1][1])} ({data_br(etapas[-1][0])})</small></div>")
    elif prep.get("prova"):
        dias = (dia_de(prep["prova"]) - hoje()).days
        if dias > 0:
            grande = f"<b>{dias}</b><span>dia{'s' if dias != 1 else ''} até a prova</span>"
        elif dias == 0:
            grande = "<b>Hoje</b><span>é o dia da prova</span>"
        else:
            grande = f"<b>{-dias}</b><span>dia{'s' if dias != -1 else ''} desde a prova</span>"
        partes.append(f"<div class='contagem'>{grande}<small>{data_br(prep['prova'])}"
                      + (f" · {esc(prep['fonte_prova'])}" if prep.get("fonte_prova") else "") + "</small></div>")
    else:
        partes.append("<div class='contagem sem'><b>?</b><span>prova ainda sem data</span>"
                      + ("<small>o edital lido ainda não trouxe datas; a ficha é revista a cada poucos dias</small>"
                         if ficha else
                         "<small>a data aparece quando o edital ou a configuração trouxer a prova</small>") + "</div>")
    lado = []
    if len(etapas) > 1 or (etapas and proxima is None):
        lis = "".join(
            f"<li class='{'feita' if (dia_de(t) - hoje()).days < 0 else ('prox' if (t, n) == proxima else '')}'>"
            f"<span class='q'>{data_br(t)[:5]}</span> {esc(n)}</li>" for t, n in etapas)
        lado.append(f"<details class='etapas' open><summary>Calendário do concurso</summary><ol>{lis}</ol></details>")
    if url_segura(prep.get("programa")):
        lado.append(f"<a class='acao' href='{esc(url_segura(prep['programa']))}'>"
                    + ("Edital com o programa ↗" if ficha else "Programa da prova ↗") + "</a>")
    topicos = prep.get("topicos") or []
    if topicos:
        itens_ = "".join(
            f"<li><label><input type='checkbox' data-k='{hashlib.sha1((nome + t).encode()).hexdigest()[:10]}'>"
            f"<span>{esc(t)}</span></label></li>" for t in topicos)
        lado.append(f"<details class='topicos' open><summary>Tópicos do programa <span class='prog'>"
                    f"<span class='feitos'>0</span> de {len(topicos)} estudados</span>"
                    f"<span class='barra'><span></span></span></summary>"
                    + ("<p class='legenda'>Tirados automaticamente do programa; confira no PDF.</p>"
                       if prep.get("topicos_auto") else "")
                    + f"<ol>{itens_}</ol></details>")
    provas = prep.get("provas") or []
    if provas:
        linhas = "".join(f"<li><a href='{esc(url_segura(l))}'>{esc(d)}</a><span class='pts'>{esc(o)} · {esc(str(a or ''))}"
                         + (f" · {esc(org)}" if org else "") + "</span></li>"
                         for d, o, a, org, l in provas if url_segura(l))
        lado.append(f"<details class='provas-ant'><summary>Provas anteriores com gabarito ({len(provas)})</summary>"
                    f"<ul>{linhas}</ul><p class='legenda'>Do acervo do PCI Concursos (busca: "
                    f"“{esc(prep.get('busca_provas', ''))}”).</p></details>")
    if not lado and ficha:
        lado.append("<p class='legenda'>O site ainda não achou o programa nem provas anteriores deste concurso.</p>")
    if not lado:
        lado.append("<p class='legenda'>O programa e as provas anteriores deste concurso ainda não foram achados.</p>")
    return f"<div class='preparo' data-c='{esc(nome)}'>" + partes[0] + "<div class='prep-lado'>" + "".join(lado) + "</div></div>"


def _sem_documentos(prep):
    """Concurso sem documentos: diz se a pagina oficial falhou ou veio sem links reconheciveis."""
    n, erro = (prep.get("leitura") or (None, ""))[:2]
    url = prep.get("url") or ""
    if erro:
        motivo = f"A página oficial não abriu nesta rodada ({esc(erro[:120])})."
    elif n == 0:
        motivo = "A página oficial abriu, mas nenhum link de documento foi reconhecido (confira o <code>item</code> da linha)."
    else:
        motivo = "Nenhum documento lido da página oficial ainda."
    return (f"<p class='vazio'>{motivo}"
            + (f"<br><a href='{esc(url)}'>Abrir a página do concurso ↗</a>" if url_segura(url) else "") + "</p>")


def _ficha(fid, f):
    """v136: ficha de um concurso seguido (fica num <template>; o navegador mostra as que voce segue)."""
    etapas = f.get("etapas") or []
    prox = next(((t, n) for t, n in etapas if (dia_de(t) - hoje()).days >= 0), None)
    docs = f.get("docs") or []
    # v145: um link sem data quase sempre e parte do item com data logo acima dele na pagina oficial
    # (recurso, consulta individual, reimpressao...): vira sub-item desse item, sem repetir nomes.
    def _limpo(t):
        return re.sub(r"^[\s•·\-–]+", "", str(t or "")).strip()
    grupos = []
    for d in docs[:40]:
        if not url_segura(d.get("l")) or not _limpo(d.get("t")):
            continue
        if not d.get("d") and grupos and grupos[-1][0].get("d"):
            subs = grupos[-1][1]
            if _limpo(d["t"]).lower() not in {_limpo(x["t"]).lower() for x in subs}:
                subs.append(d)
            continue
        grupos.append((d, []))
    linhas = []
    # v153: links sem data e sem item datado acima (servicos da pagina: consulta, reimpressao, senha...)
    # saem da linha do tempo e vao para um bloco "Outros links", sem repetir nomes
    soltos, vistos = [], set()
    for d, subs in grupos:
        if not d.get("d"):
            for x in [d] + subs:
                k = _limpo(x["t"]).lower()
                if k not in vistos:
                    vistos.add(k)
                    soltos.append(x)
    grupos = [g for g in grupos if g[0].get("d")]
    outros = ("<div class='ficha-outros'><h4>Outros links da página oficial</h4><ul class='sub-docs'>" + "".join(
        f"<li><a href='{esc(url_segura(x['l']))}'>{esc(_limpo(x['t']))}</a></li>" for x in soltos[:20])
        + "</ul></div>") if soltos else ""
    for d, subs in grupos[:25]:
        quando = data_br(d["d"])
        dica = "data do documento"
        sub = ("<ul class='sub-docs'>" + "".join(
            f"<li><a href='{esc(url_segura(x['l']))}'>{esc(_limpo(x['t']))}</a></li>" for x in subs) + "</ul>") if subs else ""
        linhas.append(f"<li><span class='quando' title='{dica}'>{quando}</span>"
                      f"<div class='card doc mini-doc'><h3><a href='{esc(url_segura(d['l']))}'>{esc(_limpo(d['t']))}</a></h3>{sub}</div></li>")
    resumo = "".join(f"<div><dt>{esc(r)}</dt><dd>{esc(v)}</dd></div>" for r, v in f.get("resumo") or [])
    # v137: avisos (edital trocado no site, retificacao, errata, novo cronograma...)
    alertas = f.get("alertas") or []
    aviso = ""
    if alertas:
        itens_av = []
        for a in alertas[:5]:
            txt = esc(a.get("n") or "")
            if url_segura(a.get("l")):
                txt = f"<a href='{esc(url_segura(a['l']))}'>{txt}</a>"
            itens_av.append(f"<li><span class='q'>{data_br(a['t']) if a.get('t') else ''}</span> {txt}</li>")
        aviso = ("<div class='ficha-alertas' role='note'><b>⚠ Mudou algo neste concurso</b><ul>"
                 + "".join(itens_av) + "</ul><p class='legenda'>Confira as datas no documento antes de se "
                 "organizar por elas.</p></div>")
    fixo = bool(f.get("fixo"))
    conferida = f"conferida em {data_br(f['conferida'])}" if f.get("conferida") else "ainda não conferida na página oficial"
    # v158: a pagina oficial vira botao na cor principal, no topo da ficha e de novo no rodape (antes era link miudo)
    bt_oficial = (f"<a class='botao bt-oficial' href='{esc(url_segura(f['url']))}' target='_blank' rel='noopener'>"
                  "Abrir a página do concurso ↗</a>") if url_segura(f.get("url")) else ""
    rodape = (f"<div class='ficha-fonte'><span class='legenda'>Página oficial {conferida}"
              + (" · não abriu na última tentativa" if f.get("erro") else "") + "</span>" + bt_oficial + "</div>")
    return (f"<div class='concurso ficha' data-c='f{esc(fid)}' data-f='{esc(fid)}' data-nome='{esc(f.get('nome'))}' "
            + attrs_busca(f.get("nome") or "", "", "", " ".join(str(v) for _, v in f.get("resumo") or [])) + " "
            f"data-prox='{int(prox[0]) if prox else 0}' data-proxn='{esc(prox[1]) if prox else ''}' "
            f"data-aba='{esc(f.get('aba') or '')}'"
            + (f" data-alerta='{esc(alertas[0].get('n') or '')}'" if alertas else "")
            + (" data-fixo='1'" if fixo else "") + ">"
            + aviso
            + _bloco_preparo(f.get("nome") or fid, f, ficha=True)
            + f"<div class='concurso-topo'><h2>{esc(f.get('nome'))}</h2>"
            f"<span class='qtd'>{len(docs)} documento{'' if len(docs) == 1 else 's'} na página oficial</span>"
            f"<button class='seguir' data-f='{esc(fid)}' aria-pressed='true'>"
            f"{'★ Seguindo (fixo)' if fixo else '★ Seguindo'}</button>{bt_oficial}</div>"
            + (f"<dl class='ficha-resumo'>{resumo}</dl>" if resumo else "")
            + ("<ol class='linha-tempo'>" + "".join(linhas) + "</ol>" if linhas else
               "" if outros else "<p class='vazio'>Nenhum documento lido da página oficial ainda.</p>")
            + outros
            # v157: as duas faixas com a mesma estrutura: icone, texto, acao principal e Copiar link no fim
            + f"<div class='feed-concurso fc2'><span class='fl-ico' aria-hidden='true'></span>"
            f"<span class='fc-txt'>Feed deste concurso para o seu leitor de RSS: documentos novos, avisos e próximas etapas.</span>"
            f"<span class='fc-acoes'><a class='acao fc-abrir' href='concurso/{esc(fid)}.xml'>Abrir feed</a>"
            f"<button class='acao copiar' data-href='concurso/{esc(fid)}.xml'>Copiar link</button></span></div>"
            + f"<div class='feed-concurso cal-concurso fc2'><span class='fl-ico cal' aria-hidden='true'></span>"
            f"<span class='fc-txt'>Calendário deste concurso: etapas, provas e resultados, para assinar no Google Agenda.</span>"
            f"<span class='fc-acoes'><a class='acao gcal fc-abrir' data-cal='{esc(fid)}' href='cal/{esc(fid)}.ics' target='_blank' rel='noopener'>"
            "Google Agenda</a>"
            f"<button class='acao copiar' data-href='cal/{esc(fid)}.ics'>Copiar link</button></span></div>"
            + rodape + "</div>")


def _painel_acompanhando(itens, preparo=None, fichas=None):
    """Uma subaba por concurso; dentro, os documentos em ordem cronologica (linha do tempo).
    v136: os concursos seguidos no site (fichas) entram como subabas, montadas no navegador."""
    aba = "acompanhando"
    preparo = preparo or {}
    fichas = fichas or {}
    intro = f"<p class='intro'>{INTRO[aba]}</p>" if aba in INTRO else ""
    fixos = [k for k, f in fichas.items() if f.get("fixo")]
    seguidos = ("<div class='seguidos-barra'><span class='seguidos-n'></span>"
                "<button class='acao levar' hidden>Levar para outro aparelho</button>"
                "</div>"
                "<p class='vazio seguidos-vazio'>Você ainda não segue nada. Toque em <b>☆ Seguir</b> "
                "num edital de <a href='fisica/'>Física</a> ou <a href='farmacia/'>Farmácia</a>, numa "
                "<a href='fisica/oportunidades/'>oportunidade</a> ou num <a href='fisica/posdocs/'>pós-doc</a>.</p>"
                # v140: oportunidades e pos-docs seguidos (montados no navegador a partir dos cards da pagina)
                # v140: sub-abas por tipo (Fisica, Farmacia, Oportunidades, Pos-docs), so as que tem item
                "<nav class='area-nav seg-nav' aria-label='O que você segue, por tipo' hidden></nav>"
                "<div class='seguidos-itens' hidden><ul></ul></div>"
                # as fichas ficam em fichas.html, baixado so quando ha concurso seguido (index leve)
                f"<template id='t-fichas' data-src='fichas.html' data-fixos='{esc(','.join(fixos))}'></template>")
    if not itens and not preparo:
        return (f"<section class='painel' id='p-{aba}'>{intro}{seguidos}"
                "<div class='subabas' role='tablist'></div></section>")
    concursos = []
    for e in itens:
        if e["etiqueta"] not in concursos:
            concursos.append(e["etiqueta"])
    for nome in preparo:                # concurso ainda sem documentos tambem ganha subaba
        if nome not in concursos:
            concursos.append(nome)

    def quando(e):
        return e.get("publicado") or e.get("visto") or 0

    # abre na subaba do concurso com novidade mais recente
    com_novo = [e for e in itens if e.get("novo")]
    inicial = concursos.index(max(com_novo, key=quando)["etiqueta"]) if com_novo else 0
    botoes, paineis = [], []
    for i, nome in enumerate(concursos):
        docs = sorted((e for e in itens if e["etiqueta"] == nome), key=quando, reverse=True)   # ultimas primeiro
        novos = sum(1 for e in docs if e.get("novo"))
        ultimo = max((quando(e) for e in docs), default=0)
        botoes.append(f"<button class='subaba{' ativa' if i == inicial else ''}' data-c='{i}' role='tab'>"
                      f"{esc(nome)} <span class='n'>{len(docs)}</span>"
                      + (f"<span class='mais'>+{novos}</span>" if novos else "") + "</button>")
        linhas = []
        for e in docs:
            t = quando(e)
            rotulo = data_br(t) if t else "sem data"
            dica = ("data lida no próprio documento" if e.get("data_lida") else
                    "data do documento" if e.get("publicado") else "quando apareceu na página")
            linhas.append(f"<li><span class='quando' title='{dica}'>{rotulo}</span>{_card(e, sem_estrelas=True)}</li>")
        paineis.append(f"<div class='concurso{' ativo' if i == inicial else ''}' data-c='{i}'>"
                       + _bloco_preparo(nome, preparo.get(nome)) +
                       f"<div class='concurso-topo'><h2>{esc(nome)}</h2>"
                       f"<span class='qtd'>{len(docs)} documento{'' if len(docs) == 1 else 's'}"
                       + (f" · último em {data_br(ultimo)}" if ultimo else "") + "</span>"
                       + ("<button class='inverter acao'>Mais antigos primeiro ↑</button>" if docs else "") + "</div>"
                       + ("<ol class='linha-tempo'>" + "".join(linhas) + "</ol>" if linhas
                          else _sem_documentos(preparo.get(nome) or {})) + "</div>")
    return (f"<section class='painel' id='p-{aba}'>{intro}{seguidos}"
            "<div class='subabas' role='tablist'>" + "".join(botoes) + "</div>" + "".join(paineis) + "</section>")


def _painel_itens(aba, itens, quadro="", extras=()):
    if not itens:
        vazio = "<p class='vazio'>Nada aberto agora.</p>"
        nav = _nav_area(aba) if aba in PAINEIS_FISICA + ("farmacia",) else ""
        paginas_ = [p_ for p_ in [quadro, *extras] if p_]
        return (f"<section class='painel{' area-fisica' if nav else ''}' id='p-{aba}'>{nav}<p class='intro'>{INTRO.get(aba, '')}</p>"
                + (_subpaginas([(f"{_ROT_LISTA.get(aba, 'Editais')} <span class='n'>0</span>", vazio)] + paginas_)
                   if paginas_ else vazio)
                + "</section>")
    etiquetas = []
    for e in itens:
        if e["etiqueta"] not in etiquetas:
            etiquetas.append(e["etiqueta"])
    novos = sum(1 for e in itens if e.get("novo"))
    chips = [f"<button class='chip ativo' data-et=''>Todos <span class='n'>{len(itens)}</span></button>"]
    if novos:
        chips.append(f"<button class='chip' data-et='novo'>Novos hoje <span class='n'>{novos}</span></button>")
    grupos = [g for g in ("concursos", "oportunidades") if any(e.get("aba") == g for e in itens)]
    if len(grupos) > 1:           # v138: Fisica junta editais e pos-docs; o filtro separa de novo
        chips += [f"<button class='chip grupo' data-et='g:{g}'>{_NOME_GRUPO[g]} "
                  f"<span class='n'>{sum(1 for e in itens if e.get('aba') == g)}</span></button>" for g in grupos]
    intro = f"<p class='intro'>{INTRO[aba]}</p>" if aba in INTRO else ""
    lista_html = (_ferramentas(aba, itens, etiquetas, chips)
                  + "<p class='conta-itens' aria-live='polite'></p>"
                  "<div class='lista lista-grade'>" + _com_divisores(ordem_itens(itens), novos) + "</div>"
                  "<p class='sem-resultado' hidden>Nada sobrou com esta busca e estes filtros. "
                  "<button class='acao limpar-filtros'>Limpar busca e filtros</button></p>")
    lista_html = f"<div class='quadro-lista q-{aba}'>{lista_html}</div>"     # v136: painel como as colunas do funil
    nav = _nav_area(aba) if aba in PAINEIS_FISICA + ("farmacia",) else ""
    classe = " area-fisica" if nav else ""
    paginas_ = [p_ for p_ in [quadro, *extras] if p_]
    if not paginas_:
        return f"<section class='painel{classe}' id='p-{aba}'>{nav}{intro}{lista_html}</section>"
    return (f"<section class='painel{classe}' id='p-{aba}'>{nav}{intro}"
            + _subpaginas([(f"{_ROT_LISTA.get(aba, 'Editais')} <span class='n'>{len(itens)}</span>", lista_html)]
                          + paginas_) + "</section>")


def ordem_itens(itens):
    return sorted(itens, key=lambda e: (not e.get("novo"), -e["pontos"], e.get("fim") or 9e12))


_NOME_TIPO = {"efetivo": "Efetivo", "substituto": "Substituto", "visitante": "Visitante", "posdoc": "Pós-doc",
              "bolsa": "Bolsa"}


def _ferramentas(aba, itens, etiquetas, chips, ordem_padrao="novos"):
    """v143 (L2, B6, L4): busca da secao, botao Filtros, ordem e modo lista numa linha que fica presa no topo;
    os chips rapidos (Todos, Novos hoje) logo abaixo; os filtros que se somam num painel."""
    textos = [" ".join([e.get("titulo") or "", *_orgao_local(e)]) for e in itens]
    ufs, regs, tipos = {}, {}, {}
    for e, t in zip(itens, textos):
        us = ufs_de(t)
        for u in us:
            ufs[u] = ufs.get(u, 0) + 1
        r = regiao_de(t, us)
        regs[r] = regs.get(r, 0) + 1
        for k in tipos_vaga(" ".join([e.get("titulo") or "", e.get("etiqueta") or "", " ".join(e.get("cargos") or [])])):
            tipos[k] = tipos.get(k, 0) + 1

    def sel(chave, rotulo, opcoes, vazio="Todos"):
        if not opcoes:
            return ""
        return (f"<label>{rotulo}<select data-f='{chave}'><option value=''>{vazio}</option>"
                + "".join(f"<option value='{esc(v)}'>{esc(n)}</option>" for v, n in opcoes) + "</select></label>")
    op_reg = ([("NE,BR", "Nordeste e nacionais")] if "NE" in regs and "BR" in regs else []) + [
        (k, f"{REGIOES[k]} ({regs[k]})") for k in ("NE", "BR", "N", "CO", "SE", "S", "EX") if k in regs]
    filtros = (sel("reg", "Região", op_reg if len(regs) > 1 else [], "Todas")
               + sel("uf", "Estado", [(u, f"{_UFS[u][0]} ({n})") for u, n in sorted(ufs.items())] if ufs else [])
               + sel("prazo", "Prazo", [("7", "Fecha em até 7 dias"), ("30", "Fecha em até 30 dias"),
                                        ("sem", "Sem data de prazo")], "Qualquer")
               + sel("af", "Afinidade", [("4", "4 ou 5"), ("5", "Só 5")], "Qualquer")
               + sel("tipo", "Tipo de vaga", [(k, f"{_NOME_TIPO[k]} ({tipos[k]})") for k in _NOME_TIPO if k in tipos])
               + sel("et", "Etiqueta", [(t, f"{t} ({sum(1 for e in itens if e['etiqueta'] == t)})")
                                        for t in etiquetas] if len(etiquetas) > 1 else [])
               + ("<label class='ck'><input type='checkbox' data-f='sal'> Com salário</label>"
                  if any(e.get("salario_brl") for e in itens) else "")
               + "<label class='ck'><input type='checkbox' data-f='novo'> Só novos</label>"
                 "<label class='ck'><input type='checkbox' data-f='seg'> Só seguidos</label>"
                 "<button class='acao limpar-filtros'>Limpar filtros</button>")
    return ("<button type='button' class='abrir-ferr so-js' aria-expanded='false'>"
            "<svg viewBox='0 0 24 24' aria-hidden='true' fill='none' stroke='currentColor' stroke-width='2' stroke-linecap='round'><circle cx='11' cy='11' r='6.5'/><path d='M16 16l4.5 4.5'/></svg>"
            "<span>Buscar e filtrar nesta seção</span><span class='nb'></span>"
            "<svg class='seta' viewBox='0 0 24 24' aria-hidden='true' fill='none' stroke='currentColor' stroke-width='2' stroke-linecap='round'><path d='M6 9l6 6 6-6'/></svg></button>"
            f"<div class='ferramentas fixa' role='search' aria-label='Busca e filtros desta seção'>"
            "<input type='search' class='busca-aba' placeholder='Buscar nesta seção…' aria-label='Buscar nesta seção' "
            "autocomplete='off'>"
            f"<button class='acao abrir-filtros' aria-expanded='false' aria-controls='f-{aba}'>Filtros "
            "<span class='nf'></span></button>"
            "<select class='ordem' aria-label='Ordenar'>"
            + "".join(f"<option value='{v}'" + (" selected" if v == ordem_padrao else "") + f">{t}</option>"   # v164
                      for v, t in (("novos", "Novos, depois afinidade"), ("pts", "Só por afinidade"),
                                   ("prazo", "Prazo mais próximo"))) + "</select>"
            "<button class='acao modo' aria-pressed='false' title='Trocar entre cartões e lista compacta'>☰ Ver em lista</button>"
            f"</div><div class='chips-rapidos'>{''.join(chips)}</div>"
            f"<div class='filtros' id='f-{aba}'>{filtros}</div>")


def _aba_link(e):
    """v139: secao do site onde o item aparece (pos-docs tem secao propria dentro de Fisica)."""
    return "posdocs" if e.get("aba") == "oportunidades" and rec_mod.e_posdoc(e) else e.get("aba")


_NOME_GRUPO = {"concursos": "Concursos", "oportunidades": "Pós-docs e bolsas"}
_ROT_LISTA = {"posdocs": "Pós-docs", "oportunidades": "Oportunidades"}   # v139: nome da primeira subpagina


DIAS_SEMANA = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado", "domingo"]
