"""Concursos previstos (aba Física > Previstos).

A lista fica em feeds.yml, no bloco "previstos". Cada linha:

    - nome: "SED-MS (rede estadual)"
      aba: concursos | farmacia                    (aba do site; padrao: concursos = Fisica)
      tipo: escola | universidade | instituto | militar | nacional | saude | federal | pericia
      situacao: edital | autorizado | recursos | anunciado | encerrado
      resumo: "2 mil vagas de professor; Física entre as áreas"
      exigencia: "Licenciatura em Física"          (opcional)
      quando: "edital adiado; nova data a confirmar" (opcional)
      link: "https://..."                           (opcional, fonte oficial ou notícia)
      pci: "SED MS"                                 (procura edital aberto no PCI; opcional)
      atualizado: "2026-12-11"                      (quando você conferiu a linha)

v134: os avisos de previstos tem feed proprio por aba (aba-concursos-previstos.xml e
aba-farmacia-previstos.xml, montados em gerar_feeds.escrever_feeds_das_abas). Os feeds e a lista de
editais abertos ficam so com editais; no site, os previstos ficam na subpagina "Previstos" (funil
anunciado -> autorizado -> banca definida) e numa linha "Radar" no Hoje. Avisos, por 7 dias, so quando:
  - aparece um concurso previsto novo: "Novo previsto: Orgao · situacao";
  - a situacao sobe (anunciado -> autorizado -> banca definida -> edital): "Previsto avançou: ...";
  - o servico oficial do PCI acha o edital: "Previsto virou edital: ...".
Contra flood: de cada concurso so o aviso mais recente. Noticia nova sem mudanca de situacao NAO vira aviso.
Mesmo concurso, varias manchetes ("Ebserh: AOCP e a banca", "HU Brasil (antigo EBSERH)...") = um cartao so:
a chave do orgao ignora a banca e junta apelidos (ver chave_de e _APELIDOS).
Concurso que ja passou nao entra: noticia de ano anterior, noticia com mais de JANELA_DIAS ou noticia mais
nova ja falando de prova/gabarito/resultado tiram o cartao (ver _post_valido e _JA_ACONTECEU).

v136 (previstos mais espertos):
  - janela de 18 meses (JANELA_DIAS): concurso previsto demora; RN e BA com noticia de 2026 voltam;
  - cartao com noticia de previsao mais velha que DIAS_VERIFICAR so aparece depois de uma VERIFICACAO:
    uma busca no Google Noticias pelo orgao (ultimos 18 meses) procura prova, gabarito, resultado ou edital
    mais novos que a previsao. Achou: o concurso ja andou e o cartao nao entra (ver _verificar);
  - AREA: em universidade e instituto federal a vaga pode nao ser da sua area (ex.: UFC com vagas para
    outras areas). O cartao so entra no funil se a area ("area" no feeds.yml: Fisica / Farmacia) aparecer
    num titulo sobre o orgao ou no texto da noticia (lido no site de origem). Sem confirmacao ainda: fica
    em "Em observação" (fora do funil e do feed). Noticia lida que nao cita a area: o cartao sai;
  - noticia de fonte conhecida dizendo que o edital ja saiu ("abre concurso", "inscrições abertas") tira o
    cartao dos previstos mesmo com uma fonte so (antes precisava de duas e o cartao ficava como "anunciado");
  - processo seletivo, temporario, substituto e REDA nao viram previsto.
"""
import datetime
import os
import re
import time
import unicodedata
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

ORDEM = {"edital": 0, "banca": 1, "autorizado": 2, "recursos": 3, "anunciado": 4, "encerrado": 9}
CACHE_H = 12
FONTES_H = 3                # blogs publicam muito: le a cada rodada (o workflow roda de 3 em 3 h ou mais)
DIAS_AVISO = 7
_ROTULO = {"edital": "edital publicado", "banca": "banca definida", "autorizado": "autorizado",
           "recursos": "cargos liberados",
           "anunciado": "anunciado", "encerrado": "encerrado"}


def _sem_acento(txt):
    return unicodedata.normalize("NFKD", str(txt)).encode("ascii", "ignore").decode().lower()


# no PCI, selecao temporaria (REDA, substituto, paga por hora) nao e o concurso previsto
_SELECAO = re.compile(r"\bselec[ao]o\b|processo seletivo|\breda\b|temporari|substitut|por hora|contratac[ao]o")


def _no_pci(cliente, termo):
    if cliente is None or cliente.ok is False:
        return None
    r = cliente.chamar("pesquisar_concursos", termo=termo)
    if r is None:
        return None
    palavras = _sem_acento(termo).split()
    for c in r.get("data") or []:
        d = c.get("datas") or {}
        texto = _sem_acento(f"{c.get('titulo') or ''} {(c.get('noticia') or {}).get('titulo') or ''}")
        if not all(re.search(rf"\b{re.escape(w)}\b", texto) for w in palavras):
            continue                       # busca livre do PCI e larga: exige todas as palavras no titulo
        if _SELECAO.search(texto):
            continue
        if d.get("aberto") or d.get("em_breve"):
            n = c.get("noticia") or {}
            return {"titulo": n.get("titulo") or c.get("titulo") or termo, "link": n.get("link") or "",
                    "inicio": d.get("inicio"), "fim": d.get("fim"), "em_breve": bool(d.get("em_breve")),
                    "vagas": c.get("vagas_salario") or ""}
    return {}


# ---------------------------------------------------------------- descoberta automatica
# Posts do feed RSS do Gran e noticias do Google Noticias (com peso por site) (feeds.yml, bloco "previstos_auto",
# campo "fontes") viram cartoes sozinhos. Os dois blogs permitem leitura automatica do feed (robots.txt
# conferido em 12/12/2026); cada feed e lido no maximo a cada FONTES_H horas e so o titulo e usado.
# Para nao duplicar nem encher o feed:
#  - cada noticia e reduzida a uma CHAVE do orgao: "Concurso Seduc PI tem..." e "SEDUC-PI anuncia..."
#    viram EDU-PI; SES/SESA/SESAU/SESAB do mesmo estado viram SAUDE-<UF>; UFRN, EBSERH... ficam como estao;
#  - noticias da mesma chave se juntam num cartao so; chave que ja tem linha manual e ignorada;
#  - "anunciado" so vira cartao com 2 fontes diferentes (boato de uma fonte so nao entra);
#  - "fontes diferentes" = blogs diferentes (Estrategia e Gran);
#  - o feed so recebe aviso quando a situacao sobe (anunciado -> autorizado -> edital) ou o PCI acha o
#    edital; cartao novo nao vira aviso;
#  - cartao sem noticia nova ha 6 meses (JANELA_DIAS), ou em "edital" ha 30 dias, sai sozinho.
UFS = {"AC", "AL", "AM", "AP", "BA", "CE", "DF", "ES", "GO", "MA", "MG", "MS", "MT", "PA", "PB", "PE", "PI",
       "PR", "RJ", "RN", "RO", "RR", "RS", "SC", "SE", "SP", "TO"}
UFS_NE = {"AL", "BA", "CE", "MA", "PB", "PE", "PI", "RN", "SE"}
_EDU = {"SEDUC", "SEE", "SEC", "SED", "SEEC", "SEDU", "SEDUCE", "SEED", "SEDF", "SEEDF"}
_SAUDE = {"SES", "SESA", "SESAU", "SESAB", "SESAP", "SESAPI", "SESPA", "SESACRE", "SUSAM"}
_SAUDE_UF = {"SESAB": "BA", "SESAPI": "PI", "SESAP": "RN", "SESPA": "PA", "SESACRE": "AC", "SUSAM": "AM"}
_ESTADUAIS_NE = {"UEPB", "UERN", "UESPI", "UNEB", "UEFS", "UESC", "UESB", "UEMA", "UEMASUL", "UECE", "URCA",
                 "UVA", "UPE", "UNCISAL", "UNEAL", "UFERSA", "UFOB", "UFRB", "UFSB", "UNILAB", "UFCA", "UFDPAR",
                 "UNIVASF", "UFAPE", "IFPB", "IFPE", "IFCE", "IFRN", "IFBA", "IFBAIANO", "IFMA", "IFPI", "IFAL",
                 "IFS", "IFSERTAOPE"}
_CONHECIDOS = {"SEDUC", "SESAU", "SESAB", "SESA", "EBSERH", "ANVISA", "UNIFICADO", "FIOCRUZ", "HEMOBRAS",
               "POLITEC", "PEFOCE", "SEDU", "SEDUCE", "SESAPI", "SESAP", "SESPA"}
_VAZIAS = {"PUBLICO", "PUBLICOS", "DA", "DO", "DE", "DAS", "DOS", "NOVO", "NOVOS", "PARA", "O", "A", "OS", "AS",
           "NA", "NO", "EM", "ESTADUAL", "FEDERAL"}
_NAO_CHAVE = {"PROFESSOR", "PROFESSORES", "EDITAL", "SAUDE", "EDUCACAO", "PREFEITURA", "CAMARA", "TEM", "VAI",
              "DEVE", "PODE", "SAI", "E", "COM", "PREVISTO", "AUTORIZADO", "CNU", "INSS"}
_SIT_EDITAL = re.compile(r"edital (?:e |foi )?publicad|edital sai(?:u)?\b|saiu (?:o )?edital|inscric[oa]es? abert|"
                         r"abre inscric|abre (?:novo )?concurso|lanca edital|publica edital|edital lancad|"
                         r"inscric\w* (?:terminam|encerram|vao ate|seguem ate|prorrogad)|ultimos? dias? (?:de|para) (?:se )?inscrev")
# banca definida: ultima etapa antes do edital (v134: antes contava como "autorizado")
_SIT_BANCA = re.compile(r"banca (?:organizadora )?(?:ja |e |foi |esta |preliminarmente |oficialmente )?"
                        r"(?:definida|contratada|escolhida|confirmada|oficializada)|"
                        r"\b(?:define|confirma|escolhe|contrata|oficializa)\w* (?:\w+ ){0,2}(?:como |a )?banca|"
                        r"\b(?:e|como) (?:a )?banca\b|\btem banca|conta com banca")
_SIT_AUTORIZ = re.compile(r"autoriz|comissao (?:e |foi )?(?:formada|instituida|organizadora)|decreto")
_PREVISAO = re.compile(r"autoriz|comissao|banca|previst|anunci|solicit|\bploa\b|\bloa\b|confirm|novo concurso|"
                       r"edital (?:em|deve|sai|ate|previsto)|vai abrir|deve abrir|em breve|planej|governador|novo edital|"
                       r"tera (?:novo )?(?:edital|concurso)|vai ter|deve ter|proximo (?:concurso|edital)|"
                       r"secretari[oa] (?:anuncia|confirma)|" + _SIT_EDITAL.pattern)
