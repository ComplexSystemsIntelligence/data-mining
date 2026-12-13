"""Rewriting inline LaTeX formulas into runs that can be set on a slide (sub/superscripts, Greek letters).

Display equations go onto the slides as native OMML (see omml.py); this module handles the
short formulas embedded in sentences.
"""
from __future__ import annotations
import re

import re

GOROG = {
    "alpha": "α", "beta": "β", "gamma": "γ", "delta": "δ", "epsilon": "ε", "varepsilon": "ε", "zeta": "ζ",
    "eta": "η", "theta": "θ", "vartheta": "ϑ", "iota": "ι", "kappa": "κ", "lambda": "λ", "mu": "μ", "nu": "ν",
    "xi": "ξ", "pi": "π", "rho": "ρ", "varrho": "ρ", "sigma": "σ", "tau": "τ", "upsilon": "υ", "phi": "φ",
    "varphi": "φ", "chi": "χ", "psi": "ψ", "omega": "ω", "Gamma": "Γ", "Delta": "Δ", "Theta": "Θ",
    "Lambda": "Λ", "Xi": "Ξ", "Pi": "Π", "Sigma": "Σ", "Phi": "Φ", "Psi": "Ψ", "Omega": "Ω", "Upsilon": "Υ",
}
JEL = {
    "cdot": "·", "times": "×", "div": "÷", "le": "≤", "leq": "≤", "ge": "≥", "geq": "≥", "neq": "≠", "ne": "≠",
    "approx": "≈", "sim": "∼", "simeq": "≃", "equiv": "≡", "propto": "∝", "to": "→", "rightarrow": "→",
    "leftarrow": "←", "Rightarrow": "⇒", "Leftarrow": "⇐", "Leftrightarrow": "⇔", "leftrightarrow": "↔",
    "mapsto": "↦", "infty": "∞", "sum": "Σ", "prod": "Π", "int": "∫", "partial": "∂", "nabla": "∇",
    "in": "∈", "notin": "∉", "subset": "⊂", "subseteq": "⊆", "supset": "⊃", "cup": "∪", "cap": "∩",
    "emptyset": "∅", "varnothing": "∅", "forall": "∀", "exists": "∃", "nexists": "∄", "nsubseteq": "⊈", "nleq": "≰", "ngeq": "≱", "lesssim": "≲", "gtrsim": "≳", "neg": "¬", "lnot": "¬", "land": "∧",
    "wedge": "∧", "lor": "∨", "vee": "∨", "pm": "±", "mp": "∓", "ldots": "…", "dots": "…", "cdots": "⋯",
    "vdots": "⋮", "mid": "|", "vert": "|", "lvert": "|", "rvert": "|", "Vert": "‖", "lVert": "‖", "rVert": "‖",
    "langle": "⟨", "rangle": "⟩", "lfloor": "⌊", "rfloor": "⌋", "lceil": "⌈", "rceil": "⌉", "circ": "∘",
    "star": "⋆", "ast": "∗", "bullet": "•", "prime": "′", "degree": "°", "ell": "ℓ", "hbar": "ħ",
    "succ": "≻", "prec": "≺", "succeq": "⪰", "preceq": "⪯", "succsim": "≿", "precsim": "≾", "gg": "≫",
    "ll": "≪", "oplus": "⊕", "otimes": "⊗", "setminus": "∖", "angle": "∠", "perp": "⊥", "parallel": "∥",
    "%": "%", "$": "$", "&": "&", "#": "#", "_": "_", "{": "{", "}": "}", "|": "‖", "colon": ":",
    "quad": " ", "qquad": "  ", ",": " ", ";": " ", ":": " ", " ": " ", "!": "", "Box": "□", "square": "□",
    "top": "ᵀ", "intercal": "ᵀ", "dagger": "†", "checkmark": "✓", "aleph": "ℵ", "Re": "Re", "Im": "Im",
    "lbrace": "{", "rbrace": "}", "backslash": "\\", "triangleq": "≜", "coloneqq": "≔", "therefore": "∴",
    "uparrow": "↑", "downarrow": "↓", "longrightarrow": "⟶", "implies": "⇒", "iff": "⇔",
}
FUGGVENY = {"max", "min", "log", "ln", "exp", "sin", "cos", "tan", "arg", "lim", "sup", "inf", "det",
            "Pr", "deg", "dim", "ker", "gcd", "sgn", "argmax", "argmin", "var", "cov", "tr", "rank", "E"}
