"""v149: junta o mesmo edital quando ele chega por fontes diferentes.

Ex.: "UFABC: Concurso Público para Professor Assistente" (blog de concursos) e
"UFABC - SP abre concurso público para professores" (PCI) viram um item so, com
"Também em: PCI" no cartao. So junta dentro da mesma aba, itens de fontes diferentes, com a
mesma sigla da instituicao e o mesmo tipo (concurso ou selecao/substituto), publicados com ate
JANELA_DIAS de diferenca, e nunca quando os dois trazem prazos diferentes ou numeros de edital
diferentes (dois editais da mesma universidade continuam separados)."""
import re
import unicodedata

JANELA_DIAS = 25
_SIGLA = re.compile(r"\b([A-Z][A-Z0-9]{1,9}(?:-[A-Z]{2})?)\b")
_NAO_SIGLA = {"PCI", "SP", "RJ", "MG", "BA", "PE", "CE", "PR", "RS", "SC", "GO", "DF", "ES", "PA", "AM", "MA", "PB",
              "RN", "AL", "SE", "PI", "TO", "RO", "RR", "AP", "AC", "MT", "MS", "EDITAL", "PROFESSOR", "CONCURSO",
              "PS", "PSS", "DOU", "UF", "IF", "EAD", "TI", "RH", "ATE", "DE", "DO", "DA", "NO", "NA", "E", "R"}
_UNI = re.compile(r"\b(?!(?:universidade|unidade|unico|unica|uniao)\b)(uni[a-z]{3,}|ufr?[a-z]{1,6}|if[a-z]{1,6}|cefet[a-z-]*)\b")
_EDITAL_N = re.compile(r"\b(?:edital|n[ºo°.]?)\s*(\d{1,4})\s*/\s*(20\d\d)")


def _sem_acento(t):
    return "".join(c for c in unicodedata.normalize("NFKD", t or "") if not unicodedata.combining(c)).lower()


# v171: nome por extenso -> sigla ("Instituto Federal do Piaui abre..." e "IFPI - PI abre..." sao o mesmo)
_UF = {"acre": "ac", "alagoas": "al", "amapa": "ap", "amazonas": "am", "bahia": "ba", "ceara": "ce", "espirito santo": "es",
       "goias": "g", "maranhao": "ma", "mato grosso do sul": "ms", "mato grosso": "mt", "minas gerais": "mg", "para": "pa",
       "paraiba": "pb", "parana": "pr", "pernambuco": "pe", "piaui": "pi", "rio de janeiro": "rj", "rio grande do norte": "rn",
       "rio grande do sul": "rs", "rondonia": "ro", "roraima": "rr", "santa catarina": "sc", "sao paulo": "sp", "sergipe": "s",
       "tocantins": "to", "brasilia": "b"}
_UF_UNI = dict(_UF, ceara="c", sergipe="s", goias="g", tocantins="t", amapa="nifap", rondonia="nir", brasilia="nb",
               **{"mato grosso do sul": "ms"})
_NOMES = {"universidade estadual de campinas": "unicamp", "universidade de sao paulo": "usp", "universidade de brasilia": "unb",
          "universidade estadual paulista": "unesp", "universidade do estado do rio de janeiro": "uerj",
          "universidade federal fluminense": "uff", "universidade federal do abc": "ufabc",
          "universidade federal da grande dourados": "ufgd", "universidade federal do oeste do para": "ufopa",
          "universidade federal de juiz de fora": "ufjf", "universidade federal rural de pernambuco": "ufrpe",
          "universidade estadual do maranhao": "uema", "universidade estadual da paraiba": "uepb"}


def _sigla_do_nome(t):
    for nome, s in _NOMES.items():
        if nome in t:
            return s
    m = re.search(r"instituto federal (?:de |do |da |)(" + "|".join(sorted(_UF, key=len, reverse=True)) + r")\b", t)
    if m:
        return "if" + _UF[m.group(1)]
    m = re.search(r"universidade federal (?:de |do |da |)(" + "|".join(sorted(_UF_UNI, key=len, reverse=True)) + r")\b", t)
    if m:
        s = _UF_UNI[m.group(1)]
        return ("u" + s) if s.startswith("n") else ("uf" + s)
    return None


def sigla(titulo):
    """Sigla da instituicao no comeco do titulo (UFABC, IFG, Unifesspa). None se nao achar."""
    inicio = re.sub(r"^\[[^\]]*\]\s*", "", titulo or "")[:80]
    por_nome = _sigla_do_nome(_sem_acento(inicio))
    if por_nome:
        return por_nome
    for m in _SIGLA.finditer(inicio):
        s = m.group(1).split("-")[0]
        if s not in _NAO_SIGLA and len(s) >= 2:
            return s.lower()
    m = _UNI.search(_sem_acento(inicio))
    return m.group(1) if m else None