_FORA = re.compile(r"\bresultado|gabarito|convoca|nomea|nomeia|homolog|\brecursos?\b|aprovados|classifica|"
                   r"apostila|como estudar|o que estudar|salario de|\bprefeitura|municipa|\bcamara\b|\bsemed\b|"
                   r"\bsme\b|guarda municipal|vereador")


# Bancas organizadoras aparecem no titulo ("Concurso Ebserh AOCP", "Seduc PI: FGV e a banca"), mas nao sao
# o orgao: ficam fora da chave (senao cada banca citada vira um cartao novo do mesmo concurso).
_BANCAS = {"AOCP", "FGV", "CEBRASPE", "CESPE", "IBFC", "IDECAN", "FCC", "VUNESP", "CESGRANRIO", "IADES", "QUADRIX",
           "CONSULPLAN", "FUNDATEC", "IBADE", "FUNCAB", "SELECON", "IDIB", "COMPERVE", "COPESE", "FUNRIO",
           "FADESP", "CETREDE", "FUNDEP", "IGEDUC", "IBAM", "FAFIPA", "UPENET", "IAUPE", "FUNECE", "CEV", "COPEVE",
           "COSEAC", "FEPESE", "ACCESS", "AVANCASP", "OBJETIVA", "LEGALLE", "FUNVAPI", "NUCEPE", "IMPARH",
           "CEPERJ", "FUMARC", "ESAF", "INSTITUTO", "IDCAP", "FACET", "AMEOSC", "COPEMA"}
# Nomes diferentes do mesmo orgao (o HU Brasil e o novo nome da Ebserh)
_APELIDOS = {"HU": "EBSERH", "HUBRASIL": "EBSERH", "HUS": "EBSERH"}
# Orgaos nacionais de concurso unico: o resto do titulo nao separa cartoes ("Ebserh HU", "Ebserh 2026")
_UNICOS = {"EBSERH", "ANVISA", "FIOCRUZ", "HEMOBRAS", "IBGE", "INEP", "MEC", "PND"}
_NOMES = {"EBSERH": "Ebserh (HU Brasil)", "ANVISA": "Anvisa", "FIOCRUZ": "Fiocruz", "HEMOBRAS": "Hemobrás",
          "PND": "Prova Nacional Docente", "UNIFICADO": "Concurso unificado"}
_EDU_NOME = {"BA": "SEC BA", "PE": "SEE PE", "PB": "SEE PB", "RN": "SEEC RN", "DF": "SEEDF", "MG": "SEE MG",
             "SP": "Seduc SP", "MS": "SED MS", "SC": "SED SC", "ES": "Sedu ES", "PR": "Seed PR", "AL": "Seduc AL"}
_SAUDE_NOME = {"BA": "Sesab", "PI": "Sesapi", "RN": "Sesap RN", "AL": "Sesau AL", "CE": "Sesa CE",
               "PA": "Sespa", "AC": "Sesacre", "AM": "SES AM"}
_ESTADOS = {"acre": "AC", "alagoas": "AL", "amapa": "AP", "amazonas": "AM", "bahia": "BA", "ceara": "CE",
            "distrito federal": "DF", "espirito santo": "ES", "goias": "GO", "maranhao": "MA",
            "mato grosso do sul": "MS", "mato grosso": "MT", "minas gerais": "MG", "paraiba": "PB", "parana": "PR",
            "pernambuco": "PE", "piaui": "PI", "rio de janeiro": "RJ", "rio grande do norte": "RN",
            "rio grande do sul": "RS", "rondonia": "RO", "roraima": "RR", "santa catarina": "SC",
            "sao paulo": "SP", "sergipe": "SE", "tocantins": "TO"}
_ESTADO_RX = re.compile(r"^(?:(?:do|da|de) )?(" + "|".join(sorted(_ESTADOS, key=len, reverse=True)) + r")\b|^do para\b")
_PONT = {":", ";", ",", "!", "?", "(", ")", "|", "[", "]", "–", "—", "-"}


def _tokens(texto):
    # a pontuacao vira um token proprio: o nome do orgao nunca atravessa ":" ou "(" ("Ebserh: HU Brasil...")
    return [t.strip() for t in
            re.findall(r"[A-Za-zÀ-ÿ0-9][A-Za-zÀ-ÿ0-9/\-]*|[:;,!?()|\[\]–—]|\s-\s", texto)]


def _uf_por_extenso(toks):
    """'Bahia', 'do Piaui', 'Rio Grande do Norte' logo depois da sigla -> UF."""
    m = _ESTADO_RX.search(_sem_acento(" ".join(toks[:6])).lower())
    return (_ESTADOS.get(m.group(1)) if m.group(1) else "PA") if m else None


def _rotulo(chave):
    """Nome mostrado no site e nos avisos, igual para todas as noticias do mesmo concurso."""
    if chave in _NOMES:
        return _NOMES[chave]
    if chave.startswith("EDU-"):
        return _EDU_NOME.get(chave[4:], f"Seduc {chave[4:]}")
    if chave.startswith("SAUDE-"):
        return _SAUDE_NOME.get(chave[6:], f"SES {chave[6:]}")
    return chave.replace("-", " ")


def _sigla(tok):
    t = _sem_acento(tok).upper().replace("/", "-")
    partes = [p for p in t.split("-") if p]
    ok = all(sum(c.isupper() for c in parte) >= 2 or parte in UFS or parte in _CONHECIDOS
             for parte in partes)
    letras = sum(c.isupper() for c in tok)
    return ok and (letras >= 2 or t in _CONHECIDOS or t in UFS), partes


def chave_de(titulo):
    """('EDU-PI', 'Seduc PI') a partir do titulo de uma noticia; None se nao der para saber o orgao."""
    toks = _tokens(titulo)
    baixos = [_sem_acento(t).lower() for t in toks]
    inicios = [i + 1 for i, t in enumerate(baixos) if t in ("concurso", "concursos")] + [0]
    for ini in inicios:
        j = ini
        while j < len(toks) and (_sem_acento(toks[j]).upper() in _VAZIAS or toks[j] in _PONT):
            j += 1
        pegos, partes = [], []
        while j < len(toks) and len(pegos) < 3:
            ok, ps = _sigla(toks[j])
            if not ok:
                break
            pegos.append(toks[j])
            partes += ps
            j += 1
        # banca e palavra generica nao sao o orgao; apelido vira o nome oficial
        partes = list(dict.fromkeys(_APELIDOS.get(p, p) for p in partes if p not in _NAO_CHAVE and p not in _BANCAS))
        if not partes:
            continue
        unico = next((p for p in partes if p in _UNICOS), None)
        if unico:
            return unico, _rotulo(unico)
        i_uf = next((i for i, p in enumerate(partes) if i > 0 and p in UFS), None)
        uf = partes[i_uf] if i_uf is not None else None
        base = partes[:i_uf] if uf else partes
        if not base:
            continue
        if base[0] in _EDU or base[0] in _SAUDE:
            uf = uf or (_SAUDE_UF.get(base[0]) if base[0] in _SAUDE else None) or _uf_por_extenso(toks[j:])
            if not uf:
                continue
            chave = f"{'EDU' if base[0] in _EDU else 'SAUDE'}-{uf}"
            return chave, _rotulo(chave)
        if uf and len(base) == 1 and (base[0] == "IF" or base[0] == "UF"):
            base, uf = [base[0] + uf], None              # "IF-PE" = "IFPE"
        if uf and len(base) == 1 and len(base[0]) >= 4 and base[0].endswith(uf):
            uf = None                                    # "UEPB PB" = "UEPB"
        chave = "-".join(base + ([uf] if uf else []))
        return chave, _rotulo(chave)
    return None


def chave_canonica(chave):
    """Chave gravada por versoes anteriores (ex.: EBSERH-AOCP, HU, EBSERH-HU) -> chave atual (EBSERH)."""
    if chave.startswith(("EDU-", "SAUDE-", "SEMENTE-")):
        return chave
    r = chave_de("concurso " + chave.replace("-", " "))
    return r[0] if r else chave


def _ano_velho(titulo, quando=None, so_nome=True):
    """A noticia fala de um concurso de ano anterior ("Concurso Seduc CE 2024: ...")? Olha so o ano colado
    ao nome do concurso (antes de ":" ou " - "): "ultimo concurso foi em 2018" no meio do titulo nao conta.
    so_nome=False olha o titulo inteiro (noticia de prova/resultado: "resultado do concurso 2023")."""
    primeiro = re.split(r"[:|–—]|\s-\s", titulo, maxsplit=1)[0] if so_nome else titulo
    anos = [int(a) for a in re.findall(r"\b(20[1-4]\d)\b", primeiro)]
    if not anos:
        return False
    ref = min(time.gmtime(quando or time.time()).tm_year, time.gmtime().tm_year)
    return max(anos) < ref


# Noticia de etapa que so existe depois do edital: o concurso ja nao e previsto
_JA_ACONTECEU = re.compile(r"inscric\w* (?:encerrad|terminad|finalizad)|\bgabarito|resultado (?:preliminar|final|da prova|"
                           r"(?:do|da) (?:prova|objetiva))|locais? de prova|cartao de confirmacao|"
                           r"provas? (?:objetivas? |discursivas? |escritas? )?(?:foi |foram |e |sao |serao |sera )?"
                           r"(?:aplicadas?|realizadas?)|provas? (?:neste|nesta|hoje|amanha|no domingo|no proximo)")


def _post_valido(x, agora):
    """A noticia ainda conta: tem ate JANELA_DIAS e nao e de um concurso de ano anterior."""
    if x.get("semente"):
        return True
    d = x.get("d") or 0
    if d and agora - d > JANELA_DIAS * 86400:
        return False
    return not _ano_velho(x.get("t") or "", d or agora)


def _chaves_manuais(x):
    textos = [str(c) for c in x.get("chaves") or []] + [str(x.get("pci") or ""), str(x.get("nome") or "")]
    saida = set()
    for t in textos:
        if t:
            ch = chave_de("concurso " + t.replace("(", " ").replace(")", " "))
            if ch:
                saida.add(ch[0])
    return saida


def _situacao_titulo(t):
    t = _sem_acento(t)
    return ("edital" if _SIT_EDITAL.search(t) else "banca" if _SIT_BANCA.search(t)
            else "autorizado" if _SIT_AUTORIZ.search(t) else "anunciado")


def _tipo_da_chave(chave):
    if chave.startswith("EDU-"):
        return "escola"
    if chave.startswith("SAUDE-"):
        return "saude"
    if chave.startswith("IF"):
        return "instituto"
    if chave.startswith("U"):
        return "universidade"
    return "federal" if chave in ("EBSERH", "ANVISA", "FIOCRUZ", "HEMOBRAS") else "nacional"


