"""Low-level helpers for the slanted-line PowerPoint template of the University of Pannonia.

The slides use the real master and layouts of the template; every element is a native,
editable PowerPoint shape (text box, shape, table, picture, OMML formula). The layout names
("1_Címdia", "2_Cím és tartalom") are those of the Hungarian template file and must stay as they are.
"""
from __future__ import annotations

import copy
import math
import re
from pathlib import Path

from lxml import etree
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Inches, Pt

from . import mathtext as matek

KEK = "285780"
SOTET = "1E3F5E"
VILAGOS = "E9F0F6"
HALVANY = "F4F6F8"
NARANCS = "D9692B"
NARANCS_VIL = "FBEDE4"
ZOLD = "2E7D5B"
ZOLD_VIL = "E6F2EC"
SZURKE = "5A6B7B"
FEHER = "FFFFFF"
TORZS = "IBM Plex Serif"
CIMBETU = "Raleway"
CIMBETU_FEKETE = "Raleway Black"
MONO = "IBM Plex Mono"

SW, SH = 13.333, 7.5
BAL, JOBB = 0.92, 12.42
TARTALOM_FENT = 1.55
ALSO = 5.85         # safe lower limit above the slanted band


def rgb(h):
    return RGBColor.from_string(h)


# ------------------------------------------------------------------ presentation

class Bemutato:
    def __init__(self, sablon: Path, lablec: str = ""):
        self.prs = Presentation(str(sablon))
        self.lablec = lablec
        # remove the sample slides of the template (the master and the layouts stay)
        sld = self.prs.slides._sldIdLst
        for s in list(sld):
            rid = s.get(qn("r:id"))
            self.prs.part.drop_rel(rid)
            sld.remove(s)
        self.lay = {l.name: l for l in self.prs.slide_layouts}

    def uj(self, layout: str = "2_Cím és tartalom"):
        """New slide with a layout of the template. The empty body placeholder of the content layout is
        removed, because the content is carried by precisely placed native shapes; the title placeholder stays."""
        if layout == "Title only":                 # alias of the content layout
            layout = "2_Cím és tartalom"
        s = self.prs.slides.add_slide(self.lay[layout])
        if layout != "1_Címdia":
            for ph in list(s.placeholders):
                if ph.placeholder_format.idx == 1:
                    ph._element.getparent().remove(ph._element)
            self._lablec(s)
        return s

    def _lablec(self, s):
        """Footer and slide number from the template's own placeholders (with field code)."""
        lay = s.slide_layout
        for ph in lay.placeholders:
            t = ph.placeholder_format.type
            if str(t).startswith("SLIDE_NUMBER") or str(t).startswith("FOOTER"):
                el = copy.deepcopy(ph._element)
                s.shapes._spTree.append(el)
        for sh in s.placeholders:
            t = str(sh.placeholder_format.type)
            if t.startswith("FOOTER") and self.lablec:
                sh.text_frame.text = self.lablec
                for p in sh.text_frame.paragraphs:
                    for r in p.runs:
                        r.font.size = Pt(10); r.font.color.rgb = rgb(FEHER); r.font.name = TORZS

    def ment(self, cel: Path):
        cel.parent.mkdir(parents=True, exist_ok=True)
        self.prs.save(str(cel))


# ------------------------------------------------------------------ text

def cim(s, szoveg: str, meret: int | None = None, fent=0.3, mag=1.12, szel=None, bal=BAL, szin=None):
    t = s.shapes.title
    if t is None:
        return None
    t.left, t.top = Inches(bal), Inches(fent)
    t.width, t.height = Inches(szel or (JOBB - bal)), Inches(mag)
    tf = t.text_frame
    tf.clear()
    tf.word_wrap = True
    bp = tf._txBody.find(qn("a:bodyPr"))
    bp.set("anchor", "b")
    for ch in list(bp):
        bp.remove(ch)
    etree.SubElement(bp, qn("a:normAutofit"))
    if meret is None:
        n = len(szoveg)
        meret = 32 if n <= 48 else 28 if n <= 70 else 24 if n <= 100 else 22
    p = tf.paragraphs[0]
    r = p.add_run(); r.text = szoveg
    r.font.size = Pt(meret)
    if szin:
        r.font.color.rgb = rgb(szin)
    return t