ABC_BB = {"R": "ℝ", "N": "ℕ", "Z": "ℤ", "Q": "ℚ", "C": "ℂ", "E": "𝔼", "P": "ℙ"}
EKEZET = {"hat": "̂", "bar": "̄", "overline": "̅", "tilde": "̃", "dot": "̇",
          "ddot": "̈", "vec": "⃗", "widehat": "̂", "widetilde": "̃"}


class _P:
    def __init__(self, s):
        self.s = s; self.i = 0

    def peek(self):
        return self.s[self.i] if self.i < len(self.s) else ""

    def group(self):
        """Source text of a {..} group or of a single token."""
        while self.peek() == " ":
            self.i += 1
        if self.peek() == "{":
            d = 0; st = self.i
            while self.i < len(self.s):
                ch = self.s[self.i]
                if ch == "\\":
                    self.i += 2; continue
                if ch == "{": d += 1
                elif ch == "}":
                    d -= 1
                    if d == 0:
                        self.i += 1
                        return self.s[st + 1:self.i - 1]
                self.i += 1
            return self.s[st + 1:]
        if self.peek() == "\\":
            m = re.match(r"\\([A-Za-z]+|.)", self.s[self.i:])
            self.i += len(m.group(0))
            return m.group(0)
        ch = self.peek(); self.i += 1
        return ch


_KORNYEZET = {"pmatrix": ("(", ")"), "bmatrix": ("[", "]"), "vmatrix": ("|", "|"), "Bmatrix": ("{", "}"),
              "matrix": ("", ""), "smallmatrix": ("", ""), "cases": ("\\{ ", ""), "aligned": ("", ""),
              "array": ("", ""), "split": ("", ""), "gathered": ("", "")}


def _kornyezetek(tex: str) -> str:
    """Matrix and alignment environments in one-line form: (a, b; c, d)."""
    def cs(m):
        nev, tor = m.group(1), m.group(2)
        if nev == "array":
            tor = re.sub(r"^\s*\{[^}]*\}", "", tor)
        nyit, zar = _KORNYEZET.get(nev, ("", ""))
        sorok = [r.strip() for r in re.split(r"\\\\(?:\[[^\]]*\])?", tor) if r.strip()]
        if nev in ("aligned", "split", "gathered"):
            return "; ".join(r.replace("&", "") for r in sorok)
        if nev == "cases":
            return nyit + "; ".join(", ".join(c.strip() for c in r.split("&")) for r in sorok)
        return nyit + "; ".join(", ".join(c.strip() for c in r.split("&")) for r in sorok) + zar
    for _ in range(3):
        uj = re.sub(r"\\begin\{(\w+)\*?\}((?:(?!\\begin\{).)*?)\\end\{\1\*?\}", cs, tex, flags=re.S)
        if uj == tex:
            break
        tex = uj
    return tex


