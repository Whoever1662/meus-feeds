"""v149: deixa titulos e resumos legiveis.

- desfaz codigos HTML que chegam escritos (&deg; -> °, &amp;amp; -> &);
- troca a matematica em LaTeX ($\\mathrm{Mn}_{2}$, $\\alpha$, $T_c$) por texto com
  simbolos (Mn₂, α, T_c). So mexe no que esta entre $...$ e parece formula,
  para nao estragar valores como "R$ 3 mil".
"""
import html
import re
import unicodedata

_GREGO = {"alpha": "α", "beta": "β", "gamma": "γ", "delta": "δ", "epsilon": "ε", "varepsilon": "ε",
          "zeta": "ζ", "eta": "η", "theta": "θ", "vartheta": "ϑ", "iota": "ι", "kappa": "κ",
          "lambda": "λ", "mu": "μ", "nu": "ν", "xi": "ξ", "pi": "π", "rho": "ρ", "sigma": "σ",
          "tau": "τ", "upsilon": "υ", "phi": "φ", "varphi": "φ", "chi": "χ", "psi": "ψ", "omega": "ω",
          "Gamma": "Γ", "Delta": "Δ", "Theta": "Θ", "Lambda": "Λ", "Xi": "Ξ", "Pi": "Π",
          "Sigma": "Σ", "Phi": "Φ", "Psi": "Ψ", "Omega": "Ω"}
_SIMBOLOS = {"times": "×", "pm": "±", "mp": "∓", "sim": "~", "approx": "≈", "simeq": "≃", "le": "≤",
             "leq": "≤", "ge": "≥", "geq": "≥", "neq": "≠", "ne": "≠", "infty": "∞", "partial": "∂",
             "hbar": "ℏ", "cdot": "·", "rightarrow": "→", "to": "→", "leftarrow": "←",
             "leftrightarrow": "↔", "Rightarrow": "⇒", "circ": "°", "degree": "°", "prime": "′",
             "langle": "⟨", "rangle": "⟩", "sqrt": "√", "nabla": "∇", "propto": "∝", "AA": "Å",
             "ell": "ℓ", "perp": "⊥", "parallel": "∥", "otimes": "⊗", "oplus": "⊕", "dagger": "†",
             "uparrow": "↑", "downarrow": "↓", "in": "∈", "sum": "Σ", "int": "∫", "%": "%",
             "{": "{", "}": "}", "_": "_", "&": "&", ",": " ", ";": " ", "!": "", " ": " ", "quad": " "}