def stilus_runok(runok):
    """Output of source.runs -> flat (text, style) list; formulas are split into runs with sub/superscripts."""
    out = []
    for t, st in runok:
        if st.get("math"):
            for tt, ms in matek.szakaszok(t, {"i": True}):
                out.append((tt, {**{k: v for k, v in st.items() if k != "math"}, **ms, "math": True}))
        else:
            out.append((t, st))
    # merge consecutive runs of the same style, repeated spaces
    res = []
    for t, st in out:
        if res and res[-1][1] == st:
            res[-1] = (res[-1][0] + t, st)
        else:
            res.append((t, st))
    if res:
        res[0] = (res[0][0].lstrip(), res[0][1])
        res[-1] = (res[-1][0].rstrip(), res[-1][1])
    return [(re.sub(r" {2,}", " ", t), st) for t, st in res if t]


def szoveghossz(par):
    return sum(len(t) for t, _ in par["szak"])


_FONTOK = {}
_FONTFAJLOK = {
    ("IBM Plex Serif", 0, 0): "IBMPlexSerif-Regular", ("IBM Plex Serif", 1, 0): "IBMPlexSerif-Bold",
    ("IBM Plex Serif", 0, 1): "IBMPlexSerif-Italic", ("IBM Plex Serif", 1, 1): "IBMPlexSerif-BoldItalic",
    ("IBM Plex Mono", 0, 0): "IBMPlexMono-Regular", ("IBM Plex Mono", 1, 0): "IBMPlexMono-Bold",
    ("IBM Plex Mono", 0, 1): "IBMPlexMono-Italic", ("IBM Plex Mono", 1, 1): "IBMPlexMono-Bold",
    ("IBM Plex Sans", 0, 0): "IBMPlexSans-Regular", ("IBM Plex Sans", 1, 0): "IBMPlexSans-Bold",
    ("IBM Plex Sans", 0, 1): "IBMPlexSans-Italic", ("IBM Plex Sans", 1, 1): "IBMPlexSans-BoldItalic",
    ("Raleway", 0, 0): "Raleway-Regular", ("Raleway", 1, 0): "Raleway-Bold",
    ("Raleway", 0, 1): "Raleway-Italic", ("Raleway", 1, 1): "Raleway-BoldItalic",
    ("Raleway Black", 0, 0): "Raleway-Black", ("Raleway Black", 1, 0): "Raleway-Black",
    ("Raleway Black", 0, 1): "Raleway-Black", ("Raleway Black", 1, 1): "Raleway-Black",
}


def _font(csalad, felkover, dolt):
    """PIL font at 100 pt for measuring text width (None if not found)."""
    kulcs = (csalad, int(bool(felkover)), int(bool(dolt)))
    if kulcs in _FONTOK:
        return _FONTOK[kulcs]
    f = None
    nev = _FONTFAJLOK.get(kulcs) or _FONTFAJLOK.get(("IBM Plex Serif",) + kulcs[1:])
    try:
        from PIL import ImageFont
        import glob, os
        helyek = [os.path.expanduser("~/.fonts"), os.path.expanduser("~/.local/share/fonts"), "/usr/share/fonts",
                  "/Library/Fonts", os.path.expanduser("~/Library/Fonts"), "C:/Windows/Fonts"]
        for h in helyek:
            talalat = glob.glob(os.path.join(h, "**", nev + ".ttf"), recursive=True)
            if talalat:
                f = ImageFont.truetype(talalat[0], 100)
                break
    except Exception:
        f = None
    _FONTOK[kulcs] = f
    return f