def _regiao_da_chave(chave, titulo, regiao_ok):
    partes = chave.split("-")
    if partes[-1] in UFS and len(partes) > 1:
        return partes[-1] in UFS_NE
    if partes[0] in _ESTADUAIS_NE:
        return True
    return regiao_ok(_sem_acento(titulo)) if regiao_ok else True


def _semear(config, auto, agora):
    """Uma vez so (por "versao" do bloco previstos_semente): cada linha vira um cartao automatico com a
    fonte conferida. Depois ele vive como qualquer automatico: posts dos blogs sobem a situacao,
    o PCI e consultado, e some em 1 ano sem novidade (30 dias depois de "edital")."""
    bloco = config.get("previstos_semente") or {}
    versao, linhas = str(bloco.get("versao") or ""), bloco.get("linhas") or []
    if not versao or auto.get("semeado") == versao:
        return
    from urllib.parse import urlsplit
    cards = auto["cards"]
    for x in linhas:
        if not isinstance(x, dict) or not x.get("nome") or not str(x.get("link") or "").startswith("http"):
            continue                                   # sem fonte nao entra
        aba = str(x.get("aba") or "concursos")
        chaves = sorted(_chaves_manuais(x))
        chave = chaves[0] if chaves else "SEMENTE-" + re.sub(r"[^A-Z0-9]+", "-", _sem_acento(x["nome"]).upper()).strip("-")
        k = f"{aba}:{chave}"
        host = urlsplit(str(x["link"])).netloc.removeprefix("www.").removeprefix("site.")
        post = {"t": str(x.get("resumo") or x["nome"]), "l": str(x["link"]), "d": agora, "f": host, "semente": True}
        sit = str(x.get("situacao") or "anunciado")
        c = cards.setdefault(k, {"aba": aba, "chave": chave, "rotulo": str(x["nome"]), "n": [], "s": sit,
                                 "nasceu": agora, "edital_desde": None, "visivel": True})
        c.update({"rotulo": str(x["nome"]), "visivel": True, "r": post, "tipo": x.get("tipo"),
                  "pci_termo": x.get("pci"), "anunciar": False,
                  "info": {k2: x[k2] for k2 in ("quando", "exigencia") if x.get(k2)},
                  "m": _ts_iso(x.get("atualizado")) or agora})
        if _RANK.get(sit, 0) >= _RANK.get(c.get("s"), 0):
            c["s"] = sit
        if c["s"] == "edital" and not c.get("edital_desde"):
            c["edital_desde"] = agora
        if post["l"] not in {n["l"] for n in c["n"]}:
            c["n"].insert(0, post)
    auto["semeado"] = versao
    print(f"[PREVISTOS] semeados {len(linhas)} cartões (versão {versao})")


_RANK = {"anunciado": 0, "recursos": 1, "autorizado": 2, "banca": 3, "edital": 4}
SAIDAS_DIAS = 30
JANELA_DIAS = 540     # v136: noticias de ate 18 meses contam (concurso previsto leva tempo)
DIAS_VERIFICAR = 60   # previsao mais velha que isso so entra no funil depois de _verificar (prova/edital depois?)
VERIF_H = 72          # cada cartao e verificado de novo no maximo a cada 3 dias
VERIF_POR_RODADA = 30  # buscas de verificacao por busca diaria (todas as abas); v138: a busca e diaria
LER_POR_RODADA = 30    # noticias lidas por busca diaria para confirmar a area
_AREA_NAO = (r"educacao fisica|atividade fisica|pessoa fisica|integridade fisica|aptidao fisica|avaliacao fisica|"
             r"capacidade fisica|teste fisico|preparacao fisica|condicionamento fisico|"
             r"exercicio fisico|esforco fisico|espaco fisico|estrutura fisica|deficiencia fisica|presenca fisica|"
             r"saude fisica|forma fisica")


def _saiu(estado, nome, aba, motivo, link=""):
    """Guarda a saida de um cartao (com o motivo) para a lista "Saíram recentemente" da aba Previstos."""
    lista = estado.setdefault("_prev_saidas", [])
    lista[:] = [s for s in lista if s["n"] != nome]
    lista.insert(0, {"n": nome, "a": aba or "concursos", "m": motivo, "d": round(time.time()), "l": link})
    del lista[20:]


def _mesclar(a, b):
    """Junta o cartao b no cartao a (mesmo concurso com chaves diferentes em versoes anteriores)."""
    for campo in ("n", "e"):
        links = {x["l"] for x in a.get(campo) or []}
        a[campo] = sorted((a.get(campo) or []) + [x for x in b.get(campo) or [] if x["l"] not in links],
                          key=lambda x: -(x.get("d") or 0))[:12]
    if _RANK.get(b.get("s"), 0) > _RANK.get(a.get("s"), 0):
        a["s"] = b["s"]
    for campo in ("nasceu", "edital_desde"):
        vals = [v for v in (a.get(campo), b.get(campo)) if v]
        a[campo] = min(vals) if vals else None
    a["m"] = max(a.get("m") or 0, b.get("m") or 0) or None
    # se um dos dois ja foi anunciado no feed, o cartao juntado nao e anunciado de novo
    a["anunciar"] = bool(a.get("anunciar") and b.get("anunciar")) if a.get("visivel") and b.get("visivel") \
        else bool(a.get("anunciar") or b.get("anunciar"))
    a["visivel"] = bool(a.get("visivel") or b.get("visivel"))
    a["r"] = a["n"][0] if a.get("n") else a.get("r")


def _juntar_repetidos(auto, estado):
    """Recalcula a chave de todos os cartoes guardados e junta os que viraram o mesmo concurso
    (ex.: Ebserh AOCP + EBSERH + Ebserh HU + HU = um cartao Ebserh). Roda toda vez; sem custo se nada mudou."""
    cards, juntos, antes = auto["cards"], {}, len(auto["cards"])
    for k, c in list(cards.items()):
        aba = c.get("aba") or k.split(":", 1)[0]
        ch = chave_canonica(c.get("chave") or k.split(":", 1)[-1])
        c["chave"], c["aba"] = ch, aba
        if not str(ch).startswith("SEMENTE-"):
            c["rotulo"] = _rotulo(ch)
        nk = f"{aba}:{ch}"
        if nk in juntos:
            _mesclar(juntos[nk], c)
        else:
            juntos[nk] = c
    if len(juntos) != antes:
        print(f"[PREVISTOS] {antes - len(juntos)} cartões repetidos juntados ({antes} -> {len(juntos)})")
    cards.clear()
    cards.update(juntos)
    pci = auto.get("pci") or {}
    for k in [k for k in pci if k not in cards]:
        del pci[k]
    # avisos ja guardados passam para a chave nova; do mesmo concurso e do mesmo tipo fica so o mais novo
    avisos = estado.get("_previstos_avisos") or []
    unicos = {}
    for a in sorted(avisos, key=lambda a: -a["d"]):
        a["k"] = _aviso_canonico(a.get("k") or "")
        c = cards.get(_cartao_do_aviso(a))
        if c and str(a.get("t") or "").startswith("[PREVISTO]"):     # titulo das versoes ate a v133
            a["t"] = _titulo_aviso(a["k"], c)
        unicos.setdefault(a["k"], a)
    avisos[:] = sorted(unicos.values(), key=lambda a: a["d"])


def _aviso_canonico(k):
    partes = k.split(":")
    if partes[0] in ("auto", "novo") and len(partes) > 2:
        partes[2] = chave_canonica(partes[2])
    return ":".join(partes)


def _titulo_aviso(k, c, pci=None):
    """Titulo do item no feed de previstos (sem "[PREVISTO]": o feed inteiro ja e de previstos)."""
    sit = _ROTULO.get(c.get("s"), c.get("s") or "")
    if k.startswith("novo:"):
        return f"Novo previsto: {c['rotulo']} · {sit}"
    if k.endswith(":pci"):
        pci = pci or {}
        return f"Previsto virou edital: {c['rotulo']} · " + ("abre em breve" if pci.get("em_breve")
                                                              else "inscrições abertas")
    return f"Previsto avançou: {c['rotulo']} · agora {_ROTULO.get(k.rsplit(':', 1)[-1], sit)}"


def _regra_area(regra):
    """{"rx", "nao", "nome", "tipos"} a partir de "area" do feeds.yml; None se a aba nao confere area."""
    if not regra.get("area"):
        return None
    return {"rx": re.compile(_sem_acento(regra["area"])), "nao": re.compile(_sem_acento(regra.get("area_nao") or _AREA_NAO)),
            "nome": str(regra.get("area_nome") or regra["area"]),
            "tipos": set(regra.get("area_tipos") or ["universidade", "instituto"])}


def _cita_area(texto, area):
    """A area aparece no texto fora das expressoes que nao sao ela ("educacao fisica", "pessoa fisica"...)."""
    t = area["nao"].sub(" ", _sem_acento(texto))
    return bool(area["rx"].search(t))


# noticia que detalha as vagas (areas, disciplinas, departamentos, cursos): se a sua area nao esta nela,
# o concurso nao e para voce. Noticia generica ("100 vagas para professor") nao decide nada.
_LISTA_AREAS = re.compile(r"\bareas?\b|disciplina|departamento|\bcursos?\b|distribuid|especialidade|"
                          r"vagas (?:para|nas|em|de) [a-z]+(?:,| e )|cargos?:|quadro de vagas")


def _decide_area(texto, area):
    """True: cita a area; False: detalha as vagas e nao cita; None: noticia generica."""
    if _cita_area(texto, area):
        return True
    t = _sem_acento(texto)
    return False if len(t) > 600 and _LISTA_AREAS.search(t) else None


def _texto_da_noticia(link, baixar):
    """Texto principal da noticia (sem menu, rodape e barra lateral, onde aparecem outras noticias)."""
    from bs4 import BeautifulSoup
    sopa = BeautifulSoup(baixar(link).text, "html.parser")
    for lixo in sopa(["script", "style", "nav", "footer", "aside", "form", "header", "noscript"]):
        lixo.decompose()
    for lixo in sopa.select("[class*=related], [class*=relacionad], [class*=sidebar], [class*=widget], "
                            "[class*=comment], [class*=leia-tambem], [class*=share], [id*=sidebar]"):
        lixo.decompose()
    corpo = (sopa.select_one(".entry-content, .post-content, .article-content, .materia-conteudo, .content-text")
             or sopa.find("article") or sopa.find("main") or sopa.body or sopa)
    return corpo.get_text(" ", strip=True)[:60000]