_BAIXO = dict(zip("0123456789+-=()aehijklmnoprstuvx", "₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ₐₑₕᵢⱼₖₗₘₙₒₚᵣₛₜᵤᵥₓ"))
_ALTO = dict(zip("0123456789+-=()ni", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿⁱ"))
_PARECE_FORMULA = re.compile(r"[\\^_{}]")
_DOLAR = re.compile(r"\$(?!\s)([^$]{1,200}?)(?<!\s)\$")


def _grupo(s, i):
    """Le um argumento: {...} ou um caractere (ou um comando). Devolve (texto, fim)."""
    if i >= len(s):
        return "", i
    if s[i] == "{":
        nivel, j = 1, i + 1
        while j < len(s) and nivel:
            nivel += {"{": 1, "}": -1}.get(s[j], 0)
            j += 1
        return s[i + 1:j - 1], j
    if s[i] == "\\":
        m = re.match(r"\\([A-Za-z]+|.)", s[i:])
        return m.group(0), i + len(m.group(0))
    return s[i], i + 1


def _indice(txt, tabela, marca):
    txt = _formula(txt)
    if txt and all(c in tabela for c in txt):
        return "".join(tabela[c] for c in txt)
    if txt in ("\\circ", "°", "o") and marca == "^":
        return "°"
    return marca + (txt if len(txt) == 1 else "(" + txt + ")") if txt else ""


def _formula(s):
    out, i = [], 0
    while i < len(s):
        c = s[i]
        if c in "_^":
            arg, i = _grupo(s, i + 1)
            out.append(_indice(arg, _BAIXO if c == "_" else _ALTO, c))
        elif c == "\\":
            m = re.match(r"\\([A-Za-z]+|.)", s[i:])
            nome = m.group(1)
            i += len(m.group(0))
            if nome in _GREGO:
                out.append(_GREGO[nome])
            elif nome in _SIMBOLOS:
                out.append(_SIMBOLOS[nome])
            elif nome in ("mathrm", "mathbf", "mathit", "mathsf", "mathcal", "mathbb", "mathscr", "text",
                          "textrm", "textit", "textbf", "operatorname", "boldsymbol", "bm", "rm", "it", "bf",
                          "left", "right", "big", "Big", "bigg", "mathfrak", "emph"):
                if s[i:i + 1] == "{":
                    arg, i = _grupo(s, i)
                    out.append(_formula(arg))
            elif nome in ("frac", "dfrac", "tfrac"):
                a, i = _grupo(s, i)
                b, i = _grupo(s, i)
                out.append(f"{_formula(a)}/{_formula(b)}")
            elif nome in ("tilde", "hat", "bar", "overline", "vec", "dot"):
                arg, i = _grupo(s, i)
                out.append(_formula(arg))
            else:
                out.append(nome)
        elif c in "{}":
            i += 1
        elif c == "~":
            out.append(" ")
            i += 1
        else:
            out.append(c)
            i += 1
    return "".join(out)


def _troca(m):
    corpo = m.group(1)
    if not (_PARECE_FORMULA.search(corpo) or re.fullmatch(r"[A-Za-z0-9]{1,3}", corpo)):
        return m.group(0)
    return _formula(corpo)


_ACENTOS = {"'": "\u0301", "`": "\u0300", "^": "\u0302", "~": "\u0303", '"': "\u0308", "=": "\u0304",
            ".": "\u0307", "v": "\u030c", "c": "\u0327", "H": "\u030b", "k": "\u0328", "u": "\u0306",
            "r": "\u030a"}
_LETRAS = {"l": "ł", "L": "Ł", "o": "ø", "O": "Ø", "ss": "ß", "aa": "å", "AA": "Å", "ae": "æ", "AE": "Æ",
           "oe": "œ", "OE": "Œ", "i": "ı", "j": "ȷ"}
# \'n  \'{n}  {\'n}  \v{S}  \c c  \"{a}  (acentos do LaTeX nos nomes de autores e titulos)
_ACENTO_RX = re.compile(r"\{?\\([`'^~\"=.]|[vcHkur](?=[{\s]))\s*(?:\{\s*([A-Za-z]|\\[ij])\s*\}|([A-Za-z]))\}?")
_LETRA_RX = re.compile(r"\{?\\(ss|aa|AA|ae|AE|oe|OE|[lLoO])(?![A-Za-z])\}?(?:\{\})?")


def _acento(m):
    letra = m.group(2) or m.group(3)
    letra = {"\\i": "i", "\\j": "j"}.get(letra, letra)
    return unicodedata.normalize("NFC", letra + _ACENTOS[m.group(1)])


def acentos_latex(t):
    """v156: 'Rudzi\\'nski' -> 'Rudziński', '\\v{S}mejkal' -> 'Šmejkal', 'Sch\\"afer' -> 'Schäfer';
    tira as chaves que so protegem letras ('{α}-MnTe' -> 'α-MnTe', '{G}raphene' -> 'Graphene')."""
    if "\\" in t:
        t = _ACENTO_RX.sub(_acento, t)
        t = _LETRA_RX.sub(lambda m: _LETRAS[m.group(1)], t)
    if "{" in t and "$" not in t:
        t = re.sub(r"\{([^{}\\$]{1,40})\}", r"\1", t)
    return t


_ELEM = set("""H He Li Be B C N O F Ne Na Mg Al Si P S Cl Ar K Ca Sc Ti V Cr Mn Fe Co Ni Cu Zn Ga Ge As Se Br Kr Rb Sr
Y Zr Nb Mo Tc Ru Rh Pd Ag Cd In Sn Sb Te I Xe Cs Ba La Ce Pr Nd Pm Sm Eu Gd Tb Dy Ho Er Tm Yb Lu Hf Ta W Re Os Ir Pt
Au Hg Tl Pb Bi Po At Rn Fr Ra Ac Th Pa U Np Pu""".split())
_SIMB = re.compile(r"[A-Z][a-z]?")
_TAG_INDICE = re.compile(r"<(sub|sup|inf)>\s*([^<>]{1,12}?)\s*</\1>", re.I)
# v157: formula que perdeu o subscrito ao virar texto ("SiO 2", "Ba TiO 3", "Fe 3 O 4")
_SOLTA = re.compile(r"(?<![\w\-])((?:[A-Z][a-z]?){1,6}) (\d{1,2})(?=$|[\s,;:.)\]/\-–]|$)")


def _so_elementos(g):
    partes = _SIMB.findall(g)
    return "".join(partes) == g and all(x in _ELEM for x in partes)


def indices_html(t):
    """v157: <sub>2</sub> e <sup>3+</sup> (titulos das revistas) viram ₂ e ³⁺ antes de o HTML virar texto,
    para nao sair "SiO 2"."""
    if not t or "<" not in t and "&lt;" not in t:
        return t or ""
    t = re.sub(r"&lt;(/?)(sub|sup|inf)&gt;", r"<\1\2>", t, flags=re.I)

    def troca(m):
        tabela = _ALTO if m.group(1).lower() == "sup" else _BAIXO
        v = m.group(2)
        if all(c in tabela for c in v):
            return "".join(tabela[c] for c in v)
        return ("^" if tabela is _ALTO else "_") + v
    return _TAG_INDICE.sub(troca, t)


def formulas_soltas(t):
    """Junta de volta o numero da formula ("SiO 2" -> SiO₂). So quando tudo antes do numero sao simbolos de
    elementos e a formula tem 2 simbolos ou mais com minuscula (ou vem colada a outro pedaco): "In 2D", "Phase 2",
    "In 2 steps" e "PB 2" ficam."""
    if not t or not re.search(r"[A-Z][a-z]? \d", t):
        return t or ""
    pedacos = list(_SOLTA.finditer(t))
    if not pedacos:
        return t
    fora = []
    for i, m in enumerate(pedacos):
        g = m.group(1)
        if not _so_elementos(g):
            continue
        vizinho = ((i + 1 < len(pedacos) and pedacos[i + 1].start() == m.end() + 1 and _so_elementos(pedacos[i + 1].group(1)))
                   or (i and pedacos[i - 1].end() + 1 == m.start() and _so_elementos(pedacos[i - 1].group(1))))
        if (len(_SIMB.findall(g)) >= 2 and g != g.upper()) or vizinho:   # "PB 2", "SC 3" (estados) ficam
            fora.append(m)
    for m in reversed(fora):
        t = t[:m.start()] + m.group(1) + "".join(_BAIXO[c] for c in m.group(2)) + t[m.end():]
    return re.sub(r"([₀-₉]) (?=(?:[A-Z][a-z]?)+[₀-₉])", r"\1", t)


def texto(t):
    if not t:
        return t or ""
    for _ in range(3):                     # &amp;deg; vira &deg; e depois °
        novo = html.unescape(t)
        if novo == t:
            break
        t = novo
    if "$" in t:
        t = _DOLAR.sub(_troca, t)
        # v168: "$" sem par (resumo cortado no meio da formula): converte o resto e tira o cifrao
        if t.count("$") == 1:
            t = re.sub(r"\$(?!\s)([^$]{1,200})$", lambda m: _formula(m.group(1)), t)
    if "\\" in t:                          # v158: comandos de texto do LaTeX fora de $...$
        t = re.sub(r"\\(?:cite[tp]?|ref|eqref|label|footnote)\*?\{[^{}]*\}", "", t)
        t = re.sub(r"\\(?:textit|textbf|textrm|textsc|texttt|emph|text|mathrm|mathbf|mathit)\{([^{}]*)\}", r"\1", t)
        t = re.sub(r"\\(?:,|;|!| |quad|qquad)", " ", t)
    t = acentos_latex(t)
    if "\\" in t:                          # comandos soltos fora de $...$ (alguns feeds tiram os $)
        t = re.sub(r"\\(" + "|".join(sorted(_GREGO, key=len, reverse=True)) + r")(?![A-Za-z])",
                   lambda m: _GREGO[m.group(1)], t)
    if "{" in t and "$" not in t and "\\" not in t:   # v156: "{α}-MnTe" (chave que sobrou do LaTeX)
        t = re.sub(r"\{([^{}\s,;]{1,8})\}", r"\1", t)
    if "<" in t:
        t = indices_html(t)
    t = formulas_soltas(t)
    # v168: indice solto fora de $...$ ("T_1/3MX_2", "Mn^{2+}"): vira subscrito/sobrescrito de verdade
    if "_" in t or "^" in t:
        def _ind(m, tab):
            g = m.group(1)
            return "".join(tab.get(c, c) for c in g) if all(c in tab or c == "/" for c in g) else m.group(0)
        t = re.sub(r"(?<=[A-Za-z0-9)\]])_\{?([0-9]{1,3}(?:/[0-9]{1,3})?|[0-9+\-]{1,3})\}?", lambda m: _ind(m, _BAIXO), t)
        t = re.sub(r"(?<=[A-Za-z0-9)\]])\^\{?([0-9+\-−]{1,3})\}?", lambda m: _ind(m, {**_ALTO, "−": "⁻"}), t)
    # v158: "( X = S, Se )" -> "(X = S, Se)"; espacos duplos que o LaTeX deixou
    t = re.sub(r"\(\s+", "(", t)
    t = re.sub(r"\s+\)", ")", t)
    return re.sub(r"[ \t]{2,}", " ", t)