def _sorok_szama(p, szel_pt, ppt):
    """Number of lines of a paragraph with real font metrics and word wrapping; None if there is no font."""
    alap = p.get("betu") or TORZS
    tokenek = [[]]
    for t, st in p["szak"]:
        csalad = MONO if st.get("code") else alap
        f = _font(csalad, st.get("b") or p.get("felkover"), st.get("i"))
        if f is None:
            return None
        meret = ppt * (0.7 if (st.get("sup") or st.get("sub")) else 1.0)
        for i, darab in enumerate(t.split("\n")):
            if i:
                tokenek.append([])
            for szo in re.split(r"(?<= )", darab):
                if szo:
                    tokenek[-1].append((f.getlength(szo.rstrip(" ")) * meret / 100, f.getlength(szo) * meret / 100))
    sor = 0
    for tk in tokenek:
        sor += 1
        x = 0.0
        for w_nelkul, w in tk:
            if x > 0 and x + w_nelkul > szel_pt:
                sor += 1
                x = 0.0
            if w_nelkul > szel_pt:
                sor += int(w_nelkul // szel_pt)
                x = w_nelkul % szel_pt
                continue
            x += w
    return sor


def becsult_magassag(parok, szel_in, pt, sorkoz=1.29):
    """Estimated text height (inches). Line spacing with the 1.08 value of bekezdesek(), measured in LibreOffice as 1.29 em."""
    h = 0.0
    for p in parok:
        ppt = p.get("meret") or pt
        beh = 0.32 if p.get("jel") else 0.0
        szel_pt = (szel_in - beh - 0.2) * 72 * 0.97
        sor = _sorok_szama(p, szel_pt, ppt)
        if sor is None:
            cpl = max(6, int(szel_pt / (ppt * 0.50)))
            sor = sum(max(1, math.ceil(len(d) * 1.06 / cpl)) for d in "".join(t for t, _ in p["szak"]).split("\n"))
        h += sor * ppt * sorkoz / 72 + (p.get("elotte", 6)) / 72
    return h + 0.12


def illeszt(parok, szel, mag, max_pt=24, min_pt=14):
    """The largest font size (pt) at which the paragraphs fit; None if they do not fit even at the smallest."""
    for pt in range(max_pt, min_pt - 1, -1):
        if becsult_magassag(parok, szel, pt) <= mag:
            return pt
    return None


def _run(p, t, st, pt, szin, betu=TORZS, felkover=False):
    r = p.add_run()
    r.text = t
    f = r.font
    f.size = Pt(pt)
    f.name = MONO if st.get("code") else betu
    if st.get("b") or felkover:
        f.bold = True
    if st.get("i"):
        f.italic = True
    if szin:
        f.color.rgb = rgb(st.get("szin", szin))
    rpr = r._r.get_or_add_rPr()
    if st.get("sup"):
        rpr.set("baseline", "30000")
    elif st.get("sub"):
        rpr.set("baseline", "-25000")
    if st.get("link"):
        try:
            r.hyperlink.address = st["link"]
        except Exception:
            pass
    return r


def _felsorolas(p, jel, szint=0, pt=20, szin=KEK):
    pPr = p._p.get_or_add_pPr()
    szeles = 0.46 if jel == "szam" else 0.30
    beh = int(Inches(szeles + 0.32 * szint))
    pPr.set("marL", str(beh)); pPr.set("indent", str(-int(Inches(szeles - 0.02))))
    for tag in ("a:buNone", "a:buChar", "a:buAutoNum", "a:buFont", "a:buClr", "a:buSzPct"):
        for e in pPr.findall(qn(tag)):
            pPr.remove(e)
    if jel is None:
        etree.SubElement(pPr, qn("a:buNone"))
        return
    bc = etree.SubElement(pPr, qn("a:buClr")); etree.SubElement(bc, qn("a:srgbClr")).set("val", szin)
    if jel == "szam":
        etree.SubElement(pPr, qn("a:buFont")).set("typeface", CIMBETU)
        etree.SubElement(pPr, qn("a:buAutoNum")).set("type", "arabicPeriod")
    else:
        etree.SubElement(pPr, qn("a:buFont")).set("typeface", "Arial")
        etree.SubElement(pPr, qn("a:buChar")).set("char", jel)


def bekezdesek(tf, parok, pt, szin=SOTET, igazit=None, sorkoz=1.08):
    tf.clear()
    elso = True
    for par in parok:
        p = tf.paragraphs[0] if elso else tf.add_paragraph()
        elso = False
        ppt = par.get("meret") or pt
        if par.get("jel"):
            _felsorolas(p, par["jel"], par.get("szint", 0), ppt, par.get("jelszin", KEK))
        else:
            _felsorolas(p, None)
            pPr = p._p.get_or_add_pPr(); pPr.set("marL", "0"); pPr.set("indent", "0")
        p.space_before = Pt(par.get("elotte", 6))
        p.line_spacing = sorkoz
        if par.get("igazit") or igazit:
            p.alignment = {"k": PP_ALIGN.CENTER, "j": PP_ALIGN.RIGHT, "b": PP_ALIGN.LEFT}[par.get("igazit") or igazit]
        for t, st in par["szak"]:
            _run(p, t, st, ppt, par.get("szin", szin), par.get("betu", TORZS), par.get("felkover", False))


def szovegdoboz(s, box, parok, pt=None, max_pt=24, min_pt=14, szin=SOTET, fuggoleges="t", igazit=None, margo=0.06):
    x, y, w, h = box
    if pt is None:
        pt = illeszt(parok, w - 2 * margo, h, max_pt, min_pt) or min_pt
    tb = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.auto_size = MSO_AUTO_SIZE.NONE
    for a in ("margin_left", "margin_right"):
        setattr(tf, a, Inches(margo))
    tf.margin_top = Inches(0.03); tf.margin_bottom = Inches(0.03)
    tf.vertical_anchor = {"t": MSO_ANCHOR.TOP, "m": MSO_ANCHOR.MIDDLE, "b": MSO_ANCHOR.BOTTOM}[fuggoleges]
    bekezdesek(tf, parok, pt, szin, igazit)
    return tb, pt


def panel(s, box, kitoltes=VILAGOS, vonal=None, sarok=0.06, alakzat=MSO_SHAPE.ROUNDED_RECTANGLE):
    x, y, w, h = box
    sh = s.shapes.add_shape(alakzat, Inches(x), Inches(y), Inches(w), Inches(h))
    sh.fill.solid(); sh.fill.fore_color.rgb = rgb(kitoltes)
    if vonal:
        sh.line.color.rgb = rgb(vonal); sh.line.width = Pt(1.25)
    else:
        sh.line.fill.background()
    sh.shadow.inherit = False
    if alakzat == MSO_SHAPE.ROUNDED_RECTANGLE:
        try:
            sh.adjustments[0] = sarok
        except Exception:
            pass
    sh.text_frame.text = ""
    return sh


def panel_szoveggel(s, box, parok, kitoltes=VILAGOS, szin=SOTET, max_pt=22, min_pt=14, margo=0.22, fuggoleges="t", vonal=None,
                    illesztett=False, min_mag=1.2):
    x, y, w, h = box
    pt = illeszt(parok, w - 2 * margo, h - 2 * margo * 0.8, max_pt, min_pt) or min_pt
    if illesztett:
        h = max(min_mag, min(h, becsult_magassag(parok, w - 2 * margo, pt) + 2 * margo * 0.8 + 0.1))
        box = (x, y, w, h)
    sh = panel(s, box, kitoltes, vonal)
    tf = sh.text_frame
    tf.word_wrap = True
    tf.auto_size = MSO_AUTO_SIZE.NONE
    tf.margin_left = tf.margin_right = Inches(margo)
    tf.margin_top = tf.margin_bottom = Inches(margo * 0.8)
    tf.vertical_anchor = {"t": MSO_ANCHOR.TOP, "m": MSO_ANCHOR.MIDDLE}[fuggoleges]
    bekezdesek(tf, parok, pt, szin)
    return sh, pt


def cimke(s, x, y, szoveg, kitoltes=KEK, szin=FEHER, pt=13, mag=0.36, szel=None):
    szel = szel or (0.36 + len(szoveg) * pt * 0.68 / 72)
    sh = panel(s, (x, y, szel, mag), kitoltes, sarok=0.5)
    tf = sh.text_frame
    tf.margin_left = tf.margin_right = Inches(0.1); tf.margin_top = tf.margin_bottom = Inches(0.0)
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = tf.paragraphs[0]; p.alignment = PP_ALIGN.CENTER
    _run(p, szoveg, {}, pt, szin, CIMBETU, True)
    return sh


def vonal(s, x1, y1, x2, y2, szin=KEK, vastag=2.0):
    ln = s.shapes.add_connector(1, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    ln.line.color.rgb = rgb(szin); ln.line.width = Pt(vastag)
    return ln


def kep(s, ut: Path, box, igazit="k"):
    """Picture scaled proportionally (contain) into the box; never crops."""
    from PIL import Image
    x, y, w, h = box
    with Image.open(ut) as im:
        iw, ih = im.size
    r = min(w / iw, h / ih)
    fw, fh = iw * r, ih * r
    fx = x + (w - fw) / 2 if igazit == "k" else x
    fy = y + (h - fh) / 2
    return s.shapes.add_picture(str(ut), Inches(fx), Inches(fy), Inches(fw), Inches(fh))


def jegyzet(s, szoveg: str):
    tf = s.notes_slide.notes_text_frame
    tf.text = szoveg.strip()


def tablazat(s, box, fej, sorok, pt=14):
    x, y, w, h = box
    nsor = len(sorok) + (1 if fej else 0)
    nosz = max(len(r) for r in ([fej] if fej else []) + sorok)
    sh = s.shapes.add_table(nsor, nosz, Inches(x), Inches(y), Inches(w), Inches(min(h, 0.42 * nsor)))
    tb = sh.table
    # column widths proportional to the content length
    hossz = [6.0] * nosz
    for r in ([fej] if fej else []) + sorok:
        for j, c in enumerate(r):
            hossz[j] = max(hossz[j], min(60, sum(len(t) for t, _ in c)))
    for r in ([fej] if fej else []) + sorok:
        for j, c in enumerate(r):
            leghosszabb_szo = max((len(w) for w in "".join(t for t, _ in c).split()), default=4)
            hossz[j] = max(hossz[j], min(26, leghosszabb_szo) * 1.3)
    ossz = sum(hossz)
    szel = [w * hossz[j] / ossz for j in range(nosz)]
    # minimum width: the longest word (at most 18 characters) must not be broken
    minsz = [0.5] * nosz
    for r in ([fej] if fej else []) + sorok:
        for j, c in enumerate(r):
            lsz = max((len(x) for x in "".join(t for t, _ in c).split()), default=3)
            minsz[j] = max(minsz[j], min(18, lsz) * pt * 0.56 / 72 + 0.16)
    for _ in range(3):
        hiany = sum(max(0, minsz[j] - szel[j]) for j in range(nosz))
        if hiany <= 0:
            break
        tobblet = [max(0, szel[j] - minsz[j]) for j in range(nosz)]
        ts = sum(tobblet)
        if ts <= 0:
            break
        szel = [max(szel[j], minsz[j]) - (hiany * tobblet[j] / ts if szel[j] > minsz[j] else 0) for j in range(nosz)]
    for j in range(nosz):
        tb.columns[j].width = Inches(szel[j])
    def tolt(i, r, fejlec):
        for j in range(nosz):
            cell = tb.cell(i, j)
            szak = r[j] if j < len(r) else []
            tf = cell.text_frame
            tf.word_wrap = True
            cell.margin_left = cell.margin_right = Inches(0.06)
            cell.margin_top = cell.margin_bottom = Inches(0.03)
            bekezdesek(tf, [{"szak": szak or [("", {})], "elotte": 0}], pt, FEHER if fejlec else SOTET, sorkoz=1.0)
            if fejlec:
                for p in tf.paragraphs:
                    for rr in p.runs:
                        rr.font.bold = True; rr.font.name = CIMBETU
                cell.fill.solid(); cell.fill.fore_color.rgb = rgb(KEK)
            else:
                cell.fill.solid(); cell.fill.fore_color.rgb = rgb(FEHER if i % 2 else HALVANY)
    i0 = 0
    if fej:
        tolt(0, fej, True); i0 = 1
    for k, r in enumerate(sorok):
        tolt(i0 + k, r, False)
    return sh


def szetoszt(parok, w, h, max_pt, min_pt, cel_pt=None):
    """Distribute paragraphs evenly over as few slides as possible (each fits at cel_pt or larger)."""
    cel_pt = cel_pt or min_pt
    n = 1
    while n <= len(parok):
        per = -(-len(parok) // n)
        darabok = [parok[i:i + per] for i in range(0, len(parok), per)]
        if all(illeszt(d, w, h, max_pt, cel_pt) is not None for d in darabok):
            return darabok
        n += 1
    return [[p] for p in parok]
