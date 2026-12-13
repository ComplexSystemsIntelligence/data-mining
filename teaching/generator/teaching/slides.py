"""Lecture slides (PPTX) per chapter from the Quarto source of the textbook.

Usage (from the repository root):
    python teaching/generator/build.py slides            # every chapter
    python teaching/generator/build.py slides 7 12       # only the given chapters

The slides are built on the master of the slanted-line template of the University of Pannonia;
every element is editable. The speaker notes contain the corresponding passage of the textbook and
teaching suggestions; the solutions of the self-check questions appear only in the notes.
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

from pptx.enum.shapes import MSO_SHAPE
from pptx.util import Inches, Pt

from . import omml
from .source import Blokk, Konyv, blokk_szoveg, plain, runs, sentences
from . import pptxkit as _pk
from .pptxkit import (ALSO, BAL, CIMBETU, CIMBETU_FEKETE, FEHER, HALVANY, JOBB, KEK, MONO, NARANCS, NARANCS_VIL,
                      SOTET, SZURKE, TARTALOM_FENT, TORZS, VILAGOS, ZOLD, ZOLD_VIL, Bemutato, becsult_magassag,
                      cim, cimke, illeszt, jegyzet, kep, panel, panel_szoveggel, stilus_runok, szovegdoboz,
                      szetoszt, tablazat, vonal)

# weak sentence openings that make poor bullet points on their own
GYENGE_KEZDET = re.compile(r"^(This |These |That |Those |Therefore |Here |In this |Its |The following|Let us|Let's|"
                           r"As |Similarly|Likewise|Now |Finally |First,|Second,|Third,|The above|"
                           r"The previous|To this end|In addition|Moreover|Of course|Naturally|Suppose|Imagine)")
DOBOZNEV = {"fogalom": "Concept", "pelda": "Example", "eset": "Case", "hiba": "Pitfall", "kitekintes": "Outlook",
            "baleset": "Incident", "idezet": "Quotation", "megjegyzes": "Note", "prompt": "Sample prompt",
            "eszkoz": "Tool", "projekt": "Project step"}


# ------------------------------------------------------------------ helpers

def szak(inl, k: Konyv):
    return stilus_runok(runs(inl, k.refs, k.cites))


def par(szoveg_vagy_szak, **kw):
    sz = szoveg_vagy_szak if isinstance(szoveg_vagy_szak, list) else [(szoveg_vagy_szak, {})]
    return {"szak": sz, **kw}


def mondatokra(szk):
    """Split formatted runs into sentences (keeping the styles)."""
    szoveg = "".join(t for t, _ in szk)
    ms = sentences(szoveg)
    out = []
    pos = 0
    # find the sentence boundaries in the flat text
    hatarok = []
    for m in ms:
        i = szoveg.find(m[:20], pos)
        if i < 0:
            i = pos
        hatarok.append(i)
        pos = i + max(1, len(m) - 5)
    hatarok.append(len(szoveg))
    for a, b in zip(hatarok, hatarok[1:]):
        darab = []
        p = 0
        for t, st in szk:
            s0, s1 = p, p + len(t)
            lo, hi = max(a, s0), min(b, s1)
            if lo < hi:
                darab.append((t[lo - s0:hi - s0], st))
            p = s1
        if darab:
            darab[0] = (darab[0][0].lstrip(), darab[0][1])
            darab[-1] = (darab[-1][0].rstrip(), darab[-1][1])
            out.append([d for d in darab if d[0]])
    return [o for o in out if o]


def lapos(szk):
    return "".join(t for t, _ in szk)


def rovidit(szoveg, n):
    szoveg = re.sub(r"\s+", " ", szoveg).strip()
    if len(szoveg) <= n:
        return szoveg
    cut = szoveg[:n].rsplit(" ", 1)[0]
    return cut.rstrip(",;:–-") + "…"


def kulcsmondatok(blokkok, k: Konyv, max_db=5):
    """Key sentences from a group of paragraphs/lists, for bullet points."""
    jeloltek = []
    for bi, b in enumerate(blokkok):
        if b.tipus == "para":
            ms = mondatokra(szak(b.adat["inl"], k))
            for mi, m in enumerate(ms):
                t = lapos(m)
                pont = 0
                if "⟨computed value⟩" in t:
                    continue
                if any(st.get("b") for _, st in m):
                    pont += 3
                if mi == 0:
                    pont += 2
                if GYENGE_KEZDET.match(t):
                    pont -= 3
                if len(t) < 30:
                    pont -= 4
                if len(t) > 280:
                    pont -= 2
                if t.endswith(":"):
                    pont -= 3
                if re.search(r"\(\d+\.\d+\)|\bFigure\b|\bTable\b", t) and mi == 0:
                    pont -= 1
                jeloltek.append((bi, mi, pont, m, 0))
        elif b.tipus in ("lista", "szamlista"):
            for ei, it in enumerate(b.adat["elemek"]):
                szk = []
                for bb in it:
                    if bb.tipus == "para":
                        szk = szak(bb.adat["inl"], k); break
                if szk:
                    ms = mondatokra(szk)
                    m0 = ms[0] if ms else szk
                    if ms and len(lapos(m0)) < 45 and len(ms) > 1:
                        m0 = m0 + [(" ", {})] + ms[1]
                    if "⟨computed value⟩" in lapos(m0):
                        continue
                    jeloltek.append((bi, ei, 4, m0, 1))
    # at most one sentence per paragraph (two if it contains a bold term)
    valaszt = []
    per = {}
    for bi, mi, pont, m, lst in sorted(jeloltek, key=lambda x: -x[2]):
        if pont < 0:
            continue
        lim = 6 if lst else (2 if any(st.get("b") for _, st in m) else 1)
        if per.get(bi, 0) >= lim:
            continue
        per[bi] = per.get(bi, 0) + 1
        valaszt.append((bi, mi, m, lst))
        if len(valaszt) >= max_db:
            break
    valaszt.sort(key=lambda x: (x[0], x[1]))
    return [(m, lst) for _, _, m, lst in valaszt]


def abra_kep(b: Blokk, k: Konyv, fej_fajl: Path, cache: Path):
    a = b.adat
    if a.get("kodabra"):
        lab = a["azon"]
        stem = fej_fajl.stem
        cands = sorted((k.gyoker / "_freeze").glob(f"**/{stem}/figure-html/{lab}-output-*.png"))
        return cands[0] if cands else None
    ut = a.get("kep")
    if not ut:
        return None
    src = (fej_fajl.parent / ut).resolve()
    pdf = src.with_suffix(".pdf")
    cache.mkdir(parents=True, exist_ok=True)
    if pdf.exists():
        h = hashlib.sha1((str(pdf) + str(pdf.stat().st_mtime_ns)).encode()).hexdigest()[:10]
        cel = cache / f"{pdf.stem}-{h}.png"
        if not cel.exists():
            subprocess.run(["pdftoppm", "-r", "220", "-png", "-singlefile", str(pdf), str(cel.with_suffix(""))], check=True)
        return cel
    if src.suffix.lower() in (".png", ".jpg", ".jpeg") and src.exists():
        return src
    if src.suffix.lower() == ".svg" and src.exists():
        h = hashlib.sha1((str(src) + str(src.stat().st_mtime_ns)).encode()).hexdigest()[:10]
        cel = cache / f"{src.stem}-{h}.png"
        if not cel.exists():
            subprocess.run(["rsvg-convert", "-z", "3", "-o", str(cel), str(src)], check=True)
        return cel
    return None


def qr(url: str, cache: Path) -> Path:
    import segno
    cache.mkdir(parents=True, exist_ok=True)
    h = hashlib.sha1(url.encode()).hexdigest()[:12]
    p = cache / f"qr-{h}.png"
    if not p.exists():
        segno.make(url, error="m").save(str(p), scale=12, border=2, dark="#1E3F5E", light="#FFFFFF")
    return p


# ------------------------------------------------------------------ slide deck


def _oszlopszelessegek(fej, sorok, w):
    nosz = max(len(r) for r in ([fej] if fej else []) + sorok)
    hossz = [6.0] * nosz
    for r in ([fej] if fej else []) + sorok:
        for j, c in enumerate(r):
            hossz[j] = max(hossz[j], min(60, sum(len(t) for t, _ in c)))
    for r in ([fej] if fej else []) + sorok:
        for j, c in enumerate(r):
            leghosszabb_szo = max((len(x) for x in "".join(t for t, _ in c).split()), default=4)
            hossz[j] = max(hossz[j], min(26, leghosszabb_szo) * 1.3)
    ossz = sum(hossz)
    return [w * h / ossz for h in hossz]


def tabla_magassag(fej, sorok, w, pt):
    """Estimated height of the table in inches (with the column widths of pptxkit.tablazat)."""
    import math
    sz = _oszlopszelessegek(fej, sorok, w)
    ossz = 0.0
    for r in ([fej] if fej else []) + sorok:
        sorok_sz = 1
        for j, c in enumerate(r):
            n = sum(len(t) for t, _ in c)
            cpl = max(3.0, (sz[j] - 0.12) * 72 / (pt * 0.50))
            sorok_sz = max(sorok_sz, math.ceil(n * 1.08 / cpl) if n else 1)
        ossz += sorok_sz * pt * 1.22 / 72 + 0.08
    return ossz


def tabla_darabol(fej, sorok, w, h):
    """[(rows, pt)]: on one slide with the largest possible font, otherwise split into 14 pt chunks."""
    for pt in (18, 16, 14, 13):
        if len(sorok) <= 8 and tabla_magassag(fej, sorok, w, pt) <= h:
            return [(sorok, pt)]
    darabok, akt = [], []
    for r in sorok:
        if akt and (len(akt) >= 8 or tabla_magassag(fej, akt + [r], w, 14) > h):
            darabok.append(akt); akt = []
        akt.append(r)
    if akt:
        darabok.append(akt)
    out = []
    for d in darabok:
        pt = 14
        while pt > 11 and tabla_magassag(fej, d, w, pt) > h:
            pt -= 1
        out.append((d, pt))
    return out

class Diasor:
    def __init__(self, k: Konyv, sablon: Path, gyoker: Path, kerdesbank: dict | None = None):
        self.k = k
        self.cfg = k.cfg
        self.gyoker = gyoker
        self.sablon = sablon
        self.bank = kerdesbank or {}
        self.cache = gyoker / "teaching" / ".cache"
        self.nezettippek = self._nezettippek()
        self.kartyakerdes = {}
        kj = gyoker / (self.cfg.get("apps_src") or "x") / "kartyak.json"
        if kj.exists():
            kd = json.loads(kj.read_text(encoding="utf-8"))
            for c in (kd.values() if isinstance(kd, dict) else kd):
                if c.get("demo"):
                    self.kartyakerdes.setdefault(c["demo"], c.get("kerdes", ""))

    def _nezettippek(self):
        """The “Guess first” questions of the interactive views, from the source of the apps."""
        out = {}
        src = self.cfg.get("apps_src")
        if not src:
            return out
        for f in sorted((self.gyoker / src).glob("h*.js")):
            s = f.read_text(encoding="utf-8")
            for m in re.finditer(r"\n\s+([A-Z]\d+[a-z]?)\s*:\s*\{\s*cim\s*:\s*'([^']*)'", s):
                vid, vcim = m.group(1), m.group(2)
                rest = s[m.end():m.end() + 4000]
                tm = re.search(r"tipp\s*:\s*\{\s*kerdes\s*:\s*'((?:[^'\\]|\\.)*)'", rest)
                nm = re.search(r"\n\s+[A-Z]\d+[a-z]?\s*:\s*\{\s*cim\s*:", rest)
                if tm and (not nm or tm.start() < nm.start()):
                    out[(f.stem, vid)] = (vcim, tm.group(1).replace("\\'", "'"))
                else:
                    out[(f.stem, vid)] = (vcim, "")
        return out

    # -------------------------------------------------------------- main
    def keszit(self, i: int, cel: Path):
        k = self.k
        f = k.chapter(i)
        self.f = f
        nn = f"{int(f.szam):02d}"
        self.nn = nn
        self.b = Bemutato(self.sablon, f"{self.cfg['title']} · Chapter {f.szam}")
        self.kepletek = []          # (slide, latex, box, name)
        self.utolso = None
        eredeti_uj = self.b.uj
        def uj(*a, **kw):
            d = eredeti_uj(*a, **kw); self.utolso = d; return d
        self.b.uj = uj
        self.dia_cim(f)
        self.dia_nyito(f)
        self.dia_celok(f)
        self.dia_menet(f)
        elozo = None
        for si, sz in enumerate(f.szakaszok):
            self.dia_szakasznyito(sz, si, elozo)
            self.szakasz_tartalom(sz)
            self.dia_ellenorzes(sz)
            elozo = sz
        self.dia_osszefoglalo(f)
        self.dia_onell(f)
        self.dia_gyakorlat(f)
        self.dia_forras(f)
        self.dia_zaro(f, i)
        self._kepletek_be()
        self.b.ment(cel)
        return len(self.b.prs.slides)

    # -------------------------------------------------------------- opening slides
    def dia_cim(self, f):
        s = self.b.uj("1_Címdia")             # layout name of the (Hungarian) template
        t = s.shapes.title
        t.text_frame.text = f"{f.szam}. {f.cim}"
        for p in t.text_frame.paragraphs:
            for r in p.runs:
                r.font.size = Pt(40 if len(f.cim) < 40 else 34)
        alc = [ph for ph in s.placeholders if ph.placeholder_format.idx == 1]
        if alc:
            tf = alc[0].text_frame
            tf.text = self.cfg["title"]
            p = tf.add_paragraph(); p.text = f.resz
            p = tf.add_paragraph(); p.text = f"{self.cfg['author']} · University of Pannonia"
            for j, p in enumerate(tf.paragraphs):
                for r in p.runs:
                    r.font.size = Pt(22 if j == 0 else 16)
                    r.font.italic = j != 0
        jegyzet(s, f"Lecture: Chapter {f.szam} – {f.cim}\n\nThe slides are based on Chapter {f.szam} of the open textbook "
                   f"{self.cfg['title']}: {f.url}\n\nThe speaker notes contain the corresponding passages of the textbook, "
                   f"teaching suggestions and the solutions of the self-check questions. "
                   f"The practice material, interactive apps and self-check quiz of the chapter can be reached through the "
                   f"QR codes at the end of the deck.")

    def dia_nyito(self, f):
        k = self.k
        kartya = next((b for b in f.bevezeto if b.tipus == "kartya"), None)
        if kartya:
            self._kartya_dia(kartya, nyito=True)
            return
        vt = next((b for b in f.bevezeto if b.tipus == "vterkep"), None)
        if vt and vt.adat.get("kep"):
            ut = abra_kep(Blokk("abra", {"kep": vt.adat["kep"]}), k, f.fajl, self.cache / "abrak")
            if ut:
                s = self.b.uj()
                cim(s, "Where are we in the V-model?")
                kep(s, ut, (BAL, TARTALOM_FENT, JOBB - BAL, ALSO - TARTALOM_FENT))
                jegyzet(s, "V-MAP\n\n" + blokk_szoveg(vt.adat["blokkok"], k) + "\n\nThe place of the chapter in the V-model; "
                        "it is worth showing at the start of every lecture so that students see the whole process.")
        # instead of an opening story: the introduction and questions of the chapter
        paras = [b for b in f.bevezeto if b.tipus == "para"]
        lista = next((b for b in f.bevezeto if b.tipus in ("lista", "szamlista")), None)
        roadmap = next((b for b in f.bevezeto if b.tipus == "doboz" and b.adat["fajta"] in ("roadmap",)), None)
        if roadmap and not paras:
            paras = [b for b in roadmap.adat["blokkok"] if b.tipus == "para"][:1]
        baleset = next((b for b in f.bevezeto if b.tipus == "doboz" and b.adat["fajta"] == "baleset"), None)
        if not paras and not lista and not baleset:
            return
        s = self.b.uj()
        cim(s, "What is this lecture about?")
        if baleset:
            self._doboz_tartalom(s, baleset, (BAL, TARTALOM_FENT + 0.05, 6.6, ALSO - TARTALOM_FENT - 0.1), NARANCS_VIL, "Incident")
        elif paras:
            ms = mondatokra(szak(paras[0].adat["inl"], k))
            szoveg = []
            for m in ms[:3]:
                szoveg += m + [(" ", {})]
            panel_szoveggel(s, (BAL, TARTALOM_FENT + 0.05, 6.6, ALSO - TARTALOM_FENT - 0.1),
                            [par(szoveg, elotte=0)], kitoltes=VILAGOS, max_pt=22, min_pt=15)
        kerdesek = []
        if lista:
            for it in lista.adat["elemek"][:5]:
                for bb in it:
                    if bb.tipus == "para":
                        kerdesek.append(par(szak(bb.adat["inl"], k), jel="•", jelszin=FEHER, elotte=8)); break
        x2 = BAL + 6.85
        if kerdesek:
            sh, pt = panel_szoveggel(s, (x2, TARTALOM_FENT + 0.05, JOBB - x2, ALSO - TARTALOM_FENT - 0.1),
                                     [par("Questions of the chapter", meret=20, betu=CIMBETU, felkover=True, szin=FEHER, elotte=0)] + kerdesek,
                                     kitoltes=KEK, szin=FEHER, max_pt=20, min_pt=14)
        else:
            cel = next((b for b in f.bevezeto if b.tipus == "doboz" and b.adat["fajta"] == "vterkep"), None)
        jegyzet(s, "INTRODUCTION\n\n" + blokk_szoveg([b for b in f.bevezeto if b.tipus in ("para", "lista", "szamlista")], k, mely=False))

    def _kartya_dia(self, kartya, nyito=False):
        k = self.k
        a = kartya.adat
        bl = a["blokkok"]
        helyzet, lenyeg, kerdes = [], [], []
        for b in bl:
            if b.tipus != "para":
                continue
            t = plain(b.adat["inl"], k.refs, k.cites)
            if t.startswith("The point"):
                lenyeg = szak(b.adat["inl"], k)
            elif t.startswith("Question"):
                kerdes = szak(b.adat["inl"], k)
            else:
                helyzet += szak(b.adat["inl"], k) + [(" ", {})]
        def lecsupaszit(z, elotag):
            if z and z[0][0].startswith(elotag):
                z = [(z[0][0][len(elotag):].lstrip(" .:"), z[0][1])] + z[1:]
            z = [(t, {kk: v for kk, v in st.items() if kk != "b"}) for t, st in z if t]
            if z:
                z[0] = (z[0][0].lstrip(" .:"), z[0][1])
            return [x for x in z if x[0]]
        kerdes = lecsupaszit(kerdes, "Question")
        lenyeg = lecsupaszit(lenyeg, "The point")
        s = self.b.uj()
        cim(s, a["cim"] or "Opening situation")
        cimke(s, BAL, TARTALOM_FENT - 0.02, "Opening situation" if nyito else f"Model card · {a['azon']}",
              kitoltes=NARANCS if nyito else KEK)
        y0 = TARTALOM_FENT + 0.5
        panel_szoveggel(s, (BAL, y0, 7.0, ALSO - y0), [par(helyzet, elotte=0)], kitoltes=HALVANY, max_pt=22, min_pt=15)
        x2 = BAL + 7.25
        panel_szoveggel(s, (x2, y0, JOBB - x2, ALSO - y0),
                        [par("Question", meret=22, betu=CIMBETU, felkover=True, szin=FEHER, elotte=0), par(kerdes, elotte=10)],
                        kitoltes=KEK, szin=FEHER, max_pt=22, min_pt=15, fuggoleges="m")
        jn = ["OPENING SITUATION" if nyito else f"MODEL CARD ({a['azon']})",
              "Have the situation read aloud or tell it yourself, then ask the students for a one-minute individual answer "
              "before revealing anything about the model. Write the answers at the edge of the board and return to them at the end of the lecture.",
              "Situation: " + lapos(helyzet),
              "Question: " + lapos(kerdes)]
        if lenyeg:
            jn.append("The point (resolution, only after the discussion): " + lapos(lenyeg))
        if a.get("demo"):
            app, _, nez = a["demo"].partition("#")
            url = self.cfg.get("apps_web", "") + app + ".html" + (("#" + nez) if nez else "")
            jn.append("Interactive experiment for this card: " + url)
        jegyzet(s, "\n\n".join(jn))

    def dia_celok(self, f):
        k = self.k
        cel = next((b for b in f.bevezeto if b.tipus == "doboz" and b.adat["fajta"] in ("cel", "roadmap")), None)
        if not cel:
            return
        elemek = []
        bev = ""
        for b in cel.adat["blokkok"]:
            if b.tipus in ("lista", "szamlista"):
                for it in b.adat["elemek"]:
                    for bb in it:
                        if bb.tipus == "para":
                            elemek.append(szak(bb.adat["inl"], k)); break
            elif b.tipus == "para":
                t = plain(b.adat["inl"], k.refs, k.cites)
                m = re.search(r"(will be able to)\s*(.*)$", t)
                if m and not elemek and ";" in m.group(2):
                    for d in re.split(r";\s*(?:and\s+)?", m.group(2).rstrip(".")):
                        elemek.append([(d.strip(), {})])
                elif not bev:
                    bev = t
        if not elemek:
            return
        s = self.b.uj()
        cim(s, "What will we learn in this lecture?")
        parok = [par(e, jel="szam", elotte=8) for e in elemek]
        szovegdoboz(s, (BAL, TARTALOM_FENT + 0.1, JOBB - BAL, ALSO - TARTALOM_FENT - 0.1), parok, max_pt=22, min_pt=14)
        jegyzet(s, "LEARNING OUTCOMES\n\n" + "\n".join(f"{i}. {lapos(e)}" for i, e in enumerate(elemek, 1)) +
                ("\n\n" + bev if bev else "") +
                "\n\nTeaching suggestion: at the start of the lecture ask the students to mark which outcome they consider "
                "most useful for their own work; you can return to this at the end of the lecture.")

    def dia_menet(self, f):
        sz = f.szakaszok
        if not sz:
            return
        s = self.b.uj()
        cim(s, "Lecture outline")
        n = len(sz)
        oszlop = 1 if n <= 5 else 2
        per = (n + oszlop - 1) // oszlop
        y0 = TARTALOM_FENT + 0.1
        mag = min(0.78, (ALSO - y0) / per - 0.1)
        szel = (JOBB - BAL - 0.3 * (oszlop - 1)) / oszlop
        pt = 20 if mag >= 0.7 and oszlop == 1 else 17 if mag >= 0.6 else 15
        for i, x in enumerate(sz):
            o, r = divmod(i, per)
            xx = BAL + o * (szel + 0.3)
            yy = y0 + r * (mag + 0.1)
            panel(s, (xx, yy, 1.05, mag), KEK, sarok=0.12)
            szovegdoboz(s, (xx, yy, 1.05, mag), [par(x.szam, betu=CIMBETU_FEKETE, szin=FEHER, igazit="k", elotte=0)],
                        pt=pt + 2, fuggoleges="m", szin=FEHER)
            panel(s, (xx + 1.12, yy, szel - 1.12, mag), VILAGOS, sarok=0.12)
            szovegdoboz(s, (xx + 1.25, yy, szel - 1.35, mag), [par(x.cim, elotte=0)], max_pt=pt, min_pt=12, fuggoleges="m")
        jegyzet(s, "LECTURE OUTLINE\n\n" + "\n".join(f"{x.szam} {x.cim}" for x in sz) +
                "\n\nThe order of the sections follows the chapter of the textbook. In a shorter lecture the outlooks and Python demos "
                "can be skipped; the time spent on the opening situation and the self-check questions is the best investment.")

    # -------------------------------------------------------------- section opener
    def dia_szakasznyito(self, sz, si, elozo):
        k = self.k
        fokusz = ""
        for b in sz.blokkok:
            if b.tipus == "para":
                ms = sentences(plain(b.adat["inl"], k.refs, k.cites))
                if ms:
                    fokusz = ms[0]
                break
        kulcs = []
        for b in sz.blokkok:
            if b.tipus == "para":
                for t, st in szak(b.adat["inl"], k):
                    t = t.strip(" ,.;:()")
                    if st.get("b") and 2 < len(t) <= 28 and t.lower() not in [x.lower() for x in kulcs]:
                        kulcs.append(t)
            if b.tipus == "doboz" and b.adat["fajta"] == "fogalom" and b.adat["cim"] and len(b.adat["cim"]) <= 28:
                if b.adat["cim"].lower() not in [x.lower() for x in kulcs]:
                    kulcs.append(b.adat["cim"])
        kulcs = kulcs[:3]
        s = self.b.uj("Title only")
        stilus = si % 2
        if stilus == 0:
            # A: navigation slide – large section number, title, focus sentence, key concepts
            cim(s, sz.cim, meret=32 if len(sz.cim) < 55 else 28, fent=2.05, mag=1.45, bal=BAL + 2.6, szel=JOBB - BAL - 2.6)
            szovegdoboz(s, (BAL, 1.85, 2.45, 1.7), [par(sz.szam, betu=CIMBETU_FEKETE, szin=KEK, elotte=0)], pt=66, fuggoleges="b")
            vonal(s, BAL, 3.65, JOBB, 3.65, KEK, 2.5)
            szovegdoboz(s, (BAL + 2.6, 3.8, JOBB - BAL - 2.6, 1.25),
                        [par([(rovidit(fokusz, 230), {"i": True})], elotte=0)], max_pt=21, min_pt=15, szin=SZURKE)
        else:
            # C: transition slide – where we come from, what the next question is
            if elozo:
                szovegdoboz(s, (BAL, 1.0, JOBB - BAL, 0.5),
                            [par([("So far: ", {"b": True}), (f"{elozo.szam} {elozo.cim}", {})], elotte=0)], max_pt=17, min_pt=13, szin=SZURKE)
            nyil = s.shapes.add_shape(MSO_SHAPE.RIGHT_ARROW, Inches(BAL), Inches(2.0), Inches(1.0), Inches(0.75))
            nyil.fill.solid(); nyil.fill.fore_color.rgb = __import__("pptx").dml.color.RGBColor.from_string(NARANCS)
            nyil.line.fill.background()
            szovegdoboz(s, (BAL + 1.2, 1.7, 1.9, 1.3), [par(sz.szam, betu=CIMBETU_FEKETE, szin=KEK, elotte=0)], pt=48, fuggoleges="m")
            cim(s, sz.cim, meret=32 if len(sz.cim) < 55 else 28, fent=1.6, mag=1.5, bal=BAL + 3.2, szel=JOBB - BAL - 3.2)
            panel_szoveggel(s, (BAL + 3.2, 3.35, JOBB - BAL - 3.2, 1.55), [par([(rovidit(fokusz, 230), {"i": True})], elotte=0)],
                            kitoltes=HALVANY, szin=SOTET, max_pt=20, min_pt=14, fuggoleges="m")
        x = BAL + (2.6 if stilus == 0 else 3.2)
        if kulcs:
            szovegdoboz(s, (x, 5.15, 2.2, 0.4), [par("Key concepts:", betu=CIMBETU, felkover=True, szin=KEK, elotte=0)], pt=14)
            xx = x + 2.05
            for kk in kulcs:
                w = 0.35 + len(kk) * 14 * 0.6 / 72
                if xx + w > JOBB:
                    break
                cimke(s, xx, 5.17, kk, kitoltes=VILAGOS, szin=SOTET, pt=14, szel=w)
                xx += w + 0.15
        jegyzet(s, f"{sz.szam} {sz.cim}\n\nFocus: {fokusz}\n\n" +
                (f"Key concepts: {', '.join(kulcs)}\n\n" if kulcs else "") +
                f"Textbook: {k.urls.get(sz.azon, self.f.url)}")

    # -------------------------------------------------------------- section content
    def szakasz_tartalom(self, sz):
        self.fuggo = {"m": [], "jegyzet": [], "cim": None}
        kod_volt = False
        csoport = []
        alcim = None
        def kiurit():
            nonlocal csoport
            if csoport:
                self._gyujt(sz, alcim, csoport)
            csoport = []
        i = 0
        bl = sz.blokkok
        while i < len(bl):
            b = bl[i]
            t = b.tipus
            if t == "alcim":
                kiurit(); self._kibocsat(sz, min_db=2); alcim = b.adat["cim"]
            elif t in ("para", "lista", "szamlista"):
                csoport.append(b)
                if sum(len(blokk_szoveg([x], self.k)) for x in csoport) > 1800:
                    kiurit()
            elif t == "keplet":
                kepl = [b]
                j = i + 1
                while j < len(bl) and bl[j].tipus == "keplet" and len(kepl) < 3:
                    kepl.append(bl[j]); j += 1
                elotte = csoport[-1] if csoport and csoport[-1].tipus == "para" else None
                if elotte is not None:
                    csoport = csoport[:-1]
                kiurit(); self._kibocsat(sz, min_db=2)
                utana = bl[j] if j < len(bl) and bl[j].tipus == "para" else None
                self.dia_keplet(sz, alcim, kepl, elotte, utana)
                i = j
                if utana is not None:
                    i += 1
                continue
            else:
                kiurit(); self._kibocsat(sz, min_db=2)
                if t == "abra":
                    self.dia_abra(sz, b)
                elif t == "tablazat":
                    self.dia_tablazat(sz, b)
                elif t == "doboz":
                    self.dia_doboz(sz, b)
                elif t == "demo":
                    self.dia_demo(sz, b)
                elif t == "pydemo":
                    self.dia_pydemo(sz, b)
                elif t == "kartya":
                    self._kartya_dia(b)
                elif t == "kod" and self.cfg.get("code_slides") and b.adat.get("nyelv") == "python":
                    sor = [l for l in b.adat["kod"].rstrip().splitlines() if l.strip() and not l.startswith("#|")]
                    if 5 <= len(sor) <= 20 and max(len(l) for l in sor) <= 92 and (kod_volt is False or len(sor) > kod_volt[0]):
                        kod_volt = (len(sor), b)
            i += 1
        kiurit()
        self._kibocsat(sz, min_db=2, vege=True)
        if kod_volt:
            self.dia_kod(sz, kod_volt[1])

    def _gyujt(self, sz, alcim, csoport):
        km = kulcsmondatok(csoport, self.k, max_db=5)
        if self.fuggo["cim"] is None:
            self.fuggo["cim"] = alcim or sz.cim
        self.fuggo["m"].extend(km)
        self.fuggo["jegyzet"].append(blokk_szoveg(csoport, self.k))
        if len(self.fuggo["m"]) >= 4:
            self._kibocsat(sz, min_db=4)

    def _kibocsat(self, sz, min_db=2, vege=False):
        fg = self.fuggo
        if not fg["m"] and not fg["jegyzet"]:
            return
        if len(fg["m"]) >= min_db:
            self.dia_szoveg(sz, fg["cim"], fg["m"][:5], "\n\n".join(fg["jegyzet"]))
            fg["m"] = fg["m"][5:]
            fg["jegyzet"] = [] if not fg["m"] else fg["jegyzet"]
            fg["cim"] = None if not fg["m"] else fg["cim"]
        elif vege:
            # a single key sentence is not worth a slide of its own: it goes into the notes of the previous slide
            if self.utolso is not None and fg["jegyzet"]:
                tf = self.utolso.notes_slide.notes_text_frame
                tf.text = tf.text + "\n\nSUPPLEMENT (" + (fg["cim"] or sz.cim) + "):\n" + "\n\n".join(fg["jegyzet"])
            fg["m"], fg["jegyzet"], fg["cim"] = [], [], None

    def dia_szoveg(self, sz, cimsz, km, jegyzetszoveg):
        k = self.k
        s = self.b.uj()
        cim(s, cimsz or sz.cim)
        parok = [par(m, jel="•" if not lst else "–", elotte=12) for m, lst in km]
        box = (BAL, TARTALOM_FENT + 0.1, JOBB - BAL, ALSO - TARTALOM_FENT - 0.1)
        pt = illeszt(parok, box[2] - 0.12, box[3], 26, 16)
        while (pt is None or pt < 18) and len(parok) > 3:
            parok = parok[:-1]
            pt = illeszt(parok, box[2] - 0.12, box[3], 26, 16)
        szovegdoboz(s, box, parok, pt=pt or 16)
        jegyzet(s, f"{sz.szam} {cimsz or sz.cim}\n\n" + jegyzetszoveg + f"\n\nTextbook: {k.urls.get(sz.azon, self.f.url)}")

    def dia_abra(self, sz, b):
        k = self.k
        a = b.adat
        ut = abra_kep(b, k, self.f.fajl, self.cache / "abrak")
        if ut is None:
            return
        felirat = plain(a["felirat"], k.refs, k.cites).strip()
        ms = sentences(felirat)
        cimszoveg = ms[0].rstrip(".") if ms else sz.cim
        if len(cimszoveg) > 105:
            cimszoveg = rovidit(cimszoveg, 100)
        maradek = " ".join(ms[1:]) if len(ms) > 1 else ""
        s = self.b.uj()
        cim(s, cimszoveg, fent=0.25, mag=1.05)
        y0 = 1.42
        also = ALSO + 0.05
        if maradek and len(maradek) <= 210:
            tb, pt = szovegdoboz(s, (BAL, also - 0.62, JOBB - BAL - 1.4, 0.62), [par(maradek, elotte=0)], max_pt=15, min_pt=12, szin=SZURKE)
            also -= 0.7
        kep(s, ut, (BAL, y0, JOBB - BAL, also - y0))
        cimke(s, JOBB - 1.35, ALSO - 0.36, f"Figure {a['szam']}", kitoltes=HALVANY, szin=SZURKE, pt=11, szel=1.35, mag=0.3)
        jegyzet(s, f"Figure {a['szam']}. {felirat}\n\nReading the figure: walk the students through the figure (axes, symbols, "
                   f"main message) and ask what they see in it before you state the conclusion.\n\n"
                   f"Textbook: {k.urls.get(a['azon'], self.f.url)}")

    def dia_keplet(self, sz, alcim, kepl, elotte, utana):
        k = self.k
        s = self.b.uj()
        cimsz = alcim or sz.cim
        bev = []
        if elotte is not None:
            ms = mondatokra(szak(elotte.adat["inl"], k))
            if ms:
                bev = ms[-1]
                if len(lapos(bev)) > 230:
                    bev = [(rovidit(lapos(bev), 220), {})]
        cim(s, cimsz)
        y = TARTALOM_FENT + 0.1
        if bev:
            tb, pt = szovegdoboz(s, (BAL, y, JOBB - BAL, 0.85), [par(bev, elotte=0)], max_pt=20, min_pt=15)
            y += 0.95
        hely = 3.3 if not utana else 2.2
        egy = min(1.15, hely / len(kepl))
        panel(s, (BAL, y, JOBB - BAL, egy * len(kepl) + 0.2), HALVANY)
        for j, e in enumerate(kepl):
            box = (BAL + 0.3, y + 0.1 + j * egy, JOBB - BAL - 1.9, egy)
            self.kepletek.append((s, e.adat["tex"], box, e.adat.get("azon") or f"k{len(self.kepletek)+1}"))
            if e.adat.get("szam"):
                szovegdoboz(s, (JOBB - 1.45, y + 0.1 + j * egy, 1.3, egy), [par(f"({e.adat['szam']})", igazit="j", elotte=0)],
                            pt=16, fuggoleges="m", szin=SZURKE)
        y += egy * len(kepl) + 0.35
        if utana is not None and y < ALSO - 0.4:
            ms = mondatokra(szak(utana.adat["inl"], k))
            z = []
            for m in ms[:2]:
                z += m + [(" ", {})]
            if z:
                szovegdoboz(s, (BAL, y, JOBB - BAL, ALSO - y), [par(z, elotte=0)], max_pt=19, min_pt=14)
        jn = [f"{sz.szam} {cimsz} – formula"]
        if elotte is not None:
            jn.append(plain(elotte.adat["inl"], k.refs, k.cites))
        for e in kepl:
            jn.append("Formula (LaTeX): " + e.adat["tex"])
        if utana is not None:
            jn.append(plain(utana.adat["inl"], k.refs, k.cites))
        jn.append("Teaching suggestion: have the students put the meaning of the formula into words, and ask what happens "
                  "if one of the quantities doubles.")
        jegyzet(s, "\n\n".join(jn))

    def dia_tablazat(self, sz, b):
        k = self.k
        a = b.adat
        fej = [szak(c, k) for c in a["fej"][0]] if a["fej"] else None
        sorok = [[szak(c, k) for c in r] for r in a["sorok"]]
        felirat = plain(a["felirat"], k.refs, k.cites).strip()
        ms = sentences(felirat)
        cimszoveg = rovidit(ms[0].rstrip("."), 100) if ms else sz.cim
        nosz = max([len(r) for r in sorok] + [len(fej or [])])
        if nosz > 7 or not sorok:
            return
        W, H = JOBB - BAL, ALSO - TARTALOM_FENT - 0.25
        darabok = tabla_darabol(fej, sorok, W, H)
        for di, (d, pt) in enumerate(darabok):
            s = self.b.uj()
            cim(s, cimszoveg + (" (cont.)" if di else ""))
            tablazat(s, (BAL, TARTALOM_FENT + 0.05, W, H), fej, d, pt=pt)
            jegyzet(s, f"Table {a['szam']}. {felirat}\n\n" + "\n".join(
                " | ".join(lapos(c) for c in r) for r in ([fej] if fej else []) + d) +
                f"\n\nTextbook: {k.urls.get(a['azon'], self.f.url)}")

    def _doboz_tartalom(self, s, b, box, kitoltes, cimke_szoveg, szin_cimke=None):
        k = self.k
        a = b.adat
        parok = []
        for bb in a["blokkok"]:
            if bb.tipus == "para":
                parok.append(par(szak(bb.adat["inl"], k), elotte=8))
            elif bb.tipus in ("lista", "szamlista"):
                for it in bb.adat["elemek"]:
                    for x in it:
                        if x.tipus == "para":
                            parok.append(par(szak(x.adat["inl"], k), jel="szam" if bb.tipus == "szamlista" else "•", elotte=5)); break
            elif bb.tipus == "keplet":
                from . import mathtext as matek
                parok.append(par([(matek.egyszeru(bb.adat["tex"]), {"i": False})], igazit="k", elotte=6))
        x, y, w, h = box
        cimke(s, x, y, cimke_szoveg, kitoltes=szin_cimke or KEK, pt=13)
        y2 = y + 0.48
        return panel_szoveggel(s, (x, y2, w, h - 0.48), parok, kitoltes=kitoltes, max_pt=22, min_pt=14), parok

    def dia_doboz(self, sz, b):
        k = self.k
        a = b.adat
        fajta = a["fajta"]
        if fajta in ("cel", "roadmap", "vterkep", "megoldas", "solution"):
            return
        nev = DOBOZNEV.get(fajta, "")
        if fajta == "eset" and a.get("eset"):
            nev = {"A": "Case A", "B": "Case B", "C": "Case C", "business": "Running case · PannonShop",
                   "engineering": "Running case · Pannon Plant", "uzleti": "Business case",
                   "mernoki": "Engineering case"}.get(a["eset"], f"Case ({a['eset']})")
        szin, kit = {"hiba": (NARANCS, NARANCS_VIL), "baleset": (NARANCS, NARANCS_VIL), "fogalom": (KEK, VILAGOS),
                     "pelda": (ZOLD, ZOLD_VIL), "eset": (ZOLD, ZOLD_VIL), "kitekintes": (SZURKE, HALVANY)}.get(fajta, (KEK, HALVANY))
        cimsz = a["cim"] or (sz.cim if fajta != "fogalom" else "Concept")
        teljes = blokk_szoveg(a["blokkok"], k)
        # long box: the beginning of the box goes onto the slide, the full text into the notes
        s = self.b.uj()
        cim(s, cimsz)
        box = (BAL, TARTALOM_FENT, JOBB - BAL, ALSO - TARTALOM_FENT)
        parok_all = []
        for bb in a["blokkok"]:
            if bb.tipus == "para":
                parok_all.append(par(szak(bb.adat["inl"], k), elotte=8))
            elif bb.tipus in ("lista", "szamlista"):
                for it in bb.adat["elemek"]:
                    for x in it:
                        if x.tipus == "para":
                            parok_all.append(par(szak(x.adat["inl"], k), jel="szam" if bb.tipus == "szamlista" else "•", elotte=5)); break
            elif bb.tipus == "keplet":
                from . import mathtext as matek
                parok_all.append(par([(matek.egyszeru(bb.adat["tex"]), {})], igazit="k", elotte=6))
        w = box[2] - 0.44; h = box[3] - 0.48 - 0.36 - 0.1
        parok = list(parok_all)
        rovid = False
        while parok and illeszt(parok, w, h, 22, 15) is None:
            if len(parok) > 1:
                parok = parok[:-1]; rovid = True
            else:
                # a single long paragraph: shorten it sentence by sentence
                ms = mondatokra(parok[0]["szak"])
                if len(ms) <= 1:
                    break
                z = []
                for m in ms[:-1]:
                    z += m + [(" ", {})]
                parok = [par(z, elotte=0)]; rovid = True
        if rovid and parok:
            parok.append(par([("(The full text is in the speaker notes and in the textbook.)", {"i": True})], meret=13, szin=SZURKE, elotte=8))
        cimke(s, BAL, TARTALOM_FENT, nev or "Note", kitoltes=szin, pt=13)
        panel_szoveggel(s, (BAL, TARTALOM_FENT + 0.48, JOBB - BAL, ALSO - TARTALOM_FENT - 0.48), parok, kitoltes=kit,
                        max_pt=24, min_pt=14, illesztett=True, min_mag=1.6)
        tipp = {"hiba": "Ask the group whether they have met this mistake in their own work, and what its consequence was.",
                "pelda": "Have the students work through the example in pairs before you show the solution.",
                "eset": "Ask the students to identify the decision maker, the alternatives and the key data in the case.",
                "fogalom": "Ask the students to state the concept in their own words, with an example.",
                "baleset": "Ask: at which point could the chain of events have been broken?"}.get(fajta, "")
        jegyzet(s, f"{nev}: {cimsz}\n\n{teljes}" + (f"\n\nTeaching suggestion: {tipp}" if tipp else "") +
                f"\n\nTextbook: {k.urls.get(sz.azon, self.f.url)}")

    def dia_demo(self, sz, b):
        a = b.adat
        app, nez = a["app"], a["nezet"]
        url = self.cfg.get("apps_web", "") + app + ".html" + (("#" + nez) if nez else "")
        vcim, tipp = self.nezettippek.get((app, nez), ("", ""))
        s = self.b.uj()
        cs = re.sub(r"^(Try it):\s*", "", a["cim"]) or vcim or "Interactive experiment"
        cim(s, cs[:1].upper() + cs[1:])
        if not tipp:
            tipp = self.kartyakerdes.get(f"{app}#{nez}", "")
        cimke(s, BAL, TARTALOM_FENT, "Try it!", kitoltes=ZOLD, pt=14)
        y0 = TARTALOM_FENT + 0.6
        kep(s, qr(url, self.cache / "qr"), (BAL, y0, 3.3, 3.3))
        szovegdoboz(s, (BAL, y0 + 3.35, 3.3, 0.5), [par([(url.split("/")[-1], {"link": url})], elotte=0, igazit="k")], pt=12, szin=KEK)
        x2 = BAL + 3.7
        parok = [par("Guess first!", betu=CIMBETU, felkover=True, szin=ZOLD, meret=22, elotte=0)]
        if tipp:
            parok.append(par(tipp, elotte=10))
        parok.append(par([("Move the sliders and watch which assumption the result depends on. "
                           "The view runs in the browser, without installation.", {"i": True})], szin=SZURKE, elotte=14, meret=17))
        panel_szoveggel(s, (x2, y0, JOBB - x2, ALSO - y0), parok, kitoltes=ZOLD_VIL, max_pt=22, min_pt=15)
        jegyzet(s, f"INTERACTIVE EXPERIMENT: {a['cim']}\n\nAddress: {url}\n\n" +
                (f"Prediction question: {tipp}\n\n" if tipp else "") +
                "Suggested procedure (5–8 minutes): 1) everyone writes down their guess; 2) they open the view with the QR code on a phone "
                "or laptop; 3) in pairs they examine what changes when the main parameters change; 4) two or three pairs report "
                "what surprised them. If there is no network, project the view from your own computer.")

    def dia_pydemo(self, sz, b):
        k = self.k
        a = b.adat
        kod = next((x.adat["kod"] for x in a["blokkok"] if x.tipus == "kod"), "")
        bev = next((x for x in a["blokkok"] if x.tipus == "para"), None)
        sorok = kod.rstrip().splitlines()
        mutat = sorok[:15]
        if len(sorok) > 15:
            mutat.append("# … (the full code is in the notes and in the notebook)")
        s = self.b.uj()
        cim(s, "Python demo: " + a["cim"])
        y0 = TARTALOM_FENT + 0.05
        panel(s, (BAL, y0, 7.7, ALSO - y0), "F3F5F7")
        szovegdoboz(s, (BAL + 0.15, y0 + 0.1, 7.45, ALSO - y0 - 0.2),
                    [par([(l if l else " ", {"code": True})], elotte=0) for l in mutat], max_pt=14, min_pt=10, szin=SOTET)
        x2 = BAL + 7.95
        nb = self._notebook()
        nb_van = bool(nb)
        parok = []
        if bev:
            ms = mondatokra(szak(bev.adat["inl"], k))
            z = []
            for m in ms[:2]:
                z += m + [(" ", {})]
            parok.append(par(z, elotte=0))
        szovegdoboz(s, (x2, y0, JOBB - x2, 2.4), parok, max_pt=17, min_pt=13)
        if nb_van:
            kep(s, qr(nb, self.cache / "qr"), (x2 + 0.6, y0 + 2.5, 1.9, 1.9))
            szovegdoboz(s, (x2, y0 + 4.42, JOBB - x2, 0.4), [par("Run in Colab", igazit="k", elotte=0)], pt=13, szin=KEK)
        jegyzet(s, f"PYTHON DEMO: {a['cim']}\n\n" + (plain(bev.adat['inl'], k.refs, k.cites) + "\n\n" if bev else "") +
                "The full code:\n\n" + kod + ("\n\nColab: " + nb if nb_van else "") +
                "\n\nTeaching suggestion: run it once unchanged, then ask the group to guess how the result changes "
                "if a single parameter is modified.")

    def dia_kod(self, sz, b):
        kod = b.adat["kod"]
        sorok = [l for l in kod.rstrip().splitlines() if not l.startswith("#|")]
        if not sorok:
            return False
        s = self.b.uj()
        cim(s, "In Python: " + sz.cim)
        y0 = TARTALOM_FENT + 0.05
        panel(s, (BAL, y0, JOBB - BAL, ALSO - y0), "F3F5F7")
        szovegdoboz(s, (BAL + 0.2, y0 + 0.12, JOBB - BAL - 0.4, ALSO - y0 - 0.24),
                    [par([(l if l else " ", {"code": True})], elotte=0) for l in sorok], max_pt=16, min_pt=10, szin=SOTET)
        nb = self._notebook()
        jegyzet(s, f"CODE – {sz.szam} {sz.cim}\n\n" + kod + (f"\n\nThe full, runnable version: {nb}" if nb else "") +
                "\n\nTeaching suggestion: run it live, and ask what the result will be before it appears.")
        return True

    def _notebook(self):
        minta = self.cfg.get("notebook_pattern")
        if not minta:
            return None
        stem = self.f.fajl.stem
        url = minta.format(nn=self.nn, stem=stem)
        if self.cfg.get("notebook_dir") and not (self.gyoker / self.cfg["notebook_dir"] / f"N{self.nn}.ipynb").exists():
            return None
        if self.cfg.get("notebook_dir_stem") and not (self.gyoker / self.cfg["notebook_dir_stem"] / f"{stem}.ipynb").exists():
            return None
        return url

    # -------------------------------------------------------------- self-check
    def dia_ellenorzes(self, sz):
        kerd = [q for q in self.bank.get("kerdesek", []) if q.get("szakasz") == sz.azon and q["tipus"] in ("egy", "igaz", "szam")]
        if not kerd:
            return
        kerd = kerd[:2]
        s = self.b.uj()
        cim(s, f"Check yourself – {sz.szam}")
        cimke(s, BAL, TARTALOM_FENT, "Think it over!", kitoltes=NARANCS, pt=14)
        y = TARTALOM_FENT + 0.55
        osszes = ALSO - y
        blokkok = []
        jn = [f"SELF-CHECK – {sz.szam} {sz.cim}", "Give 1–2 minutes for individual thinking, then take a vote (by show of hands or online). "
              "Show the solution only afterwards."]
        for qi, q in enumerate(kerd):
            parok = [par([(f"{qi + 1}. ", {"b": True}), (q.get("kerdes") or q.get("allitas"), {})], elotte=0, meret=None)]
            if q["tipus"] == "egy":
                for vi, v in enumerate(q["valaszok"]):
                    parok.append(par([(f"{'ABCDEF'[vi]})  ", {"b": True, "szin": KEK}), (v, {})], elotte=4))
                hj = "ABCDEF"[q["helyes"]]
                jn.append(f"Question {qi + 1}: {q['kerdes']}\nCorrect answer: {hj}) {q['valaszok'][q['helyes']]}\nExplanation: {q['magyarazat']}")
            elif q["tipus"] == "igaz":
                parok.append(par([("True or false?", {"i": True})], elotte=4, szin=SZURKE))
                jn.append(f"Statement {qi + 1}: {q['allitas']}\nSolution: {'true' if q['helyes'] else 'false'}\nExplanation: {q['magyarazat']}")
            else:
                parok.append(par([("Calculate! ", {"i": True}), (f"({q.get('egyseg', '')})" if q.get("egyseg") else "", {"i": True})], elotte=4, szin=SZURKE))
                jn.append(f"Exercise {qi + 1}: {q['kerdes']}\nSolution: {q['valasz']} {q.get('egyseg', '')}\nExplanation: {q['magyarazat']}")
            blokkok.append(parok)
        # common font size: the questions must fit together, each gets the height it needs
        from .pptxkit import becsult_magassag
        szel = JOBB - BAL - 0.12
        pt = 13
        for p_ in range(20, 12, -1):
            if sum(becsult_magassag(b, szel, p_) + 0.15 for b in blokkok) <= osszes:
                pt = p_
                break
        for parok in blokkok:
            m = min(osszes, becsult_magassag(parok, szel, pt) + 0.05)
            szovegdoboz(s, (BAL, y, JOBB - BAL, m), parok, pt=pt)
            y += m + 0.1
        jegyzet(s, "\n\n".join(jn))

    # -------------------------------------------------------------- closing slides
    def _zaro_blokkok(self, kulcs):
        out = []
        for b in self.f.zaro.get(kulcs, []):
            if b.tipus == "doboz":
                out.extend(b.adat["blokkok"])
            else:
                out.append(b)
        return out

    def dia_osszefoglalo(self, f):
        k = self.k
        bl = self._zaro_blokkok("summary")
        if not bl:
            return
        parok = []
        for b in bl:
            if b.tipus in ("lista", "szamlista"):
                for it in b.adat["elemek"]:
                    for x in it:
                        if x.tipus == "para":
                            parok.append(par(szak(x.adat["inl"], k), jel="•", elotte=8)); break
            elif b.tipus == "para":
                for m in mondatokra(szak(b.adat["inl"], k)):
                    parok.append(par(m, jel="•", elotte=8))
        darabok = szetoszt(parok, JOBB - BAL - 0.12, ALSO - TARTALOM_FENT - 0.1, 24, 15, cel_pt=18)
        for di, d in enumerate(darabok):
            s = self.b.uj()
            cim(s, "Summary" + (f" ({di + 1}/{len(darabok)})" if len(darabok) > 1 else ""))
            szovegdoboz(s, (BAL, TARTALOM_FENT + 0.05, JOBB - BAL, ALSO - TARTALOM_FENT - 0.05), d, max_pt=22, min_pt=15)
            jegyzet(s, "SUMMARY\n\n" + blokk_szoveg(bl, k) +
                    "\n\nTeaching suggestion: ask the students to sum up in one sentence what they take home from the lecture; "
                    "return to the question of the opening situation.")

    def dia_onell(self, f):
        k = self.k
        bl = self._zaro_blokkok("selfcheck") or self._zaro_blokkok("review")
        if not bl:
            return
        kerd = []
        megold = []
        for b in bl:
            if b.tipus in ("szamlista", "lista"):
                for it in b.adat["elemek"]:
                    kerd.append(it)
            elif b.tipus == "doboz" and b.adat["fajta"] in ("solution", "megoldas"):
                for bb in b.adat["blokkok"]:
                    if bb.tipus in ("szamlista", "lista"):
                        megold += bb.adat["elemek"]
        for b in self._zaro_blokkok("solution"):
            if b.tipus in ("szamlista", "lista"):
                megold += b.adat["elemek"]
        if not kerd:
            return
        parok = []
        for it in kerd:
            for x in it:
                if x.tipus == "para":
                    parok.append(par(szak(x.adat["inl"], k), jel="szam", elotte=8)); break
        darabok = szetoszt(parok, JOBB - BAL - 0.12, ALSO - TARTALOM_FENT - 0.55, 22, 15, cel_pt=17)
        kezd = 1
        for di, d in enumerate(darabok):
            s = self.b.uj()
            cim(s, "Review questions" + (f" ({di + 1}/{len(darabok)})" if len(darabok) > 1 else ""))
            cimke(s, BAL, TARTALOM_FENT, "Solutions in the speaker notes", kitoltes=HALVANY, szin=SZURKE, pt=12)
            tb, pt = szovegdoboz(s, (BAL, TARTALOM_FENT + 0.5, JOBB - BAL, ALSO - TARTALOM_FENT - 0.5), d, max_pt=21, min_pt=15)
            # continue the numbering
            if kezd > 1:
                for p in tb.text_frame.paragraphs:
                    an = p._p.find(".//{http://schemas.openxmlformats.org/drawingml/2006/main}buAutoNum")
                    if an is not None:
                        an.set("startAt", str(kezd))
            jn = []
            for j in range(kezd - 1, kezd - 1 + len(d)):
                q = blokk_szoveg(kerd[j], k)
                m = blokk_szoveg(megold[j], k) if j < len(megold) else "(The textbook gives no worked solution; discuss it on the basis of the chapter text.)"
                jn.append(f"{j + 1}. {q}\nSolution: {m}")
            jegyzet(s, "REVIEW QUESTIONS AND SOLUTIONS\n\n" + "\n\n".join(jn))
            kezd += len(d)

    def dia_gyakorlat(self, f):
        k = self.k
        bl = self._zaro_blokkok("lab") + self._zaro_blokkok("project") + self._zaro_blokkok("exercises")
        teszt_url = self.cfg.get("teaching_web", "") + f"quizzes/{self.nn}.html"
        gy = self.cfg.get("practice_web")
        muh = (gy + self.cfg["workshop_pattern"].format(nn=self.nn)) if gy and self.cfg.get("workshop_pattern") else gy
        muh_cim = "Practice" if self.cfg.get("workshop_pattern") else self.cfg.get("practice_title", "Practice")
        if not muh and self._notebook():
            muh, muh_cim = self._notebook(), "Colab notebook"
        s = self.b.uj()
        cim(s, "Practice and self-check")
        parok = []
        for b in bl[:6]:
            if b.tipus == "para":
                parok.append(par(szak(b.adat["inl"], k), elotte=8))
            elif b.tipus in ("lista", "szamlista"):
                for it in b.adat["elemek"][:5]:
                    for x in it:
                        if x.tipus == "para":
                            parok.append(par(szak(x.adat["inl"], k), jel="•", elotte=6)); break
        y0 = TARTALOM_FENT + 0.05
        szel_bal = JOBB - BAL - 5.1
        if parok:
            ps = list(parok)
            while ps and illeszt(ps, szel_bal - 0.5, (ALSO - y0 - 0.45) * 0.96, 20, 14) is None and len(ps) > 1:
                ps = ps[:-1]
            panel_szoveggel(s, (BAL, y0, szel_bal, ALSO - y0), ps, kitoltes=HALVANY, max_pt=20, min_pt=14)
        x = BAL + szel_bal + 0.3
        ws = 2.3
        if muh:
            kep(s, qr(muh, self.cache / "qr"), (x, y0 + 0.1, ws, ws))
            szovegdoboz(s, (x - 0.1, y0 + ws + 0.15, ws + 0.2, 0.75), [par(muh_cim, betu=CIMBETU, felkover=True, igazit="k", elotte=0),
                        par([(muh.rstrip("/").split("/")[-1], {"link": muh})], igazit="k", meret=11, elotte=2)], pt=15, szin=KEK)
        kep(s, qr(teszt_url, self.cache / "qr"), (x + ws + 0.2, y0 + 0.1, ws, ws))
        szovegdoboz(s, (x + ws + 0.1, y0 + ws + 0.15, ws + 0.2, 0.75), [par("Self-check quiz", betu=CIMBETU, felkover=True, igazit="k", elotte=0),
                    par([(f"quizzes/{self.nn}.html", {"link": teszt_url})], igazit="k", meret=11, elotte=2)], pt=15, szin=KEK)
        jegyzet(s, "PRACTICE\n\n" + blokk_szoveg(bl, k) + (f"\n\nPractice page: {muh}" if muh else "") +
                f"\n\nSelf-check quiz (12 questions drawn from the question bank, with immediate explanations): {teszt_url}")

    def dia_forras(self, f):
        k = self.k
        bl = self._zaro_blokkok("sources") + self._zaro_blokkok("reading")
        if not bl:
            return
        parok = []
        for b in bl:
            if b.tipus == "para":
                parok.append(par(szak(b.adat["inl"], k), elotte=8))
            elif b.tipus in ("lista", "szamlista"):
                for it in b.adat["elemek"]:
                    for x in it:
                        if x.tipus == "para":
                            parok.append(par(szak(x.adat["inl"], k), jel="•", elotte=5)); break
        s = self.b.uj()
        cim(s, "Sources and further reading")
        ps = list(parok)
        while ps and illeszt(ps, JOBB - BAL - 0.12, ALSO - TARTALOM_FENT - 0.6, 18, 13) is None and len(ps) > 1:
            ps = ps[:-1]
        szovegdoboz(s, (BAL, TARTALOM_FENT + 0.05, JOBB - BAL, ALSO - TARTALOM_FENT - 0.6), ps, max_pt=18, min_pt=13)
        szovegdoboz(s, (BAL, ALSO - 0.5, JOBB - BAL, 0.45), [par([("Full list of references: ", {}), (k.cfg["web"], {"link": k.cfg["web"]})], elotte=0)],
                    pt=13, szin=SZURKE)
        jegyzet(s, "SOURCES\n\n" + blokk_szoveg(bl, k))

    def dia_zaro(self, f, i):
        s = self.b.uj("Title only")
        cim(s, "Thank you for your attention!", meret=40, fent=1.7, mag=1.2)
        kov = None
        if i + 1 < len(self.k.chapter_files):
            try:
                kov = self.k.chapter(i + 1)
            except Exception:
                kov = None
        parok = [par("Questions, comments?", betu=CIMBETU, felkover=True, szin=KEK, meret=24, elotte=0)]
        if kov:
            parok.append(par([("Next lecture: ", {"b": True}), (f"{kov.szam}. {kov.cim}", {})], elotte=18))
        parok.append(par([("Textbook: ", {"b": True}), (f.url, {"link": f.url})], meret=15, elotte=18))
        szovegdoboz(s, (BAL, 3.0, JOBB - BAL, 2.6), parok, max_pt=22, min_pt=14)
        jegyzet(s, "CLOSING\n\nRecall the opening situation and ask whether the students' answers have changed. "
                   "Draw attention to the self-check quiz and the practical exercises." +
                   (f"\n\nNext lecture: {kov.szam}. {kov.cim} ({kov.url})" if kov else ""))

    # -------------------------------------------------------------- formulas
    def _kepletek_be(self):
        if not self.kepletek:
            return
        texek = [t for _, t, _, _ in self.kepletek]
        try:
            elemek = omml.omml_elemek(texek)
        except Exception as e:
            print("  OMML error:", e, file=sys.stderr)
            elemek = [None] * len(texek)
        kepek = omml.tartalek_kepek(texek, self.cache / "kepletek")
        for (s, t, box, nev), el, kp in zip(self.kepletek, elemek, kepek):
            if el is None and kp is None:
                from . import mathtext as matek
                szovegdoboz(s, box, [par([(matek.egyszeru(t), {})], igazit="k", elotte=0)], pt=24, fuggoleges="m")
                continue
            omml.beilleszt(s, el, kp, box, 26, nev)


# ------------------------------------------------------------------ command line

def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description="Lecture slides from the chapters of the textbook")
    ap.add_argument("chapters", nargs="*", type=int)
    ap.add_argument("--root", default=".")
    ap.add_argument("--out", default="teaching/slides")
    a = ap.parse_args(argv)
    gy = Path(a.root).resolve()
    cfg = json.loads((gy / "teaching" / "book.json").read_text(encoding="utf-8"))
    sablon = gy / "teaching" / "template" / "Pannon_template_ferdevonal.pptx"
    k = Konyv(cfg, gy)
    nums = a.chapters or list(range(1, len(k.chapter_files) + 1))
    for n in nums:
        bank = {}
        bp = gy / "teaching" / "questions" / f"{n:02d}.txt"
        if bp.exists():
            from .questions import beolvas
            bank = beolvas(bp, f"{n:02d}")
        d = Diasor(k, sablon, gy, bank)
        stem = Path(k.chapter_files[n - 1][0]).stem
        cel = gy / a.out / f"{stem}.pptx"
        db = d.keszit(n - 1, cel)
        print(f"chapter {n:2d}: {db} slides -> {cel}")


if __name__ == "__main__":
    main()