def tipo(titulo):
    t = _sem_acento(titulo)
    if re.search(r"substitut|temporari|seletiv|selecao|visitante", t):
        return "selecao"
    if "concurso" in t:
        return "concurso"
    return None


def _edital(titulo):
    m = _EDITAL_N.search(_sem_acento(titulo))
    return m.groups() if m else None


def _cargo(titulo):
    t = _sem_acento(titulo)
    if re.search(r"tecnico.administrativ|\btae\b|tecnicos? administrativ", t):
        return "tecnico"
    if re.search(r"professor|docente|magisterio|ebtt", t):
        return "professor"
    return None


def _melhor(a, b):
    """O item que fica: com prazo, mais estrelas, mais informacao."""
    def nota(e):
        return (bool(e.get("fim")), e.get("estrelas") or 0, bool(e.get("pci_vagas")), len(e.get("descricao_html") or ""))
    return (a, b) if nota(a) >= nota(b) else (b, a)


_AGREGADORES = ("pciconcursos.", "professorsuperior.", "blogspot.", "news.google.", "qconcursos.", "conectaprofessores.",
                "valorfinal.", "oportunidadesdocentes.", "grancursosonline.", "estrategiaconcursos.", "fdr.com.br")


def _oficial(link):
    return bool(link) and not any(x in link for x in _AGREGADORES)


def juntar(entradas):
    grupos = {}
    for i, e in enumerate(entradas):
        s, t = sigla(e.get("titulo")), tipo(e.get("titulo"))
        if s and t and e.get("aba") in ("concursos", "farmacia", "oportunidades"):
            grupos.setdefault((e["aba"], s, t), []).append(i)
    fora = set()
    juntados = 0
    for idx in grupos.values():
        if len(idx) < 2:
            continue
        for p, i in enumerate(idx):
            if i in fora:
                continue
            for j in idx[p + 1:]:
                if j in fora:
                    continue
                a, b = entradas[i], entradas[j]
                # v171: fontes diferentes dentro do mesmo feed (PCI, Professor Superior, blog, Google Noticias)
                # tambem se juntam; so dois itens da mesma fonte ficam separados
                if (a.get("feed"), a.get("fonte")) == (b.get("feed"), b.get("fonte")) or \
                        a.get("link") == b.get("link") and a.get("guid") == b.get("guid"):
                    continue
                da, db = a.get("publicado") or a.get("visto") or 0, b.get("publicado") or b.get("visto") or 0
                if da and db and abs(da - db) > JANELA_DIAS * 86400:
                    continue
                if a.get("fim") and b.get("fim") and abs(a["fim"] - b["fim"]) > 3 * 86400:
                    continue
                ca, cb = _cargo(a.get("titulo")), _cargo(b.get("titulo"))
                if ca and cb and ca != cb:
                    continue
                ea, eb = _edital(a.get("titulo")), _edital(b.get("titulo"))
                if ea and eb and ea != eb:
                    continue
                fica, sai = _melhor(a, b)
                fica.setdefault("outras_fontes", [])
                if _oficial(sai.get("link")) and not _oficial(fica.get("link")):
                    # v171: o botao do edital aponta para a pagina oficial; o agregador fica em "Tambem em"
                    fica["outras_fontes"].append((fica.get("fonte") or fica.get("feed"), fica.get("link")))
                    fica["link"] = sai["link"]
                for x in [(sai.get("fonte") or sai.get("feed"), sai.get("link"))] + (sai.get("outras_fontes") or []):
                    if x[1] and x[1] != fica.get("link") and x not in fica["outras_fontes"]:
                        fica["outras_fontes"].append(x)
                for k in ("fim", "inicio", "pci_vagas", "pci_formacao", "salario_brl"):
                    if not fica.get(k) and sai.get(k):
                        fica[k] = sai[k]
                fica["novo"] = fica.get("novo") and sai.get("novo")      # novo so se as duas fontes sao novas
                fica["visto"] = min(x for x in (fica.get("visto"), sai.get("visto")) if x) if (fica.get("visto") or sai.get("visto")) else None
                if fica is a:
                    fora.add(j)
                else:
                    fora.add(i)
                    entradas[i], entradas[j] = b, a     # o que fica ocupa a posicao do primeiro
                    break
                juntados += 1
    if fora:
        print(f"[REPETIDOS] {len(fora)} itens repetidos de outras fontes juntados a outro item")
    return [e for k, e in enumerate(entradas) if k not in fora]