def _area_do_cartao(c, area, baixar, auto, orcamento, agora):
    """True: a area aparece num titulo sobre o orgao ou no texto de uma noticia lida; False: as noticias lidas
    (pelo menos uma) nao citam a area e nenhum titulo cita; None: ainda nao deu para saber."""
    titulos = [x["t"] for x in (c.get("n") or []) + (c.get("e") or []) + (c.get("v") or [])]
    links = [x for x in (c.get("n") or []) + (c.get("v") or [])]
    if any(_cita_area(t, area) for t in titulos):
        return True
    lidas = auto.setdefault("textos", {})
    for k in [k for k, v in lidas.items() if agora - v.get("q", 0) > 30 * 86400]:
        del lidas[k]
    resultados = []
    for x in links:
        link = x.get("l") or ""
        if not link.startswith("http") or "news.google." in link:
            continue                                   # o Google Noticias so redireciona: nao da para ler
        chave = f"{area['nome']}|{link}"
        if link in TEXTOS and lidas.get(chave, {}).get("tem") is None:
            lidas[chave] = {"q": round(agora), "tem": _decide_area(TEXTOS[link], area)}   # veio no feed: sem baixar
        if chave not in lidas and orcamento["ler"] > 0:
            orcamento["ler"] -= 1
            try:
                lidas[chave] = {"q": round(agora), "tem": _decide_area(_texto_da_noticia(link, baixar), area)}
            except Exception as exc:                  # noqa: BLE001 - noticia que nao abre nao decide nada
                print(f"[PREVISTOS] não consegui ler {link[:80]}: {str(exc)[:60]}")
                lidas[chave] = {"q": round(agora), "tem": None}
        if chave in lidas:
            resultados.append(lidas[chave]["tem"])
    if any(r is True for r in resultados):
        return True
    if any(r is False for r in resultados):
        return False
    return None


def _verificar(c, aba, regra, area, baixar, agora):
    """Busca no Google Noticias (18 meses) tudo sobre o orgao do cartao. Junta ao cartao: noticias de
    previsao de fontes conhecidas (mais fontes = mais confianca), noticias de prova/gabarito/resultado (o
    concurso ja aconteceu) e titulos que citam a area. Roda no maximo a cada VERIF_H horas por cartao."""
    import urllib.parse
    inicio = len(DIAG)
    termo = re.sub(r"\s*\(.*?\)", "", c.get("rotulo") or c["chave"]).strip()
    extra = str(regra.get("verificar_com") or ("professor" if aba == "concursos" else "saúde"))
    antes = len(DIAG)
    achados = _gnews_lista({"buscas": [f"concurso {termo} {extra}"]}, baixar, dias=JANELA_DIAS) or []
    respondeu = not any(d.get("n") is None for d in DIAG[antes:])
    for fonte in regra.get("fontes") or []:          # busca do blog (o post vem com o texto: confere a area)
        if isinstance(fonte, dict) and fonte.get("busca"):
            antes = len(DIAG)
            url = str(fonte["busca"]).replace("{q}", urllib.parse.quote_plus(f"concurso {termo}"))
            achados += _blog_lista({"nome": fonte.get("nome") or "blog", "url": url}, baixar, dias=JANELA_DIAS) or []
            respondeu = respondeu or not any(d.get("n") is None for d in DIAG[antes:])
    del DIAG[inicio:]                                # as buscas de verificacao nao entram no diagnostico dos feeds
    if not respondeu and not achados:
        return                                       # buscas fora do ar: tenta de novo na proxima rodada
    c["verif"] = agora
    c.setdefault("v", [])
    for n in achados:
        ch = chave_de(n["t"])
        if not ch or chave_canonica(ch[0]) != c["chave"] or not _post_valido(n, agora):
            continue
        t = _sem_acento(n["t"])
        if area and (_cita_area(n["t"], area) or n["l"] in TEXTOS) and n["l"] not in {x["l"] for x in c["v"]}:
            c["v"] = (c["v"] + [n])[-6:]
        if _JA_ACONTECEU.search(t):
            if not _ano_velho(n["t"], n["d"], so_nome=False) and n["l"] not in {x["l"] for x in c["e"]}:
                c["e"].append(n)
        elif _PREVISAO.search(t) and not _FORA.search(t) and not _SELECAO.search(t):
            if n["l"] not in {x["l"] for x in c["n"]}:
                c["n"].append(n)


def _confianca(posts):
    """Soma dos pesos das fontes diferentes (oficial 3, portal de concurso 2, jornal 1) -> alta/media/baixa."""
    por_site = {}
    for x in posts:
        if not x.get("semente"):
            dom = x.get("dom") or urllib_host(x.get("l") or "")
            por_site[dom] = max(por_site.get(dom, 0), _peso(dom))
    soma = sum(por_site.values())
    return "alta" if soma >= 5 else "média" if soma >= 3 else "baixa"


def _fontes(c, n=4):
    """As noticias mais recentes do cartao, uma por site (para o site mostrar de onde veio)."""
    vistos, saida = set(), []
    for x in sorted(c.get("n") or [], key=lambda x: -(x.get("d") or 0)):
        f = x.get("f") or urllib_host(x.get("l") or "")
        if f in vistos:
            continue
        vistos.add(f)
        saida.append({"f": f, "l": x["l"], "t": x["t"], "d": x.get("d")})
    return saida[:n]


