"""Configuracao pessoal fora do repositorio publico.

Os termos que dizem quem voce e (temas de pesquisa, lugares preferidos, grupos que
segue) ficam num "secret" do GitHub chamado MEUS_SEGREDOS (texto YAML). No computador,
pode ficar num arquivo segredos.yml ao lado do feeds.yml (o .gitignore nao deixa ele
subir). Formato:

    feeds:                      # por "arquivo" do feed: completa a configuracao dele
      concursos-fisica:
        ranking: [...]
      artigos-do-dia:
        temas: [...]
    autores_seguidos:           # artigos destes autores ganham destaque
      - "Eiji Saitoh"
      - "Gerrit E. W. Bauer"

Sem o secret, o sistema funciona igual, so sem estrelas por tema e sem grupos seguidos.
"""
import os
import pathlib
import re
import unicodedata

import yaml

ARQUIVO_LOCAL = pathlib.Path(__file__).resolve().parent / "segredos.yml"


def carregar(log=print):
    texto = os.environ.get("MEUS_SEGREDOS", "")
    origem = "secret MEUS_SEGREDOS"
    if not texto.strip() and ARQUIVO_LOCAL.exists():
        texto, origem = ARQUIVO_LOCAL.read_text(encoding="utf-8"), "segredos.yml"
    if not texto.strip():
        log("[SEGREDOS] sem MEUS_SEGREDOS: estrelas por tema e grupos seguidos desligados")
        return {}
    try:
        dados = yaml.safe_load(texto) or {}
    except yaml.YAMLError as exc:
        log(f"[SEGREDOS] {origem} com erro de YAML: {str(exc)[:120]}")
        return {}
    log(f"[SEGREDOS] lidos de {origem}: {len(dados.get('feeds') or {})} feeds, "
        f"{len(dados.get('autores_seguidos') or [])} autores seguidos")
    return dados


# sem o segredo, "ranking: segredo" vira um criterio neutro: os itens continuam indo
# para o site, so que sem estrelas por tema
RANKING_NEUTRO = [{"motivo": "sem critérios (secret MEUS_SEGREDOS ausente)", "pontos": 0, "termos": ["\x00"]}]


def aplicar(config, dados, slugify):
    """Completa cada feed com o que esta no segredo (por "arquivo" do feed)."""
    por_feed = dados.get("feeds") or {}
    for cfg in config.get("feeds") or []:
        slug = cfg.get("arquivo") or slugify(cfg["nome"])
        extra = por_feed.get(slug)
        if isinstance(extra, dict):
            cfg.update(extra)
        if cfg.get("ranking") == "segredo":
            cfg["ranking"] = RANKING_NEUTRO


# ---------------------------------------------------------------- autores seguidos

# sobrenomes muito comuns: exige o primeiro nome inteiro, nao so a inicial
_COMUNS = {"wang", "zhang", "li", "liu", "chen", "yang", "huang", "zhao", "wu", "zhou", "xu", "sun", "ma", "zhu",
           "hu", "guo", "he", "lin", "luo", "gao", "zheng", "liang", "xie", "song", "tang", "han", "feng", "deng",
           "cao", "peng", "zeng", "xiao", "tian", "dong", "pan", "yuan", "cai", "jiang", "yu", "du", "ye", "cheng",
           "wei", "su", "lu", "ding", "ren", "shen", "yao", "lee", "kim", "park", "choi", "jung", "kang", "cho",
           "yoon", "jang", "lim", "han", "shin", "seo", "kwon", "hwang", "ahn", "song", "nguyen", "tran", "le",
           "pham", "singh", "kumar", "sharma", "silva", "santos", "oliveira", "souza", "lima", "pereira", "costa",
           "rodrigues", "ferreira", "alves", "gomes", "ribeiro", "martins", "carvalho", "araujo", "melo",
           "barbosa", "garcia", "martinez", "lopez", "gonzalez", "sanchez", "perez", "smith", "johnson", "brown",
           "miller", "davis", "wilson", "taylor", "anderson", "thomas", "moore", "white", "harris", "martin",
           "muller", "schmidt", "schneider", "fischer", "weber", "meyer", "wagner", "becker", "schulz", "hoffmann",
           "sato", "suzuki", "takahashi", "tanaka", "watanabe", "ito", "yamamoto", "nakamura", "kobayashi", "kato"}


def _norm(s):
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    return re.sub(r"[^a-z\- ,.]", " ", s)


def _partes(nome):
    """(primeiro nome, sobrenome) de "Eiji Saitoh", "E. Saitoh" ou "Saitoh, Eiji"."""
    n = _norm(nome).strip()
    if "," in n:
        sob, prim = [x.strip() for x in n.split(",", 1)]
    else:
        toks = [t for t in re.split(r"\s+", n.replace(".", ". ")) if t]
        if len(toks) < 2:
            return "", n.replace(".", "")
        sob = toks[-1]
        # sobrenome composto com particula ("van der Waals", "de Loubens")
        i = len(toks) - 2
        while i > 0 and toks[i] in ("van", "von", "der", "de", "da", "do", "dos", "das", "del", "la", "le", "di"):
            sob = toks[i] + " " + sob
            i -= 1
        prim = toks[0]
    return prim.replace(".", "").strip(), sob.replace(".", "").strip()


class Seguidos:
    def __init__(self, nomes):
        self.alvos = []
        for nome in nomes or []:
            prim, sob = _partes(str(nome))
            if sob:
                self.alvos.append((str(nome), prim, sob))

    def __bool__(self):
        return bool(self.alvos)

    def quem(self, autores):
        """Nomes seguidos que aparecem na lista de autores do artigo."""
        achados = []
        for a in autores or []:
            prim, sob = _partes(a)
            if not sob:
                continue
            for nome, p_alvo, s_alvo in self.alvos:
                if sob != s_alvo or not prim or not p_alvo:
                    continue
                p1, p2 = prim.replace("-", ""), p_alvo.replace("-", "")
                if len(p1) > 1 and len(p2) > 1:
                    ok = p1 == p2                       # os dois nomes por extenso: tem de ser o mesmo
                elif sob.split()[-1] in _COMUNS or len(sob) <= 3:
                    ok = False                          # sobrenome comum com so a inicial: arriscado
                else:
                    ok = p1[0] == p2[0]                 # artigo traz so a inicial ("E. Saitoh")
                if ok and nome not in achados:
                    achados.append(nome)
        return achados
