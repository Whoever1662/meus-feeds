"""v149: deixa titulos e resumos legiveis.

- desfaz codigos HTML que chegam escritos (&deg; -> °, &amp;amp; -> &);
- troca a matematica em LaTeX ($\\mathrm{Mn}_{2}$, $\\alpha$, $T_c$) por texto com
  simbolos (Mn₂, α, T_c). So mexe no que esta entre $...$ e parece formula,
  para nao estragar valores como "R$ 3 mil".
"""
import html
import re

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
    if "\\" in t:                          # comandos soltos fora de $...$ (alguns feeds tiram os $)
        t = re.sub(r"\\(" + "|".join(sorted(_GREGO, key=len, reverse=True)) + r")(?![A-Za-z])",
                   lambda m: _GREGO[m.group(1)], t)
    return t