def _descobrir(config, estado, baixar, regiao_ok, manuais, cliente_pci, avisar, agora):
    cfg_auto = config.get("previstos_auto") or {}
    auto = estado.setdefault("_prev_auto", {"q": 0, "cards": {}, "iniciado": False})
    cards = auto["cards"]
    _semear(config, auto, agora)
    # cartao que veio so da lista "previstos_semente" sai quando a linha dele sai da lista
    nomes = {str(x.get("nome")) for x in (config.get("previstos_semente") or {}).get("linhas") or [] if isinstance(x, dict)}
    for k in [k for k, c in cards.items() if c.get("n") and all(n.get("semente") for n in c["n"])
              and c.get("rotulo") not in nomes]:
        print(f"[PREVISTOS] {cards[k].get('rotulo')}: vinha só da lista manual (extinta); cartão removido")
        _saiu(estado, cards[k].get("rotulo"), cards[k].get("aba"),
              "vinha só da lista cadastrada à mão, que acabou (os previstos agora são todos automáticos)")
        del cards[k]
        (auto.get("pci") or {}).pop(k, None)
    # noticias do Google Noticias (versoes ate a v114) saem; cartao que ficar vazio some
    for k in list(cards):
        c = cards[k]
        c["n"] = [x for x in c["n"] if "news.google." not in x["l"] or x.get("dom")]   # so as das versoes antigas
        if c.get("r") and "news.google." in c["r"].get("l", "") and not c["r"].get("dom"):
            c["r"] = c["n"][0] if c["n"] else None
        if not c["n"]:
            del cards[k]
            (auto.get("pci") or {}).pop(k, None)
    _juntar_repetidos(auto, estado)                  # v134: um cartao por concurso
    # v134: noticia velha (mais de JANELA_DIAS) ou de concurso de ano anterior deixa de contar, tambem nos
    # cartoes ja guardados; cartao que ficar sem noticia sai (e aparece em "Saíram recentemente")
    for k in list(cards):
        c = cards[k]
        c["n"] = [x for x in c["n"] if _post_valido(x, agora)]
        c["e"] = [x for x in c.get("e") or [] if _post_valido(x, agora)]
        if not c["n"]:
            if c.get("visivel"):
                _saiu(estado, c.get("rotulo"), c.get("aba"), "as notícias sobre ele ficaram antigas "
                      f"(mais de {JANELA_DIAS // 30} meses ou de um concurso de ano anterior)", (c.get("r") or {}).get("l", ""))
            del cards[k]
            (auto.get("pci") or {}).pop(k, None)
    forcar = os.environ.get("FORCAR", "").lower() == "true"          # "Reler todas as paginas"
    orcamento = {"verif": VERIF_POR_RODADA, "ler": LER_POR_RODADA}
    if forcar or agora - auto.get("q", 0) > FONTES_H * 3600:
        auto["q"] = agora
        _prebaixar(cfg_auto, baixar)                 # v138: todas as fontes de uma vez, em paralelo
        for aba, regra in cfg_auto.items():
            if not isinstance(regra, dict):
                continue
            exigir = re.compile(_sem_acento(regra.get("exigir") or "."))
            excluir = re.compile(_sem_acento(regra["excluir"])) if regra.get("excluir") else None
            ignorar = [re.compile(_sem_acento(p)) for p in regra.get("ignorar") or []]
            achados = []
            for fonte in regra.get("fontes") or []:
                if isinstance(fonte, dict) and fonte.get("tipo") == "google_noticias":
                    achados += _gnews_lista(fonte, baixar, dias=JANELA_DIAS) or []
                elif isinstance(fonte, dict) and fonte.get("url"):
                    achados += _blog_lista(fonte, baixar, dias=JANELA_DIAS) or []
            etapas = []
            for n in achados:
                t = _sem_acento(n["t"])
                if (excluir and excluir.search(t)) or any(p.search(t) for p in ignorar) or not exigir.search(t):
                    continue
                if not _post_valido(n, agora):
                    continue                          # noticia velha ou de concurso de ano anterior
                if _JA_ACONTECEU.search(t):           # prova, gabarito, resultado: o edital ja saiu
                    if not _ano_velho(n["t"], n["d"], so_nome=False):   # resultado de concurso antigo nao conta
                        ch = chave_de(n["t"])
                        if ch:
                            etapas.append((f"{aba}:{ch[0]}", n))
                    continue
                if not _PREVISAO.search(t) or _FORA.search(t) or _SELECAO.search(t):
                    continue
                ch = chave_de(n["t"])
                if not ch:
                    continue
                if ch[0] in manuais.get(aba, set()):      # linha manual: o post vira o link de fonte do cartao
                    mp = auto.setdefault("manual_posts", {})
                    k_m = f"{aba}:{ch[0]}"
                    if n["d"] >= (mp.get(k_m) or {}).get("d", 0):
                        mp[k_m] = n
                    continue
                if regra.get("regiao") == "nordeste_ou_nacional" and not _regiao_da_chave(ch[0], n["t"], regiao_ok):
                    continue
                if regra.get("regiao") != "nordeste_ou_nacional" and regra.get("so_nordeste_ou_nacional_se_uf"):
                    if not _regiao_da_chave(ch[0], n["t"], None):
                        continue
                k = f"{aba}:{ch[0]}"
                c = cards.setdefault(k, {"aba": aba, "chave": ch[0], "rotulo": ch[1], "n": [], "s": "anunciado",
                                         "nasceu": None, "edital_desde": None, "visivel": False})
                if n["l"] not in {x["l"] for x in c["n"]}:
                    c["n"].append(n)
            for k, n in etapas:                       # so conta para concurso que ja tem cartao
                c = cards.get(k)
                if c is not None and n["l"] not in {x["l"] for x in c.get("e") or []}:
                    c.setdefault("e", []).append(n)
            # avalia os cartoes desta aba (os de noticia mais nova primeiro: recebem antes as buscas)
            area = _regra_area(regra)
            for k, c in sorted(cards.items(), key=lambda kv: -max((x["d"] or 0 for x in kv[1]["n"]), default=0)):
                if c["aba"] != aba:
                    continue
                c["n"] = sorted(c["n"], key=lambda x: -x["d"])[:12]
                c["e"] = sorted(c.get("e") or [], key=lambda x: -x["d"])[:5]
                if not c["n"]:
                    continue
                tipo = c.get("tipo") or _tipo_da_chave(c["chave"])
                exige_area = bool(area) and tipo in area["tipos"]
                velho = agora - (c["n"][0]["d"] or agora) > DIAS_VERIFICAR * 86400
                if (velho or (exige_area and c.get("area") is not True)) and _apurar(c["n"])[1] \
                        and agora - c.get("verif", 0) > VERIF_H * 3600 and orcamento["verif"] > 0:
                    orcamento["verif"] -= 1
                    _verificar(c, aba, regra, area, baixar, agora)
                    c["n"] = sorted(c["n"], key=lambda x: -x["d"])[:12]
                    c["e"] = sorted(c.get("e") or [], key=lambda x: -x["d"])[:5]
                if exige_area and c.get("area") is not True:      # citou a area uma vez: fica confirmado
                    novo = _area_do_cartao(c, area, baixar, auto, orcamento, agora)
                    c["area"] = novo if novo is not None else c.get("area")
                ult_prev = c["n"][0]["d"] or 0
                ult_etapa = c["e"][0]["d"] if c["e"] else 0
                # a noticia mais nova ja e de prova/gabarito/resultado: o concurso ja passou (volta sozinho
                # se aparecer noticia de previsao mais nova)
                passou_antes, c["passou"] = c.get("passou"), bool(ult_etapa and ult_etapa > ult_prev)
                if c["passou"] and not passou_antes and c.get("visivel"):
                    _saiu(estado, c["rotulo"], aba, "a notícia mais recente já é de prova, gabarito ou resultado "
                          "(o concurso já aconteceu ou o edital já saiu)", c["e"][0]["l"])
                sit, pode = _apurar(c["n"])       # peso das fontes: boato de fonte fraca nao cria nem sobe cartao
                antes_vis, antes_sit = c["visivel"], c["s"]
                if _RANK[sit] > _RANK.get(c["s"], 0):
                    c["s"] = sit
                if sit == "edital" and not c.get("edital_desde"):
                    c["edital_desde"] = agora
                # v136: previsao velha precisa de verificacao; universidade/IF precisa da area confirmada
                conferido = agora - ult_prev <= DIAS_VERIFICAR * 86400 or bool(c.get("verif"))
                area_ok = (not exige_area) or c.get("area") is True
                c["obs"] = bool(pode and conferido and not c["passou"] and exige_area and c.get("area") is None)
                if antes_vis and exige_area and c.get("area") is False:
                    c["visivel"] = False
                    _saiu(estado, c["rotulo"], aba, f"as notícias sobre ele não citam vaga de {area['nome']}",
                          (c.get("r") or c["n"][0])["l"])
                    continue
                if antes_vis and c["obs"]:
                    c["visivel"] = False          # volta para "Em observação" ate a area ser confirmada
                    continue
                if pode and not antes_vis and conferido and area_ok and not c["passou"]:
                    c["visivel"] = True
                    c["nasceu"] = agora
                    c["m"], c["r"] = agora, c["n"][0]
                    c["anunciar"] = bool(auto.get("iniciado"))    # cartao novo: um aviso so (nada na 1a rodada)
                elif antes_vis and c["s"] != antes_sit:
                    c["m"], c["r"] = agora, c["n"][0]
                    if auto.get("iniciado") and not c["passou"]:
                        kav = f"auto:{k}:{c['s']}"
                        avisar(_titulo_aviso(kav, c), c["n"][0]["l"],
                               f"Notícia: {c['n'][0]['t']} ({c['n'][0].get('f') or 'fonte'}). "
                               f"Situação mudou de {_ROTULO.get(antes_sit, antes_sit)} para {_ROTULO.get(c['s'], c['s'])}.",
                               kav, aba)
                elif antes_vis:
                    c["r"] = c["n"][0]                # o link do cartao e sempre a noticia mais nova
        # cartoes novos: aviso "Novo previsto: Orgao · situacao", no maximo 5 por aba a cada rodada
        por_aba = {}
        for k, c in sorted(cards.items(), key=lambda kv: -max((x["d"] for x in kv[1]["n"]), default=0)):
            if c.get("visivel") and c.get("anunciar") and not c.get("passou") and por_aba.get(c["aba"], 0) < 5:
                por_aba[c["aba"]] = por_aba.get(c["aba"], 0) + 1
                c["anunciar"] = False
                post = c.get("r") or c["n"][0]
                fontes = ", ".join(f["f"] for f in _fontes(c))
                avisar(_titulo_aviso(f"novo:{k}", c), post["l"],
                       f"Notícia: {post['t']}. Situação: {_ROTULO.get(c['s'], c['s'])}. "
                       f"Fontes: {fontes or post.get('f') or 'blog'}. Cartão na subpágina Previstos do site.",
                       f"novo:{k}", c["aba"])
        auto["iniciado"] = True
        # limpeza: sem noticia ha JANELA_DIAS, ou em edital ha 30 dias
        for k in list(cards):
            c = cards[k]
            ultima = max((x["d"] for x in c["n"]), default=0)
            if agora - ultima > JANELA_DIAS * 86400 or (c.get("edital_desde") and agora - c["edital_desde"] > 30 * 86400) \
                    or c.get("chave") in manuais.get(c["aba"], set()):
                if c.get("chave") not in manuais.get(c["aba"], set()) and c.get("visivel"):
                    _saiu(estado, c.get("rotulo"), c.get("aba"),
                          "30 dias depois do edital" if c.get("edital_desde") and agora - c["edital_desde"] > 30 * 86400
                          else f"{JANELA_DIAS // 30} meses sem notícia nova", (c.get("r") or {}).get("l", ""))
                del cards[k]
    saida = []
    for k, c in cards.items():
        if c.get("obs") and not c.get("visivel") and not c.get("passou") and c.get("n"):
            ult = c.get("r") or c["n"][0]
            area = _regra_area((cfg_auto.get(c["aba"]) or {}))
            saida.append({"nome": c["rotulo"], "aba": c["aba"], "tipo": c.get("tipo") or _tipo_da_chave(c["chave"]),
                          "situacao": c["s"], "auto": True, "observacao": True,
                          "obs_motivo": f"vaga de {(area or {}).get('nome', 'sua área')} ainda não confirmada",
                          "resumo": ult["t"], "link": ult["l"], "fonte": ult.get("f") or "",
                          "fontes": _fontes(c), "n_noticias": len(c["n"]), "nasceu": c.get("nasceu"),
                          "data_noticia": ult.get("d"),
                          "mudou": c.get("m") or ult.get("d") or agora})
            continue
        if not c.get("visivel") or c.get("passou") or not c.get("n"):
            continue
        pci_c = auto.setdefault("pci", {}).get(k) or {}
        if agora - pci_c.get("q", 0) > CACHE_H * 3600:
            termo = c.get("pci_termo") or re.sub(r"\s*\(.*?\)", "", c["rotulo"]).strip()
            achado = _no_pci(cliente_pci, termo)
            tinha = bool(pci_c.get("p"))
            pci_c = {"q": agora, "p": pci_c.get("p") if achado is None else achado}
            auto["pci"][k] = pci_c
            p = pci_c.get("p") or {}
            if p and not tinha:                   # o PCI achou o edital: e mudanca, vira aviso
                c["m"] = agora
                avisar(_titulo_aviso(f"auto:{k}:pci", c, p), p.get("link") or c["n"][0]["l"],
                       f"{p.get('titulo') or ''}. Inscrições de {_br(p.get('inicio'))} a {_br(p.get('fim'))}. "
                       "Agora está em Editais abertos.", f"auto:{k}:pci", c["aba"])
        if pci_c.get("p") and _SELECAO.search(_sem_acento(pci_c["p"].get("titulo") or "")):
            pci_c["p"] = None                  # achado antigo era selecao temporaria
        ult = c.get("r") or c["n"][0]
        if re.search(r"\breda\b|regime especial de direito administrativo", _sem_acento(ult.get("t") or "")):
            continue                           # v158: REDA (temporario, ex.: SEC BA) nao e concurso previsto
        saida.append({**(c.get("info") or {}),
                      "data_noticia": ult.get("d"),
                      "nome": c["rotulo"], "aba": c["aba"], "tipo": c.get("tipo") or _tipo_da_chave(c["chave"]),
                      "situacao": "edital" if pci_c.get("p") else c["s"], "auto": True,
                      "resumo": ult["t"], "link": ult["l"], "fonte": ult.get("f") or "",
                      "fontes": _fontes(c), "n_noticias": len(c["n"]),
                      "nasceu": c.get("nasceu"), "verificado": c.get("verif"),
                      "area_ok": (_regra_area(cfg_auto.get(c["aba"]) or {}) or {}).get("nome") if c.get("area") else None,
                      "confianca": _confianca(c["n"]),
                      "pci_achado": pci_c.get("p") or None,
                      "mudou": c.get("m") or c.get("nasceu") or ult.get("d") or agora})
    for k in [k for k in (auto.get("pci") or {}) if k not in cards]:
        del auto["pci"][k]
    return saida


# ---------------------------------------------------------------- Google Noticias, sem fofoca
# Cada noticia vale pelo site que a publicou (o Google Noticias informa o site de origem):
#   3 = oficial (gov.br, leg.br, jus.br, mp.br, edu.br, diario oficial, Agencia Brasil);
#   2 = portais especializados em concurso (Gran, Folha Dirigida, JC Concursos, Direcao, PCI...);
#   1 = jornais conhecidos (G1, Folha, Estadao, jornais do Nordeste...);
#   0 = qualquer outro site: ignorado (e de onde vem a maior parte da fofoca).
# Regras (_apurar): a mesma manchete copiada por varios sites conta uma vez; titulo especulativo
# ("?", "pode sair", "expectativa", "rumor"...) nunca sobe a situacao; para valer "autorizado" ou
# "edital" e preciso soma >= 2 (uma fonte oficial ou especializada, ou dois jornais); para o cartao
# existir sendo so "anunciado", soma >= 3 em posts diferentes (ex.: dois do Gran, ou Gran + jornal).
_OFICIAL = (".gov.br", ".leg.br", ".jus.br", ".mp.br", ".edu.br", ".def.br", "agenciabrasil.ebc.com.br")
_ESPECIALIZADO = {"grancursosonline.com.br", "estrategia.com", "estrategiaconcursos.com.br", "qconcursos.com",
                  "jcconcursos.com.br", "direcaoconcursos.com.br", "novaconcursos.com.br", "pciconcursos.com.br",
                  "acheconcursos.com.br", "concursosnobrasil.com", "focusconcursos.com.br",
                  "conectaprofessores.com"}   # v163
