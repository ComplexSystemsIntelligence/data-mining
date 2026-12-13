"""Chapter digest for compiling the question banks (authoring aid).

Usage:  python teaching/generator/build.py digest 5 [-s max_chars_per_section]
"""
from __future__ import annotations
import json, sys, re
from pathlib import Path
from .source import Konyv, plain, blokk_szoveg, sentences


def kivonat(k: Konyv, i: int, hossz=9000, szakasz_max=0) -> str:
    f = k.chapter(i)
    R, C = k.refs, k.cites
    out = [f"# {f.szam}. {f.cim}"]
    for b in f.bevezeto:
        if b.tipus == "doboz" and b.adat["fajta"] in ("cel", "roadmap"):
            out.append("GOAL: " + blokk_szoveg(b.adat["blokkok"], k).replace("\n\n", " | "))
    for sz in f.szakaszok:
        kezd = len(out)
        out.append(f"\n@ {sz.azon}  [{sz.szam} {sz.cim}]")
        for b in sz.blokkok:
            a = b.adat
            if b.tipus == "para":
                ms = sentences(plain(a["inl"], R, C))
                if ms:
                    out.append("· " + " ".join(ms[:2])[:260])
            elif b.tipus in ("lista", "szamlista"):
                out.append("  " + " / ".join(blokk_szoveg(it, k)[:120] for it in a["elemek"][:6]))
            elif b.tipus == "keplet":
                out.append(f"  FORMULA {a.get('szam','')}: {a['tex'][:160]}")
            elif b.tipus == "doboz" and a["fajta"] in ("fogalom", "hiba", "pelda", "eset", "baleset"):
                out.append(f"  [{a['fajta'].upper()}: {a['cim']}] " + blokk_szoveg(a["blokkok"], k)[:450].replace("\n\n", " "))
            elif b.tipus == "abra":
                out.append(f"  FIGURE {a['szam']}: " + plain(a["felirat"], R, C)[:200])
            elif b.tipus == "tablazat":
                out.append(f"  TABLE {a['szam']}: " + plain(a["felirat"], R, C)[:120] + " || " +
                           " ; ".join(" | ".join(plain(c, R, C)[:30] for c in r) for r in a["sorok"][:6]))
            elif b.tipus == "alcim":
                out.append(f"  ### {a['cim']}")
    if szakasz_max:
        # truncation per section: each section at most szakasz_max characters
        uj, cur = [], []
        def zar():
            t = "\n".join(cur)
            uj.append(t[:szakasz_max] + (" …" if len(t) > szakasz_max else ""))
        for sor in out:
            if sor.startswith("\n@ "):
                if cur: zar()
                cur = [sor]
            else:
                if cur: cur.append(sor)
                else: uj.append(sor)
        if cur: zar()
        out = uj
    zaro = []
    for kk in ("summary", "selfcheck", "solution", "review"):
        for b in f.zaro.get(kk, []):
            bl = b.adat["blokkok"] if b.tipus == "doboz" else [b]
            zaro.append(f"\n{kk.upper()}: " + blokk_szoveg(bl, k)[:3000])
    s = "\n".join(out)
    z = "\n".join(zaro)
    return s[:max(2000, hossz - len(z[:4500]))] + "\n" + z[:4500]


if __name__ == "__main__":
    gy = Path(sys.argv[1]).resolve()
    cfg = json.loads((gy / "teaching" / "book.json").read_text(encoding="utf-8"))
    k = Konyv(cfg, gy)
    args = sys.argv[2:]
    sm = 0
    if "-s" in args:
        j = args.index("-s"); sm = int(args[j + 1]); del args[j:j + 2]
    for n in args:
        print(kivonat(k, int(n) - 1, 16000 if sm else 14000, sm))
