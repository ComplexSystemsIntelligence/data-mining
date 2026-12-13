"""Reading the Quarto source (qmd) of the textbooks for teaching materials.

The chapters are converted to a Pandoc JSON tree; sections, figures, tables and equations
are numbered as Quarto numbers them, and a uniform chapter model is returned from which the
slide and quiz generators work. Only the Python standard library and Pandoc are used.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

# ---------------------------------------------------------------- Pandoc

def pandoc_bin():
    if shutil.which("pandoc"):
        return ["pandoc"]
    if shutil.which("quarto"):
        return ["quarto", "pandoc"]
    raise SystemExit("Pandoc or Quarto is required.")


CHUNK = re.compile(r"^```\{(python|r|bash)[^}]*\}\s*$", re.M)
SHORTCODE = re.compile(r"\{\{<[^>]*>\}\}")


def qmd_to_ast(text: str) -> list:
    text = CHUNK.sub(lambda m: "```" + m.group(1), text)
    text = SHORTCODE.sub("", text)
    p = subprocess.run(pandoc_bin() + ["-f", "markdown", "-t", "json"], input=text,
                       capture_output=True, text=True, check=True)
    return json.loads(p.stdout)["blocks"]


# ---------------------------------------------------------------- inline elements


def tex_szoveg(s: str) -> str:
    """In raw attribute text (callout title, fig-cap) turn $…$ formulas into readable Unicode text."""
    if not s or "$" not in s:
        return s
    from .mathtext import egyszeru
    def csere(m):
        try:
            return egyszeru(m.group(1))
        except Exception:
            return m.group(1)
    return re.sub(r"\$([^$]+)\$", csere, s)

def plain(inl, refs=None, cites=None) -> str:
    """Inline elements to plain text (cross-references to numbers, formulas to readable Unicode text)."""
    from .mathtext import egyszeru
    out = []
    for t, st in runs(inl, refs, cites):
        if st.get("math"):
            try:
                t = egyszeru(t)
            except Exception:
                pass
        out.append(t)
    return "".join(out)


def runs(inl, refs=None, cites=None, style=None):
    """Inline elements to (text, style) runs. Styles: b, i, code, math, link."""
    style = dict(style or {})
    out = []
    for e in inl or []:
        t = e["t"]; c = e.get("c")
        if t == "Str":
            out.append((c, style))
        elif t in ("Space", "SoftBreak"):
            out.append((" ", style))
        elif t == "LineBreak":
            out.append(("\n", style))
        elif t == "Strong":
            out += runs(c, refs, cites, {**style, "b": True})
        elif t == "Emph":
            out += runs(c, refs, cites, {**style, "i": True})
        elif t in ("Underline", "SmallCaps", "Strikeout", "Superscript", "Subscript"):
            st = {**style}
            if t == "Superscript": st["sup"] = True
            if t == "Subscript": st["sub"] = True
            out += runs(c, refs, cites, st)
        elif t == "Code":
            if c[1].lstrip().startswith("{python}") or c[1].lstrip().startswith("{r}"):
                out.append(("⟨computed value⟩", {**style, "szamitott": True}))
            else:
                out.append((c[1], {**style, "code": True}))
        elif t == "Math":
            out.append((c[1], {**style, "math": True}))
        elif t == "Quoted":
            q1, q2 = ("“", "”") if c[0]["t"] == "DoubleQuote" else ("‘", "’")
            out.append((q1, style)); out += runs(c[1], refs, cites, style); out.append((q2, style))
        elif t == "Link":
            out += runs(c[1], refs, cites, {**style, "link": c[2][0]})
        elif t == "Image":
            pass
        elif t == "Span":
            out += runs(c[1], refs, cites, style)
        elif t == "Note":
            pass
        elif t == "Cite":
            out += cite_runs(c, refs, cites, style)
        elif t == "RawInline":
            if c[0] in ("html", "latex"):
                pass
            else:
                out.append((c[1], style))
        else:
            pass
    return out


def cite_runs(c, refs, cites, style):
    citations, inl = c
    refs = refs or {}
    parts = []
    bib = []
    for ci in citations:
        cid = ci["citationId"]
        mode = ci["citationMode"]["t"]
        pre = plain(ci.get("citationPrefix", []))
        suf = plain(ci.get("citationSuffix", []))
        if re.match(r"^(sec|fig|tbl|eq|lst|thm)-", cid):
            num = refs.get(cid, "?")
            if mode == "SuppressAuthor":
                parts.append(num)
            else:
                parts.append(ref_label(cid, num))
        else:
            a = (cites or {}).get(cid)
            label = f"{a[0]} ({a[1]})" if a else cid
            if mode == "AuthorInText":
                parts.append(label + (f", {suf.strip(', ')}" if suf.strip() else ""))
            else:
                bib.append(((pre + " ") if pre else "") + (f"{a[0]}, {a[1]}" if a else cid) + suf)
    out = []
    if parts:
        out.append((", ".join(parts), style))
    if bib:
        out.append(("(" + "; ".join(b.strip() for b in bib) + ")", style))
    return out


def ref_label(cid: str, num: str) -> str:
    """Cross-reference text as Quarto renders it in English: Figure 5.1, Table 5.1, Chapter 5,
    Section 5.2, Appendix D, Equation 5.1."""
    kind = cid.split("-")[0]
    if kind == "sec":
        return f"Chapter {num}" if num.isdigit() else f"Appendix {num}" if num.isalpha() else f"Section {num}"
    return {"fig": "Figure", "tbl": "Table", "eq": "Equation"}.get(kind, "") + f" {num}"


def sentences(text: str) -> list[str]:
    """Simple English sentence splitting (sparing abbreviations and numbers)."""
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return []
    prot = text
    for abbr in ["e.g.", "i.e.", "etc.", "cf.", "approx.", "Dr.", "Fig.", "Figs.", "Eq.", "Eqs.", "No.", "pp.", "p.",
                 "et al.", "ed.", "eds.", "vs.", "Sec.", "Ch.", "resp."]:
        prot = prot.replace(abbr, abbr.replace(".", "§"))
    prot = re.sub(r"(\d)\.(?=\d)", r"\1§", prot)
    prot = re.sub(r"\b([A-ZÁÉÍÓÖŐÚÜŰ])\. (?=[A-ZÁÉÍÓÖŐÚÜŰ])", r"\1§ ", prot)
    parts = re.split(r'(?<=[.!?…])\s+(?=[“"(A-ZÁÉÍÓÖŐÚÜŰ0-9])', prot)
    return [p.replace("§", ".").strip() for p in parts if p.strip()]


# ---------------------------------------------------------------- model

@dataclass
class Blokk:
    tipus: str                 # para, list, numbered list, figure, formula, table, box, demo, pydemo, code, subheading, card
    adat: dict = field(default_factory=dict)


@dataclass
class Szakasz:
    szam: str
    cim: str
    azon: str
    blokkok: list = field(default_factory=list)


@dataclass
class Fejezet:
    szam: str
    cim: str
    azon: str
    fajl: Path
    resz: str = ""
    url: str = ""
    bevezeto: list = field(default_factory=list)      # blocks before the first section of the chapter
    szakaszok: list = field(default_factory=list)
    zaro: dict = field(default_factory=dict)          # summary, selfcheck, solution, sources, lab, exercises, reading ...


# ---------------------------------------------------------------- book

def quarto_chapters(yml: Path):
    """The book.chapters/appendices lists of _quarto.yml (with part titles), read line by line."""
    sorok = yml.read_text(encoding="utf-8").splitlines()
    fej, fug = [], []
    resz = ""
    mod = None
    for s in sorok:
        t = s.strip()
        if re.match(r"^chapters:\s*$", t) and mod is None:
            mod = "ch"; continue
        if re.match(r"^appendices:\s*$", t):
            mod = "app"; continue
        if mod and re.match(r"^[a-z-]+:", s.lstrip()) and not t.startswith("- ") and not t.startswith("chapters:") and not t.startswith("part:"):
            if len(s) - len(s.lstrip()) <= 2:
                mod = None if mod == "app" else mod
                if mod == "ch" and not t.startswith("chapters"):
                    mod = None
                continue
        m = re.match(r"^- part:\s*\"?(.*?)\"?\s*$", t)
        if m and mod == "ch":
            resz = m.group(1); continue
        m = re.match(r"^-\s*(\S+\.qmd)\s*$", t)
        if m and mod:
            (fej if mod == "ch" else fug).append((m.group(1), resz if mod == "ch" else ""))
    return fej, fug


def bib_mezok(s: str):
    """Simple, brace-matching BibTeX reader: key -> {field: value}."""
    out = {}
    for m in re.finditer(r"@(\w+)\s*\{\s*([^,\s]+)\s*,", s):
        if m.group(1).lower() in ("comment", "string", "preamble"):
            continue
        i = m.end(); d = 1; j = i
        while j < len(s) and d > 0:
            if s[j] == "{": d += 1
            elif s[j] == "}": d -= 1
            j += 1
        body = s[i:j - 1]
        mez = {}
        for f in re.finditer(r"(\w+)\s*=\s*", body):
            k = f.group(1).lower(); p = f.end()
            if p >= len(body):
                continue
            if body[p] == "{":
                d2 = 0; q2 = p
                while q2 < len(body):
                    if body[q2] == "{": d2 += 1
                    elif body[q2] == "}":
                        d2 -= 1
                        if d2 == 0: break
                    q2 += 1
                val = body[p + 1:q2]
            elif body[p] == '"':
                q2 = body.index('"', p + 1); val = body[p + 1:q2]
            else:
                val = re.match(r"[^,\s}]*", body[p:]).group(0)
            mez.setdefault(k, re.sub(r"\s+", " ", val.replace("{", "").replace("}", "")).strip())
        out[m.group(2)] = mez
    return out



_EKEZET = {'"': "\u0308", "'": "\u0301", "`": "\u0300", "^": "\u0302", "~": "\u0303", "=": "\u0304",
           ".": "\u0307", "H": "\u030B", "v": "\u030C", "u": "\u0306", "c": "\u0327", "k": "\u0328", "r": "\u030A"}
_KULON = {"AA": "Å", "aa": "å", "AE": "Æ", "ae": "æ", "OE": "Œ", "oe": "œ", "O": "Ø", "o": "ø", "ss": "ß",
          "L": "Ł", "l": "ł", "i": "ı", "j": "ȷ"}


def latex_ekezet(s: str) -> str:
    """LaTeX accents of BibTeX fields to Unicode (\\v{z} → ž, \\\"o → ö, \\AA → Å), without the braces."""
    import unicodedata
    if "\\" not in s and "{" not in s:
        return s
    def ekezet(m):
        jel, betu = m.group(1), m.group(2)
        betu = {"\\i": "i", "\\j": "j"}.get(betu, betu)
        return unicodedata.normalize("NFC", betu + _EKEZET[jel])
    s = re.sub(r"\{?\\([\"'`^~=.Hvuckr])\s*\{?(\\[ij]|[A-Za-z])\}?\}?", ekezet, s)
    s = re.sub(r"\{?\\(AA|aa|AE|ae|OE|oe|ss)\s*\}?", lambda m: _KULON[m.group(1)], s)
    s = re.sub(r"\{?\\(O|o|L|l)(?![A-Za-z])\s*\}?", lambda m: _KULON[m.group(1)], s)
    s = re.sub(r"\\&", "&", s)
    return s.replace("{", "").replace("}", "")

def bib_cimkek(bib: Path):
    """BibTeX key -> (short author label, year)."""
    out = {}
    if not bib.exists():
        return out
    for key, mez in bib_mezok(bib.read_text(encoding="utf-8")).items():
        auth = latex_ekezet(mez.get("author") or mez.get("editor") or "")
        if auth:
            names = [n.strip() for n in re.split(r"\s+and\s+", auth) if n.strip()]
            fam = [(n.split(",")[0].strip() if "," in n else n.split()[-1]) for n in names]
            if fam and fam[-1].lower() == "others":
                fam = fam[:-1] + ["et al."]
            lab = fam[0] if len(fam) == 1 else f"{fam[0]} and {fam[1]}" if len(fam) == 2 else f"{fam[0]} et al."
        else:
            lab = mez.get("organization") or mez.get("institution") or mez.get("publisher") or key
        y = re.search(r"\d{4}", mez.get("year", "") or mez.get("date", ""))
        out[key] = (lab, y.group(0) if y else "n.d.")
    return out


class Konyv:
    def __init__(self, cfg: dict, gyoker: Path):
        self.cfg = cfg
        self.gyoker = gyoker
        self.konyvdir = gyoker / cfg["book_dir"]
        fej, fug = quarto_chapters(self.konyvdir / "_quarto.yml")
        self.chapter_files = [(f, r) for f, r in fej if not f.endswith(("index.qmd", "references.qmd"))]
        self.appendix_files = [f for f, _ in fug]
        self.cites = bib_cimkek(gyoker / cfg["bib"])
        self.refs = {}; self.refs_fej = {}
        self.urls = {}
        self._szamoz()

    # -- Quarto-like numbering of all chapters and appendices
    def _szamoz(self):
        lista = [(f, str(i + 1)) for i, (f, _) in enumerate(self.chapter_files)]
        lista += [(f, chr(65 + i)) for i, f in enumerate(self.appendix_files)]
        for f, n in lista:
            path = self.konyvdir / f
            if not path.exists():
                continue
            html = self.cfg["web"] + re.sub(r"\.qmd$", ".html", f)
            blocks = qmd_to_ast(path.read_text(encoding="utf-8"))
            sec = [0, 0]
            cnt = {"fig": 0, "tbl": 0, "eq": 0}
            def walk(bl):
                for b in bl:
                    t = b["t"]; c = b.get("c")
                    if t == "Header":
                        lvl, (hid, cls, kv) = c[0], c[1]
                        if lvl == 1:
                            if hid:
                                self.refs[hid] = n; self.urls[hid] = html
                        elif "unnumbered" not in cls:
                            if lvl == 2:
                                sec[0] += 1; sec[1] = 0
                                num = f"{n}.{sec[0]}"
                            elif lvl == 3:
                                sec[1] += 1
                                num = f"{n}.{sec[0]}.{sec[1]}"
                            else:
                                num = None
                            if hid and num:
                                self.refs[hid] = num; self.urls[hid] = html + "#" + hid
                    elif t == "Figure":
                        fid = c[0][0]
                        if fid.startswith("fig-"):
                            cnt["fig"] += 1; self.refs[fid] = f"{n}.{cnt['fig']}"; self.refs_fej.setdefault(n, {})[fid] = self.refs[fid]; self.urls[fid] = html + "#" + fid
                    elif t == "Para" and c and c[0]["t"] == "Image":
                        pass
                    elif t == "Table":
                        cap = plain(c[1][1][0]["c"]) if c[1][1] else ""
                        m = re.search(r"\{#(tbl-[\w-]+)[^}]*\}", cap)
                        tid = c[0][0] or (m.group(1) if m else "")
                        if tid.startswith("tbl-"):
                            cnt["tbl"] += 1; self.refs[tid] = f"{n}.{cnt['tbl']}"; self.refs_fej.setdefault(n, {})[tid] = self.refs[tid]; self.urls[tid] = html + "#" + tid
                    elif t == "Para":
                        s = json.dumps(c)
                        for m in re.finditer(r'"\{#(eq-[\w-]+)\}"', s):
                            cnt["eq"] += 1; self.refs[m.group(1)] = f"{n}.{cnt['eq']}"; self.refs_fej.setdefault(n, {})[m.group(1)] = self.refs[m.group(1)]
                    elif t == "CodeBlock":
                        m = re.search(r"#\|\s*label:\s*(fig-[\w-]+)", c[1])
                        if m:
                            cnt["fig"] += 1; self.refs[m.group(1)] = f"{n}.{cnt['fig']}"
                        m = re.search(r"#\|\s*label:\s*(tbl-[\w-]+)", c[1])
                        if m:
                            cnt["tbl"] += 1; self.refs[m.group(1)] = f"{n}.{cnt['tbl']}"
                    elif t == "Div":
                        walk(c[1])
                    elif t in ("BulletList", "OrderedList"):
                        items = c if t == "BulletList" else c[1]
                        for it in items:
                            walk(it)
            walk(blocks)

    # -- the model of one chapter
    def chapter(self, i: int) -> Fejezet:
        f, resz = self.chapter_files[i]
        path = self.konyvdir / f
        # the same label in several chapters: the chapter's own numbering wins
        self.refs.update(self.refs_fej.get(str(i + 1), {}))
        blocks = qmd_to_ast(path.read_text(encoding="utf-8"))
        R, C = self.refs, self.cites
        fej = None
        aktualis = None
        cel = {}
        zaro_cimek = self.cfg.get("closing_sections", {})
        zaro_mod = None
        for b in blocks:
            t = b["t"]; c = b.get("c")
            if t == "Header" and c[0] == 1:
                fej = Fejezet(szam=str(i + 1), cim=plain(c[2], R, C), azon=c[1][0], fajl=path, resz=resz,
                              url=self.cfg["web"] + re.sub(r"\.qmd$", ".html", f))
                continue
            if fej is None:
                continue
            if t == "Header" and c[0] == 2:
                cim = plain(c[2], R, C)
                kulcs = None
                for k, minta in zaro_cimek.items():
                    if re.match(minta, cim, re.I):
                        kulcs = k
                if kulcs:
                    zaro_mod = kulcs; fej.zaro.setdefault(kulcs, []); aktualis = None
                    continue
                zaro_mod = None
                aktualis = Szakasz(szam=R.get(c[1][0], ""), cim=cim, azon=c[1][0])
                fej.szakaszok.append(aktualis)
                continue
            if zaro_mod:
                fej.zaro[zaro_mod].extend(self._blokk(b))
                continue
            for bl in self._blokk(b):
                if bl.tipus == "doboz" and bl.adat["fajta"] in self.cfg.get("closing_boxes", []):
                    fej.zaro.setdefault(bl.adat["fajta"], []).append(bl)
                    continue
                (aktualis.blokkok if aktualis else fej.bevezeto).append(bl)
        return fej

    def _blokk(self, b) -> list:
        R, C = self.refs, self.cites
        t = b["t"]; c = b.get("c")
        if t == "Para":
            # display equation(s)
            if any(e["t"] == "Math" and e["c"][0]["t"] == "DisplayMath" for e in c):
                out = []
                buf = []
                i = 0
                while i < len(c):
                    e = c[i]
                    if e["t"] == "Math" and e["c"][0]["t"] == "DisplayMath":
                        if plain(buf, R, C).strip():
                            out.append(Blokk("para", {"inl": buf}))
                        buf = []
                        eid = ""
                        j = i + 1
                        while j < len(c) and c[j]["t"] in ("Space", "SoftBreak"):
                            j += 1
                        if j < len(c) and c[j]["t"] == "Str" and c[j]["c"].startswith("{#eq-"):
                            eid = re.match(r"\{#(eq-[\w-]+)\}", c[j]["c"]).group(1)
                            i = j
                        out.append(Blokk("keplet", {"tex": e["c"][1].strip(), "azon": eid, "szam": R.get(eid, "")}))
                    else:
                        buf.append(e)
                    i += 1
                if plain(buf, R, C).strip():
                    out.append(Blokk("para", {"inl": buf}))
                return out
            if len(c) == 1 and c[0]["t"] == "Image":
                return []
            return [Blokk("para", {"inl": c})]
        if t == "Plain":
            return [Blokk("para", {"inl": c})]
        if t == "Header":
            return [Blokk("alcim", {"szint": c[0], "cim": plain(c[2], R, C), "azon": c[1][0], "szam": R.get(c[1][0], "")})]
        if t == "BulletList":
            return [Blokk("lista", {"elemek": [self._elem(it) for it in c]})]
        if t == "OrderedList":
            return [Blokk("szamlista", {"elemek": [self._elem(it) for it in c[1]]})]
        if t == "Figure":
            fid = c[0][0]
            cap_blocks = c[1][1]
            cap = []
            for cb in cap_blocks:
                cap += cb["c"] if cb["t"] in ("Plain", "Para") else []
            img = None
            for cb in c[2]:
                for e in cb.get("c", []) if isinstance(cb.get("c"), list) else []:
                    if isinstance(e, dict) and e.get("t") == "Image":
                        img = e["c"][2][0]
            return [Blokk("abra", {"azon": fid, "szam": R.get(fid, ""), "felirat": cap, "kep": img})]
        if t == "Table":
            return [self._tablazat(c)]
        if t == "CodeBlock":
            attr, code = c
            opts = dict(re.findall(r"^#\|\s*([\w-]+):\s*(.*)$", code, re.M))
            if "label" in opts and opts["label"].startswith("fig-"):
                lab = opts["label"]
                cap = tex_szoveg(opts.get("fig-cap", "").strip().strip('"'))
                return [Blokk("abra", {"azon": lab, "szam": R.get(lab, ""), "felirat": [{"t": "Str", "c": cap}],
                                       "kep": None, "kodabra": True})]
            if opts.get("include", "").strip() == "false" or opts.get("echo", "").strip() == "false":
                return []
            return [Blokk("kod", {"nyelv": (attr[1] or [""])[0], "kod": code})]
        if t == "Div":
            (did, cls, kv) = c[0]
            kv = dict(kv)
            fajta = next((x for x in cls if x not in ("doboz",)), "")
            if fajta.startswith("callout"):
                fajta = {"callout-warning": "hiba", "callout-caution": "hiba", "callout-important": "hiba",
                         "callout-tip": "kitekintes", "callout-note": "megjegyzes"}.get(fajta, "megjegyzes")
            if fajta.startswith(("case", "eset")):              # .case-business, .case-engineering
                kv.setdefault("eset", fajta.split("-", 1)[1] if "-" in fajta else "")
                fajta = "eset"
            belso = []
            for bb in c[1]:
                belso += self._blokk(bb)
            if fajta == "demo":
                return [Blokk("demo", {"app": kv.get("app", ""), "nezet": kv.get("nezet", ""), "cim": tex_szoveg(kv.get("title", ""))})]
            if fajta == "pydemo":
                return [Blokk("pydemo", {"cim": tex_szoveg(kv.get("title", "")), "blokkok": belso})]
            if fajta == "kartya":
                return [Blokk("kartya", {"azon": kv.get("kartya", ""), "cim": tex_szoveg(kv.get("title", "")), "demo": kv.get("demo", ""), "blokkok": belso})]
            if fajta == "vterkep":
                return [Blokk("vterkep", {"blokkok": belso, "kep": self._elso_kep(c[1])})]
            return [Blokk("doboz", {"fajta": fajta, "cim": tex_szoveg(kv.get("title", "")), "eset": kv.get("eset", ""), "blokkok": belso, "azon": did})]
        if t == "BlockQuote":
            belso = []
            for bb in c:
                belso += self._blokk(bb)
            return [Blokk("doboz", {"fajta": "idezet", "cim": "", "blokkok": belso})]
        return []

    def _elso_kep(self, bl):
        s = json.dumps(bl)
        m = re.search(r'"t": "Image", "c": \[\[[^\]]*\], \[[^\]]*\], \[\["[^"]*"|\]\], \["([^"]+)"', s)
        m = re.search(r'\["(\.\./abrak/[^"]+)"', s)
        return m.group(1) if m else None

    def _elem(self, it):
        bl = []
        for b in it:
            bl += self._blokk(b)
        return bl

    def _tablazat(self, c):
        R, C = self.refs, self.cites
        attr, cap, colspecs, head, bodies, foot = c
        capinl = []
        for cb in cap[1]:
            capinl += cb["c"]
        capstr = plain(capinl, R, C)
        m = re.search(r"\{#(tbl-[\w-]+)[^}]*\}", capstr)
        tid = attr[0] or (m.group(1) if m else "")
        if m:
            capinl = [{"t": "Str", "c": re.sub(r"\s*\{#tbl-[^}]*\}", "", capstr).strip()}]
        def row_cells(row):
            out = []
            for cell in row[1]:
                inl = []
                for cb in cell[4]:
                    if cb["t"] in ("Plain", "Para"):
                        if inl: inl.append({"t": "Space"})
                        inl += cb["c"]
                out.append(inl)
            return out
        fej = [row_cells(r) for r in head[1]]
        sorok = []
        for body in bodies:
            for r in body[3]:
                sorok.append(row_cells(r))
        return Blokk("tablazat", {"azon": tid, "szam": R.get(tid, ""), "felirat": capinl, "fej": fej, "sorok": sorok})


def blokk_szoveg(bl, konyv, mely=True) -> str:
    """Block list to plain text (for speaker notes)."""
    R, C = konyv.refs, konyv.cites
    out = []
    for b in bl:
        a = b.adat
        if b.tipus == "para":
            out.append(plain(a["inl"], R, C))
        elif b.tipus in ("lista", "szamlista"):
            for k, it in enumerate(a["elemek"], 1):
                jel = f"{k}." if b.tipus == "szamlista" else "–"
                out.append(f"{jel} " + blokk_szoveg(it, konyv).replace("\n\n", " "))
        elif b.tipus == "keplet":
            out.append(f"[formula: {a['tex']}]")
        elif b.tipus == "abra":
            out.append(f"[Figure {a['szam']}: {plain(a['felirat'], R, C)}]")
        elif b.tipus == "tablazat":
            out.append(f"[Table {a['szam']}: {plain(a['felirat'], R, C)}]")
        elif b.tipus == "doboz" and mely:
            cim = a.get("cim") or ""
            out.append((cim + ": " if cim else "") + blokk_szoveg(a["blokkok"], konyv))
        elif b.tipus == "alcim":
            out.append(a["cim"])
    return "\n\n".join(x for x in out if x.strip())