_JORNAIS = {"globo.com", "uol.com.br", "estadao.com.br", "correiobraziliense.com.br", "metropoles.com",
            "cnnbrasil.com.br", "poder360.com.br", "exame.com", "folhape.com.br", "diariodepernambuco.com.br",
            "ne10.uol.com.br", "opovo.com.br", "verdesmares.com.br", "atarde.com.br", "correio24horas.com.br",
            "tribunadonorte.com.br", "imirante.com", "oestadoma.com", "cidadeverde.com", "meionorte.com",
            "gp1.com.br", "tnh1.com.br", "gazetaweb.com", "infonet.com.br", "jornaldaparaiba.com.br",
            "clickpb.com.br", "portalcorreio.com.br", "campograndenews.com.br", "correiodoestado.com.br",
            "bahianoticias.com.br", "jornaldocommercio.com.br", "agorarn.com.br", "portaln10.com.br"}
_ESPECULA = re.compile(r"\?|boato|rumor|especula|sera que|pode (?:sair|abrir|ter|ser)|deve(?:ra)? (?:sair|abrir|ter)|"
                       r"vem ai|expectativa|aguardad|promet|possivel|possibilidade|cotad|sonho|quando sai")


def _peso(dom):
    dom = (dom or "").lower().removeprefix("www.")
    if not dom:
        return 0
    if ("." + dom).endswith(_OFICIAL):          # v134: "gov.br" puro (www.gov.br/saude...) tambem e oficial
        return 3
    if any(dom == d or dom.endswith("." + d) for d in _ESPECIALIZADO):
        return 2
    if any(dom == d or dom.endswith("." + d) for d in _JORNAIS):
        return 1
    return 0


def _peso_post(x):
    if x.get("semente"):
        return 0
    dom = x.get("dom") or urllib_host(x.get("l") or "")
    return _peso(dom)


def urllib_host(url):
    from urllib.parse import urlsplit
    return urlsplit(url).netloc.lower().removeprefix("www.")


def _apurar(posts):
    """(situacao, pode_existir) a partir dos posts do cartao, com o peso de cada fonte."""
    manchetes = {}                            # mesma manchete em varios sites: conta uma vez (a de maior peso)
    for x in posts:
        if x.get("semente"):
            continue
        k = re.sub(r"\W+", " ", _sem_acento(x["t"])).strip()[:90]
        if _peso_post(x) > manchetes.get(k, (0, None))[0]:
            manchetes[k] = (_peso_post(x), x)
    niveis = ("anunciado", "autorizado", "banca", "edital")
    soma = dict.fromkeys(niveis, 0)
    for peso, x in manchetes.values():
        nivel = "anunciado" if _ESPECULA.search(_sem_acento(x["t"])) else _situacao_titulo(x["t"])
        for n in niveis:                                     # quem diz "edital" tambem confirma os niveis abaixo
            if _RANK[n] <= _RANK[nivel]:
                soma[n] += peso
    sit = next((n for n in reversed(niveis[1:]) if soma[n] >= (1 if n == "edital" else 2)), "anunciado")
    pode = sit != "anunciado" or soma["anunciado"] >= 2
    return sit, pode


def _url_gnews(busca, dias):
    import urllib.parse
    return ("https://news.google.com/rss/search?hl=pt-BR&gl=BR&ceid=BR:pt-419&q="
            + urllib.parse.quote(f"{busca} when:{dias}d"))


def _urls_das_fontes(cfg_auto):
    """Enderecos de todas as fontes de todas as abas, sem repetir (a mesma busca em duas abas
    e baixada uma vez so: baixar_uma_vez guarda a resposta durante a rodada)."""
    urls = []
    for regra in cfg_auto.values():
        if not isinstance(regra, dict):
            continue
        for fonte in regra.get("fontes") or []:
            if isinstance(fonte, dict) and fonte.get("tipo") == "google_noticias":
                urls += [_url_gnews(b, JANELA_DIAS) for b in fonte.get("buscas") or []]
            elif isinstance(fonte, dict) and fonte.get("url"):
                urls.append(str(fonte["url"]))
    return list(dict.fromkeys(urls))


def _prebaixar(cfg_auto, baixar, ao_mesmo_tempo=8):
    """v138: baixa em paralelo as primeiras paginas de todas as fontes (sites diferentes nao esperam
    uns pelos outros; o mesmo site continua respeitando o intervalo de esperar_vez). Depois o laco
    de cada aba le da memoria. Falha aqui nao importa: o laco tenta de novo e registra o erro."""
    from concurrent.futures import ThreadPoolExecutor
    urls = _urls_das_fontes(cfg_auto)
    if len(urls) < 2:
        return
    t0 = time.time()

    def um(url):
        try:
            baixar(url)
            return True
        except Exception:                          # noqa: BLE001
            return False
    with ThreadPoolExecutor(max_workers=ao_mesmo_tempo) as ex:
        ok = sum(ex.map(um, urls))
    print(f"[PREVISTOS] {ok} de {len(urls)} fontes baixadas em paralelo em {time.time() - t0:.1f} s")


def _gnews_lista(fonte, baixar, dias=30):
    """Noticias do Google Noticias (RSS de busca) com o site de origem; sites sem peso ficam de fora."""
    saida, vistos = [], set()
    for busca in fonte.get("buscas") or []:
        url = _url_gnews(busca, dias)
        try:
            raiz = ET.fromstring(baixar(url).content)
        except Exception as exc:                   # noqa: BLE001 - noticia e acessorio
            print(f"[PREVISTOS] Google Notícias '{busca}' indisponível: {str(exc)[:80]}")
            DIAG.append({"nome": "Google Notícias", "url": busca, "n": None, "erro": str(exc)[:100]})
            continue
        n_ok = n_fora = 0
        for it in raiz.iter("item"):
            titulo = (it.findtext("title") or "").strip()
            link = (it.findtext("link") or "").strip()
            src = it.find("source")
            nome = (src.text or "").strip() if src is not None else ""
            dom = urllib_host(src.get("url") or "") if src is not None else ""
            if not titulo or not link or link in vistos:
                continue
            vistos.add(link)
            if nome and titulo.endswith(" - " + nome):
                titulo = titulo[: -len(nome) - 3]
            if _peso(dom) == 0:
                n_fora += 1
                continue                               # site desconhecido: fora
            try:
                quando = parsedate_to_datetime(it.findtext("pubDate") or "").timestamp()
            except (TypeError, ValueError):
                quando = 0
            saida.append({"t": titulo, "l": link, "d": quando, "f": nome or dom, "dom": dom})
            n_ok += 1
        print(f"[PREVISTOS] Google Notícias '{busca}': {n_ok} de sites conhecidos, {n_fora} de outros sites ignorados")
    return saida


DIAG = []          # o que cada feed de blog devolveu nesta rodada (vai para o log e para a subpagina)
TEXTOS = {}        # v136: link -> texto do post que veio no proprio feed (so nesta rodada; nao vai para o estado)
_NS_CONTEUDO = "{http://purl.org/rss/1.0/modules/content/}encoded"


def _texto_html(html):
    import warnings
    from bs4 import BeautifulSoup
    warnings.filterwarnings("ignore", module="bs4")
    return BeautifulSoup(html or "", "html.parser").get_text(" ", strip=True)


def _blog_lista(fonte, baixar, dias=30):
    """Posts recentes de um feed RSS de blog: [{t, l, d, f}].

    fonte: {nome, url, categoria (regex opcional sobre as <category> do post), paginas (opcional),
            nao_titulo (regex opcional: post cujo titulo casa fica de fora)}.
    O Gran so tem o feed geral (os de categoria devolvem HTML): ali "categoria" filtra os posts."""
    nome = str(fonte.get("nome") or "")
    filtro = re.compile(_sem_acento(fonte["categoria"])) if fonte.get("categoria") else None
    # v163: "nao_titulo" (regex sobre o titulo sem acento, minusculo): ex.: Prova Nacional Docente no Conecta
    fora_t = re.compile(_sem_acento(fonte["nao_titulo"])) if fonte.get("nao_titulo") else None
    limite = time.time() - dias * 86400
    saida, vistos = [], set()
    for pag in range(1, int(fonte.get("paginas") or 1) + 1):
        url = str(fonte["url"]) + ("" if pag == 1 else ("&" if "?" in str(fonte["url"]) else "?") + f"paged={pag}")
        try:
            raiz = ET.fromstring(baixar(url).content)
        except Exception as exc:                   # noqa: BLE001 - noticia e acessorio
            print(f"[PREVISTOS] feed {nome} ({url}) indisponível: {str(exc)[:80]}")
            if pag == 1:
                DIAG.append({"nome": nome, "url": url, "n": None, "erro": str(exc)[:100]})
            break
        novos = 0
        for it in raiz.iter("item"):
            titulo = re.sub(r"\s+", " ", it.findtext("title") or "").strip()
            link = (it.findtext("link") or "").strip()
            if not titulo or not link or link in vistos:
                continue
            vistos.add(link)
            novos += 1
            if filtro and not any(filtro.search(_sem_acento(c.text or "")) for c in it.iter("category")):
                continue
            if fora_t and fora_t.search(_sem_acento(titulo).lower()):
                continue
            try:
                quando = parsedate_to_datetime(it.findtext("pubDate") or "").timestamp()
            except (TypeError, ValueError):
                quando = 0
            if quando and quando < limite:
                continue
            corpo = it.findtext(_NS_CONTEUDO) or it.findtext("description") or ""
            if corpo:
                try:
                    TEXTOS[link] = _texto_html(corpo)[:60000]
                except Exception:                      # noqa: BLE001 - texto e so para conferir a area
                    pass
            saida.append({"t": titulo, "l": link, "d": quando, "f": nome, "dom": urllib_host(link)})
        if pag == 1:
            DIAG.append({"nome": nome, "url": url, "n": novos, "erro": None})
        if not novos:
            break
    print(f"[PREVISTOS] feed {nome} ({fonte['url']}): {len(saida)} posts aproveitáveis")
    saida.sort(key=lambda x: -x["d"])
    return saida