def szakaszok(tex: str, alap=None) -> list:
    """LaTeX -> [(text, style)]; the style may contain the keys 'sub'/'sup'/'i'."""
    alap = dict(alap or {})
    tex = _kornyezetek(tex)
    out = []
    p = _P(tex)

    def add(t, st=None):
        st = alap if st is None else st
        if not t:
            return
        if out and out[-1][1] == st:
            out[-1] = (out[-1][0] + t, st)
        else:
            out.append((t, st))

    while p.i < len(p.s):
        ch = p.peek()
        if ch == "\\":
            m = re.match(r"\\([A-Za-z]+|.)", p.s[p.i:])
            cmd = m.group(1); p.i += len(m.group(0))
            if cmd in GOROG:
                add(GOROG[cmd])
            elif cmd in JEL:
                add(JEL[cmd])
            elif cmd in ("text", "textrm", "mathrm", "textit", "textbf", "mbox", "operatorname", "mathit",
                         "mathsf", "mathtt", "boldsymbol", "mathbf", "bm", "textsf", "emph", "textup", "mathnormal"):
                g = p.group()
                sub = szakaszok(g, {**alap, "i": False} if cmd in ("text", "textrm", "mathrm", "operatorname", "mbox", "textup") else alap) \
                    if cmd not in ("text", "textrm", "mbox", "textup", "textit", "textbf", "emph") else [(g.replace("{,}", ",").replace("~", " "), {**alap, "i": cmd in ("textit", "emph")})]
                for t, st in sub:
                    add(t, st)
            elif cmd in ("mathbb",):
                g = p.group(); add("".join(ABC_BB.get(x, x) for x in g))
            elif cmd in ("mathcal", "mathscr", "mathfrak"):
                g = p.group(); add(g, {**alap, "i": False})
            elif cmd in ("frac", "dfrac", "tfrac", "cfrac"):
                a = szakaszok(p.group(), alap); b = szakaszok(p.group(), alap)
                def wrap(z):
                    s = "".join(t for t, _ in z)
                    return [("(", alap)] + z + [(")", alap)] if re.search(r"[+\-−·×/ ]", s) and len(s) > 1 else z
                for t, st in wrap(a) + [("/", alap)] + wrap(b):
                    add(t, st)
            elif cmd == "sqrt":
                if p.peek() == "[":
                    j = p.s.index("]", p.i); n = p.s[p.i + 1:j]; p.i = j + 1
                    add({"3": "∛", "4": "∜"}.get(n, "√"))
                else:
                    add("√")
                z = szakaszok(p.group(), alap)
                s = "".join(t for t, _ in z)
                if len(s) > 1:
                    add("(")
                for t, st in z:
                    add(t, st)
                if len(s) > 1:
                    add(")")
            elif cmd in ("binom", "tbinom", "dbinom"):
                a = "".join(t for t, _ in szakaszok(p.group(), alap)); b = "".join(t for t, _ in szakaszok(p.group(), alap))
                add(f"C({a}, {b})")
            elif cmd in EKEZET:
                z = szakaszok(p.group(), alap)
                if z and len(z[0][0]) >= 1:
                    t0, st0 = z[0]
                    z[0] = (t0[0] + EKEZET[cmd] + t0[1:], st0)
                for t, st in z:
                    add(t, st)
            elif cmd in FUGGVENY:
                add(cmd if cmd not in ("argmax", "argmin") else "arg " + cmd[3:], {**alap, "i": False})
            elif cmd in ("left", "right", "big", "Big", "bigg", "Bigg", "bigl", "bigr", "Bigl", "Bigr", "displaystyle",
                         "textstyle", "scriptstyle", "limits", "nolimits", "middle"):
                if cmd in ("left", "right", "middle") and p.peek() == ".":
                    p.i += 1
            elif cmd in ("begin", "end"):
                p.group()
            elif cmd in ("label", "tag", "nonumber", "notag", "hspace", "vspace", "phantom", "color"):
                if p.peek() == "{":
                    p.group()
            elif cmd == "overset" or cmd == "underset" or cmd == "stackrel":
                fent = "".join(t for t, _ in szakaszok(p.group(), alap)); z = szakaszok(p.group(), alap)
                for t, st in z:
                    add(t, st)
            elif cmd == "underbrace" or cmd == "overbrace":
                for t, st in szakaszok(p.group(), alap):
                    add(t, st)
            else:
                add(cmd)
        elif ch in "_^":
            p.i += 1
            g = p.group()
            st = {**alap, "sub" if ch == "_" else "sup": True}
            st.pop("sup" if ch == "_" else "sub", None)
            for t, s2 in szakaszok(g, st):
                add(t, s2)
        elif ch == "{":
            for t, st in szakaszok(p.group(), alap):
                add(t, st)
        elif ch == "}":
            p.i += 1
        elif ch == "~":
            add(" "); p.i += 1
        elif ch == "&":
            add(" "); p.i += 1
        elif ch == "-":
            add("−"); p.i += 1
        elif ch == "*":
            add("*"); p.i += 1
        elif ch == "'":
            add("′"); p.i += 1
        elif ch.isalpha() and ch.isascii():
            add(ch, {**alap, "i": alap.get("i", True)}); p.i += 1
        else:
            add(ch); p.i += 1
    # superfluous spaces ("{,}" decimal commas of older sources are handled above)
    res = []
    for t, st in out:
        t = re.sub(r"\s{2,}", " ", t)
        res.append((t, st))
    return res


def egyszeru(tex: str) -> str:
    """Simple one-line Unicode form of a formula (without index markers)."""
    sup = str.maketrans("0123456789+-−=()nTi*", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁻⁼⁽⁾ⁿᵀⁱ*")
    sub = str.maketrans("0123456789+-−=()aeijkmnoprstuvx", "₀₁₂₃₄₅₆₇₈₉₊₋₋₌₍₎ₐₑᵢⱼₖₘₙₒₚᵣₛₜᵤᵥₓ")
    out = []
    for t, st in szakaszok(tex):
        if st.get("sup"):
            tt = t.translate(sup)
            out.append(tt if all(c in "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿᵀⁱ*" for c in tt) else "^(" + t + ")" if len(t) > 1 else "^" + t)
        elif st.get("sub"):
            tt = t.translate(sub)
            out.append(tt if all(c in "₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ₐₑᵢⱼₖₘₙₒₚᵣₛₜᵤᵥₓ" for c in tt) else "_" + t)
        else:
            out.append(t)
    return "".join(out)
