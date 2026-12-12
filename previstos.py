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

Avisos no feed da aba (feed com "avisos_previstos: <aba>"; true = concursos), por 7 dias, SO em dois casos:
  - o servico oficial do PCI achou o edital (aberto ou prestes a abrir);
  - a situacao subiu ou mudou (anunciado -> autorizado -> edital), na linha do feeds.yml ou no cartao automatico.
  - cartao novo: "[PREVISTO] Orgao (novo): titulo do post".
Todos os avisos vao para o feed da aba e para a lista principal e o Hoje (item sem prazo, sai em 7 dias).
Contra flood: de cada cartao so o aviso mais recente; dia com mais de 3 avisos vira um item de resumo.
Noticia nova sobre cartao que ja existe, sem mudanca de situacao, NAO vira aviso.
Cada cartao mostra a fonte e a data da ultima mudanca de situacao.
"""
import re
import time
import unicodedata
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

ORDEM = {"edital": 0, "autorizado": 1, "recursos": 2, "anunciado": 3, "encerrado": 9}
CACHE_H = 12
FONTES_H = 3                # blogs publicam muito: le a cada rodada (o workflow roda de 3 em 3 h ou mais)
DIAS_AVISO = 7
_ROTULO = {"edital": "edital publicado", "autorizado": "autorizado", "recursos": "cargos liberados",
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
#  - cartao sem noticia nova ha 90 dias, ou em "edital" ha 30 dias, sai sozinho.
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
                         r"abre inscric|abre (?:novo )?concurso|lanca edital|publica edital|edital lancad")
_SIT_AUTORIZ = re.compile(r"autoriz|banca (?:e |foi )?(?:definida|contratada|escolhida)|banca definida|"
                          r"comissao (?:e |foi )?(?:formada|instituida|organizadora)|decreto")
_PREVISAO = re.compile(r"autoriz|comissao|banca|previst|anunci|solicit|\bploa\b|\bloa\b|confirm|novo concurso|"
                       r"edital (?:em|deve|sai|ate|previsto)|vai abrir|deve abrir|em breve|planej|governador|novo edital|"
                       r"tera (?:novo )?(?:edital|concurso)|vai ter|deve ter|proximo (?:concurso|edital)|"
                       r"secretari[oa] (?:anuncia|confirma)|" + _SIT_EDITAL.pattern)
_FORA = re.compile(r"\bresultado|gabarito|convoca|nomea|nomeia|homolog|\brecursos?\b|aprovados|classifica|"
                   r"apostila|como estudar|o que estudar|salario de|\bprefeitura|municipa|\bcamara\b|\bsemed\b|"
                   r"\bsme\b|guarda municipal|vereador")


def _tokens(texto):
    return re.findall(r"[A-Za-zÀ-ÿ0-9][A-Za-zÀ-ÿ0-9/\-]*", texto)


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
        while j < len(toks) and _sem_acento(toks[j]).upper() in _VAZIAS:
            j += 1
        pegos, partes = [], []
        while j < len(toks) and len(pegos) < 3:
            ok, ps = _sigla(toks[j])
            if not ok:
                break
            pegos.append(toks[j])
            partes += ps
            j += 1
        partes = [p for p in partes if p not in _NAO_CHAVE]
        if not partes:
            continue
        uf = partes[-1] if partes[-1] in UFS and len(partes) > 1 else None
        base = partes[:-1] if uf else partes
        if not base:
            continue
        if base[0] in _EDU:
            if not uf:
                continue
            return f"EDU-{uf}", " ".join(pegos)
        if base[0] in _SAUDE:
            uf = uf or _SAUDE_UF.get(base[0])
            if not uf:
                continue
            return f"SAUDE-{uf}", " ".join(pegos)
        return "-".join(base + ([uf] if uf else [])), " ".join(pegos)
    return None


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
    return "edital" if _SIT_EDITAL.search(t) else "autorizado" if _SIT_AUTORIZ.search(t) else "anunciado"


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
    o PCI e consultado, e some em 90 dias sem novidade (30 dias depois de "edital")."""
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