# ---------------------------------------------------------------- v138: busca uma vez por dia
# A busca de previstos (Google Noticias, blogs de concurso, PCI, leitura das noticias) roda na primeira
# rodada do dia a partir das 7h (a das 7h17). As outras rodadas reaproveitam a lista guardada no
# estado. Roda fora de hora se: e a primeira vez, a configuracao dos previstos mudou, marcou-se
# "Reler todas as paginas" ou a ultima busca tem mais de 30 horas (rodada das 7h17 que falhou).
HORA_BUSCA = 7
FUSO = datetime.timezone(datetime.timedelta(hours=-3))


def _assinatura(config):
    import hashlib
    import json
    partes = [config.get(k) for k in ("previstos", "previstos_semente", "previstos_auto")]
    return hashlib.sha1(json.dumps(partes, sort_keys=True, default=str).encode()).hexdigest()[:12]


def busca_do_dia(estado, config, agora=None, forcar=None):
    """(True, motivo) se esta rodada deve buscar previstos; (False, motivo) se reaproveita a lista."""
    agora = agora or time.time()
    if forcar is None:
        forcar = os.environ.get("FORCAR", "").lower() == "true"
    reg = estado.get("_previstos_rodada") or {}
    local = datetime.datetime.fromtimestamp(agora, FUSO)
    if forcar:
        return True, "pedido de reler todas as páginas"
    if not isinstance(reg.get("lista"), list):
        return True, "primeira busca"
    if reg.get("cfg") != _assinatura(config):
        return True, "a configuração dos previstos mudou"
    if reg.get("dia") == local.date().isoformat():
        return False, f"já buscados hoje às {datetime.datetime.fromtimestamp(reg.get('q', 0), FUSO):%Hh%M}"
    if local.hour >= HORA_BUSCA:
        return True, "busca do dia"
    if agora - reg.get("q", 0) > 30 * 3600:
        return True, "a última busca tem mais de 30 horas"
    return False, f"a busca do dia é a partir das {HORA_BUSCA}h"


def guardar_busca(estado, config, lista, agora=None):
    import json
    agora = agora or time.time()
    estado["_previstos_rodada"] = {
        "q": round(agora), "dia": datetime.datetime.fromtimestamp(agora, FUSO).date().isoformat(),
        "cfg": _assinatura(config), "lista": json.loads(json.dumps(lista, default=str))}


def lista_guardada(estado):
    return list((estado.get("_previstos_rodada") or {}).get("lista") or [])


def montar(config, estado, cliente_pci, baixar, regiao_ok=None):
    """Lista pronta para a pagina, na ordem: edital, autorizado, recursos, anunciado."""
    linhas = [x for x in config.get("previstos") or [] if isinstance(x, dict) and x.get("nome")]
    sem_fonte = [str(x["nome"]) for x in linhas if not str(x.get("link") or "").startswith("http")]
    if sem_fonte:                       # toda linha precisa de fonte: sem "link:" nao aparece no site
        print(f"[PREVISTOS] {len(sem_fonte)} linhas sem fonte ficaram de fora: {', '.join(sem_fonte)}")
    linhas = [x for x in linhas if str(x["nome"]) not in sem_fonte]
    cache = estado.setdefault("_previstos", {})
    avisos = estado.setdefault("_previstos_avisos", [])
    agora = time.time()
    saida = []

    def avisar(titulo, link, texto, chave, aba):
        if link and not any(a["k"] == chave for a in avisos):
            avisos.append({"t": titulo, "l": link, "x": texto, "d": agora, "k": chave, "a": aba})
    for x in linhas:
        nome = str(x["nome"])
        aba = str(x.get("aba") or "concursos")
        c = cache.get(nome) or {}
        if agora - c.get("q", 0) > CACHE_H * 3600:
            novo = {"q": agora, "s": c.get("s"), "m": c.get("m")}
            if x.get("pci"):
                achado = _no_pci(cliente_pci, str(x["pci"]))
                novo["p"] = c.get("p") if achado is None else achado
            c = novo
            cache[nome] = c
        item = dict(x)
        item["situacao"] = str(x.get("situacao") or "anunciado")
        item["aba"] = aba
        item["pci_achado"] = c.get("p") or None
        if item["pci_achado"]:
            item["situacao"] = "edital"
        if c.get("p") and _SELECAO.search(_sem_acento(c["p"].get("titulo") or "")):
            c["p"] = None                      # achado antigo era selecao temporaria
            item["pci_achado"] = None
            item["situacao"] = str(x.get("situacao") or "anunciado")
        antes = c.get("s")
        subiu = antes and ORDEM.get(item["situacao"], 5) < ORDEM.get(antes, 5)
        if subiu:
            pci = item["pci_achado"] or {}
            if pci:
                titulo = f"Previsto virou edital: {nome} · " + ("abre em breve" if pci.get("em_breve")
                                                                 else "inscrições abertas")
                texto = (f"{pci.get('titulo') or ''}. Inscrições de {_br(pci.get('inicio'))} a {_br(pci.get('fim'))}."
                         + (f" {pci['vagas']}." if pci.get("vagas") else ""))
            else:
                titulo = f"Previsto avançou: {nome} · agora {_ROTULO.get(item['situacao'], item['situacao'])}"
                texto = f"Situação mudou de {_ROTULO.get(antes, antes)} para " \
                        f"{_ROTULO.get(item['situacao'], item['situacao'])}. {x.get('resumo') or ''}"
            link = pci.get("link") or x.get("link") or ""
            avisar(titulo, (link + "#" if link else "") and f"{link}#previsto-{item['situacao']}",
                   texto.strip(), f"s:{nome}:{item['situacao']}", aba)
        if subiu:
            c["m"] = agora
        elif not c.get("m") or c.get("m_v") != 2:     # sem data propria (ou da v115 inicial): a da conferencia
            c["m"] = _ts_iso(x.get("atualizado")) or c.get("m") or agora
        if antes and antes != item["situacao"] and not subiu:
            c["m"] = _ts_iso(x.get("atualizado")) or agora   # voltou ou mudou na mao
        c["m_v"] = 2
        c["s"] = item["situacao"]
        item["mudou"] = c["m"]
        cache[nome] = c
        saida.append(item)
    for velho in [k for k in cache if k not in {str(x["nome"]) for x in linhas}]:
        del cache[velho]
    manuais = {}
    for x in linhas:
        manuais.setdefault(str(x.get("aba") or "concursos"), set()).update(_chaves_manuais(x))
    try:
        saida += _descobrir(config, estado, baixar, regiao_ok, manuais, cliente_pci, avisar, agora)
    except Exception as exc:                       # noqa: BLE001 - descoberta nunca derruba a rodada
        print(f"[PREVISTOS] descoberta automática falhou: {exc}")
    posts = (estado.get("_prev_auto") or {}).get("manual_posts") or {}
    for item in saida:
        if item.get("auto"):
            continue
        cands = [posts.get(f"{item['aba']}:{ch}") for ch in _chaves_manuais(item)]
        cands = [p_ for p_ in cands if p_ and agora - (p_.get("d") or 0) < 90 * 86400]
        if cands:
            item["post"] = max(cands, key=lambda p_: p_.get("d") or 0)
    avisos[:] = [a for a in avisos if agora - a["d"] < DIAS_AVISO * 86400
                 and not str(a.get("k", "")).startswith("n:")            # "nova noticia" (versoes antigas)
                 and not str(a.get("t", "")).startswith("[Novo previsto]")]
    saida = [i for i in saida if not (i.get("aba", "concursos") == "concursos"
                                       and policial_ou_militar(i["nome"], i.get("tipo"), i.get("resumo")))]
    # edital achado no PCI: o aviso "[PREVISTO] ... edital encontrado" ja saiu no feed e o concurso
    # aparece na lista principal; deixa de ser previsto
    for i in saida:
        if i.get("pci_achado"):
            _saiu(estado, i["nome"], i.get("aba"), "edital encontrado no PCI (agora está na lista principal)",
                  i["pci_achado"].get("link", ""))
    saida = [i for i in saida if not i.get("pci_achado")]
    # edital publicado (pelos blogs/noticias): o aviso "[PREVISTO] ... agora edital publicado" ja saiu
    # no feed; o concurso deixa de ser previsto e passa a ser procurado na lista principal
    ja = {s["n"] for s in estado.get("_prev_saidas") or []}
    for i in saida:
        if i["situacao"] == "edital" and i["nome"] not in ja:
            _saiu(estado, i["nome"], i.get("aba"), "edital publicado (deve aparecer na lista principal)", i.get("link", ""))
    saida = [i for i in saida if i["situacao"] != "edital"]
    try:
        passados = _ja_passou(saida, estado, baixar)
        saida = [i for i in saida if i["nome"] not in passados]
    except Exception as exc:                       # noqa: BLE001
        print(f"[PREVISTOS] leitura das notícias falhou: {exc}")
    saida.sort(key=lambda i: (ORDEM.get(i["situacao"], 5), i.get("tipo") or "", i["nome"]))
    saidas = estado.setdefault("_prev_saidas", [])
    saidas[:] = [s for s in saidas if agora - s["d"] < SAIDAS_DIAS * 86400
                 and s["n"] not in {i["nome"] for i in saida}]          # voltou: sai da lista de saidas
    return saida + [{"saiu": True, "nome": s["n"], "aba": s["a"], "motivo": s["m"], "quando": s["d"], "link": s["l"]}
                    for s in saidas]


# ---------------------------------------------------------------- datas lidas na noticia de origem
_MESES_N = {m: i + 1 for i, m in enumerate(["janeiro", "fevereiro", "marco", "abril", "maio", "junho", "julho",
                                             "agosto", "setembro", "outubro", "novembro", "dezembro"])}
_DATA_NUM = re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b")
_DATA_EXT = re.compile(r"\b(\d{1,2})(?:º|o)? de (" + "|".join(_MESES_N) + r") de (\d{4})\b")
_DE_EDITAL = re.compile(r"edita(?:l|is)|inscric|abre concurso|concurso aberto|abertas?\b|publicad")
_DE_PREVISAO = re.compile(r"previst|autoriz|solicit|comissao|pode (?:sair|abrir)|deve (?:sair|abrir)|em breve|novo concurso")
RELER_NOTICIA_DIAS = 3
NOTICIAS_POR_RODADA = 40         # v138: por busca diaria (antes 15 por rodada, 6 rodadas por dia)


def datas_do_texto(texto):
    """Timestamps (meio-dia, horario de Brasilia) de todas as datas citadas no texto (sem acento, minusculo)."""
    saida = []
    for d, m, a in [(int(x), int(y), int(z)) for x, y, z in _DATA_NUM.findall(texto)] + \
                   [(int(x), _MESES_N[y], int(z)) for x, y, z in _DATA_EXT.findall(texto)]:
        try:
            saida.append(datetime.datetime(a, m, d, 15, tzinfo=datetime.timezone.utc).timestamp())
        except ValueError:
            continue
    return saida


