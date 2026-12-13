"""Compact, hand-editable text format of the question banks (teaching/questions/NN.txt).

Format (line-based, UTF-8):

    # comment
    @ sec-label                  the following questions belong to this section of the textbook
    E: question                  one correct answer
    + correct answer
    - wrong answer
    = explanation

    T: question                  several correct answers (every "+" line is correct)
    I+: statement                true statement   (I-: false statement)
    S: question                  numerical question
    > 42.4 ± 0.5 HUF             correct value, tolerance (absolute; relative if followed by "%") and unit
    P: question                  matching
    ~ left side :: right side

Questions are separated by blank lines. Numbers may use a decimal point or a decimal comma.
"""
from __future__ import annotations

import re
from pathlib import Path


def _szam(s):
    """Parse a number: "24,172.7", "24 172.7" and "1,234" use thousands separators; "0,5" a decimal comma."""
    s = s.replace("−", "-").replace(" ", "").replace("\u00a0", "").replace("\u202f", "")
    if "." in s or re.fullmatch(r"-?[1-9]\d{0,2}(,\d{3})+", s):
        return float(s.replace(",", ""))
    return float(s.replace(",", "."))


def beolvas(path: Path, chapter: str = "") -> dict:
    kerd = []
    szakasz = None
    akt = None
    sor_n = 0

    def lezar():
        nonlocal akt
        if akt:
            kerd.append(akt)
        akt = None

    for nyers in path.read_text(encoding="utf-8").splitlines():
        sor_n += 1
        s = nyers.strip()
        if not s:
            lezar(); continue
        if s.startswith("#"):
            continue
        if s.startswith("@"):
            lezar(); szakasz = s[1:].strip(); continue
        m = re.match(r"^(E|T|S|P|I\+|I-):\s*(.+)$", s)
        if m:
            lezar()
            t = m.group(1)
            if t == "E":
                akt = {"tipus": "egy", "kerdes": m.group(2), "valaszok": [], "helyes": None}
            elif t == "T":
                akt = {"tipus": "tobb", "kerdes": m.group(2), "valaszok": [], "helyes": []}
            elif t == "S":
                akt = {"tipus": "szam", "kerdes": m.group(2)}
            elif t == "P":
                akt = {"tipus": "par", "kerdes": m.group(2), "parok": []}
            else:
                akt = {"tipus": "igaz", "allitas": m.group(2), "helyes": t == "I+"}
            if szakasz:
                akt["szakasz"] = szakasz
            akt["_sor"] = sor_n
            continue
        if akt is None:
            raise ValueError(f"{path.name}:{sor_n}: line outside a question: {s}")
        if s[0] in "+-" and akt["tipus"] in ("egy", "tobb"):
            v = s[1:].strip()
            if s[0] == "+":
                if akt["tipus"] == "egy":
                    if akt["helyes"] is not None:
                        raise ValueError(f"{path.name}:{sor_n}: several correct answers in a single-answer question")
                    akt["helyes"] = len(akt["valaszok"])
                else:
                    akt["helyes"].append(len(akt["valaszok"]))
            akt["valaszok"].append(v)
        elif s.startswith("=") :
            akt["magyarazat"] = s[1:].strip()
        elif s.startswith(">") and akt["tipus"] == "szam":
            mm = re.match(r"^>\s*([−\-]?(?:\d{1,3}(?:[,   ]\d{3})+(?:\.\d+)?|\d+(?:[.,]\d+)?))\s*(?:±\s*(\d+(?:[.,]\d+)?)\s*(%?))?\s*(.*)$", s)
            if not mm:
                raise ValueError(f"{path.name}:{sor_n}: malformed number line: {s}")
            akt["valasz"] = _szam(mm.group(1))
            if mm.group(2):
                akt["tures"] = _szam(mm.group(2))
                if mm.group(3):
                    akt["relativ"] = True
            if mm.group(4).strip():
                akt["egyseg"] = mm.group(4).strip()
        elif s.startswith("~") and akt["tipus"] == "par":
            bal, _, jobb = s[1:].partition("::")
            akt["parok"].append([bal.strip(), jobb.strip()])
        else:
            raise ValueError(f"{path.name}:{sor_n}: unrecognised line: {s}")
    lezar()
    for i, q in enumerate(kerd, 1):
        q["id"] = f"{chapter}-{i:02d}" if chapter else f"{i:02d}"
        if q["tipus"] == "egy" and q["helyes"] is None:
            raise ValueError(f"{path.name}:{q['_sor']}: no correct answer")
        q.pop("_sor", None)
    return {"chapter": chapter, "kerdesek": kerd}