_RANK = {"anunciado": 0, "recursos": 1, "autorizado": 2, "edital": 3}


def _descobrir(config, estado, baixar, regiao_ok, manuais, cliente_pci, avisar, agora):
    cfg_auto = config.get("previstos_auto") or {}
    auto = estado.setdefault("_prev_auto", {"q": 0, "cards": {}, "iniciado": False})
    cards = auto["cards"]
    _semear(config, auto, agora)
    # noticias do Google Noticias (versoes ate a v114) saem; cartao que ficar vazio some
    for k in list(cards):
        c = cards[k]
        c["n"] = [x for x in c["n"] if "news.google." not in x["l"] or x.get("dom")]   # so as das versoes antigas
        if c.get("r") and "news.google." in c["r"].get("l", "") and not c["r"].get("dom"):
            c["r"] = c["n"][0] if c["n"] else None
        if not c["n"]:
            del cards[k]
            (auto.get("pci") or {}).pop(k, None)
    if agora - auto.get("q", 0) > FONTES_H * 3600:
        auto["q"] = agora
        for aba, regra in cfg_auto.items():
            if not isinstance(regra, dict):
                continue
            exigir = re.compile(_sem_acento(regra.get("exigir") or "."))
            excluir = re.compile(_sem_acento(regra["excluir"])) if regra.get("excluir") else None
            ignorar = [re.compile(_sem_acento(p)) for p in regra.get("ignorar") or []]
            achados = []
            for fonte in regra.get("fontes") or []:
                if isinstance(fonte, dict) and fonte.get("tipo") == "google_noticias":
                    achados += _gnews_lista(fonte, baixar, dias=30) or []
                elif isinstance(fonte, dict) and fonte.get("url"):
                    achados += _blog_lista(fonte, baixar, dias=30) or []
            for n in achados:
                t = _sem_acento(n["t"])
                if not (exigir.search(t) and _PREVISAO.search(t)) or _FORA.search(t) or \
                        (excluir and excluir.search(t)) or any(p.search(t) for p in ignorar):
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
            # avalia os cartoes desta aba
            for k, c in cards.items():
                if c["aba"] != aba:
                    continue
                c["n"] = sorted(c["n"], key=lambda x: -x["d"])[:12]
                if not c["n"]:
                    continue
                rank = _RANK
                sit, pode = _apurar(c["n"])       # peso das fontes: boato de fonte fraca nao cria nem sobe cartao
                antes_vis, antes_sit = c["visivel"], c["s"]
                if rank[sit] > rank.get(c["s"], 0):
                    c["s"] = sit
                if sit == "edital" and not c.get("edital_desde"):
                    c["edital_desde"] = agora
                if pode and not antes_vis:
                    c["visivel"] = True
                    c["nasceu"] = agora
                    c["m"], c["r"] = agora, c["n"][0]
                    c["anunciar"] = bool(auto.get("iniciado"))    # cartao novo: um aviso so (nada na 1a rodada)
                elif antes_vis and c["s"] != antes_sit:
                    c["m"], c["r"] = agora, c["n"][0]
                    if auto.get("iniciado"):
                        avisar(f"[PREVISTO] {c['rotulo']}: agora {_ROTULO.get(c['s'], c['s'])}", c["n"][0]["l"],
                               c["n"][0]["t"], f"auto:{k}:{c['s']}", aba)
        # cartoes novos: aviso "[PREVISTO] Orgao (novo): titulo do post", no maximo 5 por aba a cada rodada
        por_aba = {}
        for k, c in sorted(cards.items(), key=lambda kv: -max((x["d"] for x in kv[1]["n"]), default=0)):
            if c.get("visivel") and c.get("anunciar") and por_aba.get(c["aba"], 0) < 5:
                por_aba[c["aba"]] = por_aba.get(c["aba"], 0) + 1
                c["anunciar"] = False
                post = c.get("r") or c["n"][0]
                avisar(f"[PREVISTO] {c['rotulo']} (novo): {post['t']}", post["l"],
                       f"Concurso previsto encontrado em {post.get('f') or 'blog'} "
                       f"(situação: {_ROTULO.get(c['s'], c['s'])}). Cartão na subpágina Previstos.",
                       f"novo:{k}", c["aba"])
        auto["iniciado"] = True
        # limpeza: sem noticia ha 90 dias, ou em edital ha 30 dias
        for k in list(cards):
            c = cards[k]
            ultima = max((x["d"] for x in c["n"]), default=0)
            if agora - ultima > 90 * 86400 or (c.get("edital_desde") and agora - c["edital_desde"] > 30 * 86400) \
                    or c.get("chave") in manuais.get(c["aba"], set()):
                del cards[k]
    saida = []
    for k, c in cards.items():
        if not c.get("visivel"):
            continue
        pci_c = auto.setdefault("pci", {}).get(k) or {}
        if agora - pci_c.get("q", 0) > CACHE_H * 3600:
            achado = _no_pci(cliente_pci, c.get("pci_termo") or c["rotulo"])
            tinha = bool(pci_c.get("p"))
            pci_c = {"q": agora, "p": pci_c.get("p") if achado is None else achado}
            auto["pci"][k] = pci_c
            p = pci_c.get("p") or {}
            if p and not tinha:                   # o PCI achou o edital: e mudanca, vira aviso
                c["m"] = agora
                avisar(f"[PREVISTO] {c['rotulo']}: " + ("edital encontrado, abre em breve" if p.get("em_breve")
                                                       else "edital encontrado, inscrições abertas"),
                       p.get("link") or c["n"][0]["l"],
                       f"{p.get('titulo') or ''}. Inscrições de {_br(p.get('inicio'))} a {_br(p.get('fim'))}.",
                       f"auto:{k}:pci", c["aba"])
        if pci_c.get("p") and _SELECAO.search(_sem_acento(pci_c["p"].get("titulo") or "")):
            pci_c["p"] = None                  # achado antigo era selecao temporaria
        ult = c.get("r") or c["n"][0]
        saida.append({**(c.get("info") or {}),
                      "nome": c["rotulo"], "aba": c["aba"], "tipo": c.get("tipo") or _tipo_da_chave(c["chave"]),
                      "situacao": "edital" if pci_c.get("p") else c["s"], "auto": True,
                      "resumo": ult["t"], "link": ult["l"], "fonte": ult.get("f") or "",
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
                  "acheconcursos.com.br", "concursosnobrasil.com", "focusconcursos.com.br"}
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
    if dom.endswith(_OFICIAL) or dom in _OFICIAL:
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
    soma = {"anunciado": 0, "autorizado": 0, "edital": 0}
    for peso, x in manchetes.values():
        nivel = "anunciado" if _ESPECULA.search(_sem_acento(x["t"])) else _situacao_titulo(x["t"])
        for n in ("anunciado", "autorizado", "edital"):     # quem diz "edital" tambem confirma os niveis abaixo
            if _RANK[n] <= _RANK[nivel]:
                soma[n] += peso
    sit = "edital" if soma["edital"] >= 2 else "autorizado" if soma["autorizado"] >= 2 else "anunciado"
    pode = sit != "anunciado" or soma["anunciado"] >= 3
    return sit, pode


def _gnews_lista(fonte, baixar, dias=30):
    """Noticias do Google Noticias (RSS de busca) com o site de origem; sites sem peso ficam de fora."""
    import urllib.parse
    saida, vistos = [], set()
    for busca in fonte.get("buscas") or []:
        url = ("https://news.google.com/rss/search?hl=pt-BR&gl=BR&ceid=BR:pt-419&q="
               + urllib.parse.quote(f"{busca} when:{dias}d"))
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


def _blog_lista(fonte, baixar, dias=30):
    """Posts recentes de um feed RSS de blog: [{t, l, d, f}].

    fonte: {nome, url, categoria (regex opcional sobre as <category> do post), paginas (opcional)}.
    O Gran so tem o feed geral (os de categoria devolvem HTML): ali "categoria" filtra os posts."""
    nome = str(fonte.get("nome") or "")
    filtro = re.compile(_sem_acento(fonte["categoria"])) if fonte.get("categoria") else None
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
            try:
                quando = parsedate_to_datetime(it.findtext("pubDate") or "").timestamp()
            except (TypeError, ValueError):
                quando = 0
            if quando and quando < limite:
                continue
            saida.append({"t": titulo, "l": link, "d": quando, "f": nome, "dom": urllib_host(link)})
        if pag == 1:
            DIAG.append({"nome": nome, "url": url, "n": novos, "erro": None})
        if not novos:
            break
    print(f"[PREVISTOS] feed {nome} ({fonte['url']}): {len(saida)} posts aproveitáveis")
    saida.sort(key=lambda x: -x["d"])
    return saida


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
                titulo = f"[PREVISTO] {nome}: " + ("edital encontrado, abre em breve" if pci.get("em_breve")
                                                    else "edital encontrado, inscrições abertas")
                texto = (f"{pci.get('titulo') or ''}. Inscrições de {_br(pci.get('inicio'))} a {_br(pci.get('fim'))}."
                         + (f" {pci['vagas']}." if pci.get("vagas") else ""))
            else:
                titulo = f"[PREVISTO] {nome}: agora {_ROTULO.get(item['situacao'], item['situacao'])}"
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
    saida.sort(key=lambda i: (ORDEM.get(i["situacao"], 5), i.get("tipo") or "", i["nome"]))
    return saida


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


POR_DIA_SEM_RESUMO = 3      # mais avisos que isso no mesmo dia viram um item so ("resumo do dia")


def _cartao_do_aviso(a):
    k = str(a.get("k") or "")
    partes = k.split(":")
    return ":".join(partes[1:3]) if partes[0] in ("auto", "novo") and len(partes) > 2 else k


def itens_de_aviso(estado, aba="concursos", base=""):
    """Avisos dos ultimos 7 dias da aba, no formato de item de feed. Contra flood:
    - de cada cartao fica so o aviso mais recente (novo -> autorizado -> edital nao vira 3 itens);
    - num dia com mais de 3 avisos, eles viram um item so, com a lista na descricao."""
    avisos = sorted((a for a in estado.get("_previstos_avisos") or [] if (a.get("a") or "concursos") == aba),
                    key=lambda a: -a["d"])
    vistos, unicos = set(), []
    for a in avisos:
        c = _cartao_do_aviso(a)
        if c not in vistos:
            vistos.add(c)
            unicos.append(a)
    por_dia = {}
    for a in unicos:
        por_dia.setdefault(time.strftime("%Y-%m-%d", time.gmtime(a["d"] - 3 * 3600)), []).append(a)
    saida = []
    for dia, lst in por_dia.items():
        if len(lst) <= POR_DIA_SEM_RESUMO:
            continue
        lista = "".join(f"<li><a href='{a['l']}'>{a['t'].replace('[PREVISTO] ', '')}</a></li>" for a in lst)
        saida.append({"titulo": f"[PREVISTO] {len(lst)} atualizações nos previstos ({dia[8:10]}/{dia[5:7]})",
                      "link": f"{base}index.html#{aba}-previstos-{dia}", "descricao": " · ".join(
                          a["t"].replace("[PREVISTO] ", "") for a in lst),
                      "descricao_html": f"<ul>{lista}</ul>", "data": max(a["d"] for a in lst),
                      "_origem": "Previsto", "_inst": "", "_exigir": None, "_sem_checagem": True,
                      "_sem_resumo": True, "_previsto": True, "_previsto_novo": True})
    resumidos = {dia for dia, lst in por_dia.items() if len(lst) > POR_DIA_SEM_RESUMO}
    for a in unicos:
        if time.strftime("%Y-%m-%d", time.gmtime(a["d"] - 3 * 3600)) in resumidos:
            continue
        saida.append({"titulo": a["t"], "link": a["l"], "descricao": a["x"], "data": a["d"],
                      "_origem": "Previsto", "_inst": "", "_exigir": None, "_sem_checagem": True,
                      "_sem_resumo": True, "_previsto": True, "_previsto_novo": True})
    return sorted(saida, key=lambda i: -i["data"])