_ETAPA = re.compile(r"inscric|prova|exame|gabarito|resultado|isencao|homolog|aplicac|matricula|convoca")


def _datas_de_etapa(texto):
    """Datas que aparecem perto (ate 140 caracteres antes) de uma palavra de etapa do concurso."""
    saida = []
    for rx in (_DATA_NUM, _DATA_EXT):
        for m in rx.finditer(texto):
            if _ETAPA.search(texto[max(0, m.start() - 140):m.start()]):
                saida += datas_do_texto(m.group(0))
    return saida


def _ler_noticia(link, baixar):
    """{"q", "fim": data mais nova citada, "edital": a noticia e de edital ja aberto}; None se nao abriu."""
    from bs4 import BeautifulSoup
    html = baixar(link).text
    sopa = BeautifulSoup(html, "html.parser")
    meta = sopa.find("meta", property="og:title")
    titulo = _sem_acento((meta.get("content") if meta else "") or (sopa.title.string if sopa.title else "") or "")
    for lixo in sopa(["script", "style", "nav", "footer", "aside", "form", "header"]):
        lixo.decompose()
    corpo = sopa.find("article") or sopa.find("main") or sopa.body or sopa
    texto = _sem_acento(corpo.get_text(" ", strip=True))[:60000]
    agora = time.time()
    # so as datas de etapas do concurso (as de outras noticias da pagina nao contam)
    datas = [t for t in _datas_de_etapa(texto) if agora - 3 * 365 * 86400 < t < agora + 3 * 365 * 86400]
    anos = [int(a) for a in re.findall(r"\b(20[2-4]\d)\b", titulo)]
    return {"q": round(agora), "fim": max(datas) if datas else None, "n": len(datas),
            "edital": bool(_DE_EDITAL.search(titulo)) and not _DE_PREVISAO.search(titulo),
            "ano": max(anos) if anos else None}


def _ja_passou(saida, estado, baixar):
    """Le a noticia de origem de cada cartao (guardada por alguns dias) e devolve os nomes dos cartoes
    cuja noticia e de um edital ja aberto e cuja data mais nova ja passou: esse concurso nao e mais previsto."""
    lidas = estado.setdefault("_prev_noticias", {})
    agora, lidas_agora, passados = time.time(), 0, set()
    # v138: as noticias que vao ser lidas nesta busca sao baixadas antes, em paralelo
    a_ler = []
    for item in saida:
        link = (item.get("post") or {}).get("l") or item.get("link") or ""
        info = lidas.get(link)
        if not item.get("pci_achado") and link.startswith("http") and "news.google." not in link \
                and (info is None or agora - info.get("q", 0) > RELER_NOTICIA_DIAS * 86400):
            a_ler.append(link)
    _prebaixar({"x": {"fontes": [{"url": u} for u in dict.fromkeys(a_ler[:NOTICIAS_POR_RODADA])]}}, baixar)
    for item in saida:
        if item.get("pci_achado"):
            continue                         # edital aberto no PCI: o cartao continua (e o aviso certo)
        link = (item.get("post") or {}).get("l") or item.get("link") or ""
        if not link.startswith("http") or "news.google." in link:
            continue                         # o Google Noticias so redireciona: nao da para ler
        info = lidas.get(link)
        if (info is None or agora - info.get("q", 0) > RELER_NOTICIA_DIAS * 86400) and lidas_agora < NOTICIAS_POR_RODADA:
            lidas_agora += 1
            try:
                novo = _ler_noticia(link, baixar)
                novo["conf"] = (info or {}).get("conf", 0)
                info = lidas[link] = novo
            except Exception as exc:          # noqa: BLE001 - noticia que nao abre nao derruba o cartao
                print(f"[PREVISTOS] não consegui ler a notícia de {item['nome']}: {exc}")
                continue
        if not info:
            continue
        item["noticia_fim"] = info.get("fim")
        ano_fim = time.gmtime(info["fim"]).tm_year if info.get("fim") else None
        passou = (info.get("edital") and info.get("fim") and info["fim"] < agora - 2 * 86400
                  and not (info.get("ano") and ano_fim and info["ano"] > ano_fim))   # titulo fala do proximo concurso
        if not passou:
            info["conf"] = 0
        elif info.get("q", 0) >= agora - 60 and not info.get("conf"):
            info["conf"] = 1                  # 1a leitura que indica fim: confere de novo daqui a 6 h
            info["q"] = round(agora - RELER_NOTICIA_DIAS * 86400 + 20 * 3600)     # v138: na busca de amanha
            print(f"[PREVISTOS] {item['nome']}: a notícia parece de edital já encerrado; confirmo na busca de amanhã")
        elif info.get("conf"):
            passados.add(item["nome"])
            quando = time.strftime('%d/%m/%Y', time.gmtime(info['fim']))
            _saiu(estado, item["nome"], item.get("aba"),
                  f"a notícia de origem é de um edital com datas já passadas (a mais nova, {quando})", link)
            print(f"[PREVISTOS] {item['nome']}: a notícia de origem é de um edital com datas já passadas "
                  f"(a mais nova, {quando}); saiu dos previstos")
    for velho in [k for k, v in lidas.items() if agora - v.get("q", 0) > 60 * 86400]:
        del lidas[velho]
    return passados


# policia e forcas armadas nao interessam na aba Fisica
POLICIAL_MILITAR = re.compile(r"\bpolic|\bpm\b|\bpc\b|bombeir|exercito|\bmarinha|aeronautica|forcas armadas|militar|"
                              r"esfcex|\bespcex|\beear\b|guarda municipal|policia penal|\bpenal\b|\bprf\b|"
                              r"\bpf\b|perit|pericia|politec|\bdepen\b")


# excecao: escolas e institutos militares e vagas de professor (ensino continua interessando)
ENSINO_MILITAR = re.compile(r"colegios? militar|colegio naval|colegio da policia|escola (?:naval|preparatoria|militar|de formacao)|"
                            r"\bime\b|instituto militar de engenharia|\bita\b|instituto tecnologico de aeronautica|"
                            r"\bafa\b|academia (?:da forca aerea|militar|de policia)|\baman\b|\bepcar\b|\bespcex\b|esfcex|"
                            r"magisterio|professor|docente|ensino")


def policial_ou_militar(*textos):
    t = _sem_acento(" ".join(str(x or "") for x in textos))
    return bool(POLICIAL_MILITAR.search(t)) and not ENSINO_MILITAR.search(t)


def _ts_iso(iso):
    try:
        return time.mktime(time.strptime(str(iso), "%Y-%m-%d")) + 12 * 3600   # meio-dia: nao vira o dia anterior no fuso
    except (TypeError, ValueError):
        return None


def _br(iso):
    try:
        return time.strftime("%d/%m/%Y", time.strptime(str(iso), "%Y-%m-%d"))
    except (TypeError, ValueError):
        return "?"




def situacao_do_aviso(a):
    """v140: em que etapa do funil o previsto estava quando o aviso saiu (anunciado, autorizado, banca...).
    Avisos novos guardam a etapa; os antigos sao lidos pela chave e pelo titulo."""
    if a.get("s") in _ROTULO:
        return a["s"]
    k, t = str(a.get("k") or ""), _sem_acento(str(a.get("t") or "")).lower()
    if k.endswith(":pci") or "virou edital" in t:
        return "edital"
    fim = k.rsplit(":", 1)[-1]
    if k.startswith(("s:", "auto:")) and fim in _ROTULO:
        return fim
    achados = [(t.rfind(_sem_acento(r)), s) for s, r in _ROTULO.items() if _sem_acento(r) in t]
    return max(achados)[1] if achados else "anunciado"


def rotulo_situacao(s):
    return _ROTULO.get(s, s or "anunciado")


def _cartao_do_aviso(a):
    k = str(a.get("k") or "")
    partes = k.split(":")
    return ":".join(partes[1:3]) if partes[0] in ("auto", "novo") and len(partes) > 2 else k


def visivel_no_site(lista, aba):
    """v142: (nomes, chaves) dos cartoes de previstos que o site mostra na aba (sem os que sairam ou
    estao so em observacao). O feed so leva aviso de previsto que esteja no site."""
    nomes, chaves = set(), set()
    for x in lista or []:
        if (x.get("aba") or "concursos") != aba or x.get("saiu") or x.get("observacao"):
            continue
        nome = str(x.get("nome") or "").strip()
        nomes.add(nome.lower())
        ch = chave_de("concurso " + nome.replace("(", " ").replace(")", " "))
        if ch:
            chaves.add(ch[0])
    return nomes, chaves


_NOME_DO_AVISO = re.compile(r"^(?:Novo previsto|Previsto avan[cç]ou|Previsto virou edital)[^:]*:\s*(.*?)\s·")


def itens_de_aviso(estado, aba="concursos", base="", visiveis=None):
    """Avisos dos ultimos 7 dias da aba, no formato de item de feed (feed proprio de previstos da aba).
    Contra flood: de cada concurso fica so o aviso mais recente (novo -> autorizado -> banca nao vira 3 itens).
    O guid segue o concurso e a etapa: a mesma mudanca nunca chega duas vezes ao leitor."""
    import hashlib
    avisos = sorted((a for a in estado.get("_previstos_avisos") or [] if (a.get("a") or "concursos") == aba),
                    key=lambda a: -a["d"])
    vistos, unicos = set(), []
    for a in avisos:
        c = _cartao_do_aviso({**a, "k": _aviso_canonico(str(a.get("k") or ""))})
        if c not in vistos:
            vistos.add(c)
            unicos.append(a)
    saida = []
    for a in unicos:
        if visiveis is not None:
            nomes, chaves = visiveis
            m = _NOME_DO_AVISO.match(re.sub(r"^\[PREVISTO\]\s*", "", a["t"]))
            ch = _cartao_do_aviso({**a, "k": _aviso_canonico(str(a.get("k") or ""))}).split(":")[-1]
            if not ((m and m.group(1).strip().lower() in nomes) or ch in chaves):
                continue
        rota = {"concursos": "fisica/previstos/", "farmacia": "farmacia/previstos/"}.get(aba, aba)   # v146: enderecos novos
        desc = a["x"] + (f" Todos os previstos: {base.rstrip('/')}/{rota}" if base else "")
        saida.append({"titulo": re.sub(r"^\[PREVISTO\]\s*", "", a["t"]), "link": a["l"], "descricao": desc,
                      "data": a["d"], "guid": hashlib.sha1(f"prev|{a.get('k')}".encode()).hexdigest()[:16],
                      "_previsto": True, "situacao": situacao_do_aviso(a)})
    return sorted(saida, key=lambda i: -i["data"])
