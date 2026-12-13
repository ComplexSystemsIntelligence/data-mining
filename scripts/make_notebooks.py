"""Build Google Colab notebooks (notebooks/NN-name.ipynb) from the Quarto sources of the chapters.

A notebook contains the text (Markdown cells) and the code (code cells) of a chapter. Quarto
cross-references (@fig-x, @tbl-x, @sec-x, @eq-x) are turned into text following the book's
numbering ("Figure 5.1", "Table 5.1", "Section 5.2", "Chapter 5", "Appendix D", "Equation (5.1)");
figures and interactive elements are replaced by a note pointing to the web book. Cells marked
`#| eval: false` (e.g. PyTorch cells) get the `skip-execution` tag.

Usage:  python scripts/make_notebooks.py [--repo user/repository] [--branch main] [--site URL]
"""
import argparse
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHAPTERS = sorted((ROOT / "chapters").glob("[0-9][0-9]-*.qmd"))
APPENDICES = sorted((ROOT / "appendices").glob("[a-f]-*.qmd"))


def numbering():
    """Cross-reference labels → the book's numbering (chapter/section, figure, table, equation)."""
    refs = {}
    for i, f in enumerate(CHAPTERS, start=1):
        _scan(f.read_text(encoding="utf-8"), str(i), refs)
    for f in APPENDICES:
        _scan(f.read_text(encoding="utf-8"), f.name[0].upper(), refs)
    return refs


def _scan(text, prefix, refs):
    m = re.search(r"^# .*?\{#(sec-[\w-]+)", text, re.M)
    if m:
        refs[m.group(1)] = prefix
    sub = subsub = 0
    counters = {"fig": 0, "tbl": 0, "eq": 0}
    for line in text.splitlines():
        if line.startswith("## ") and ".unnumbered" not in line:
            sub += 1
            subsub = 0
            h = re.search(r"\{#(sec-[\w-]+)", line)
            if h:
                refs[h.group(1)] = f"{prefix}.{sub}"
        elif line.startswith("### ") and ".unnumbered" not in line:
            subsub += 1
            h = re.search(r"\{#(sec-[\w-]+)", line)
            if h:
                refs[h.group(1)] = f"{prefix}.{sub}.{subsub}"
        for kind in counters:
            labs = re.findall(r"\{#(" + kind + r"-[\w-]+)[\s}]", line) + re.findall(r"^#\| label: (" + kind + r"-[\w-]+)", line)
            for lab in labs:
                counters[kind] += 1
                refs[lab] = f"{prefix}.{counters[kind]}"



def number_headings(text, chap):
    """Drop the chapter title (the notebook header contains it) and number the sections
    as in the book (.unnumbered headings stay unnumbered)."""
    out, sub, subsub, fence, h1 = [], 0, 0, False, False
    for line in text.splitlines(keepends=True):
        if line.startswith("```"):
            fence = not fence
        if not fence:
            if line.startswith("# ") and not h1:
                h1 = True
                continue
            if line.startswith("## ") and ".unnumbered" not in line:
                sub, subsub = sub + 1, 0
                line = f"## {chap}.{sub} " + line[3:]
            elif line.startswith("### ") and ".unnumbered" not in line:
                subsub += 1
                line = f"### {chap}.{sub}.{subsub} " + line[4:]
        out.append(line)
    return "".join(out)


KIND = {"fig": "Figure", "tbl": "Table", "eq": "Equation"}
BOXES = {"roadmap": "What is this chapter about?",
         "case-business": "Running case · PannonShop",
         "case-engineering": "Running case · Pannon Plant"}


def ref_text(label, refs, bare=False):
    """A Quarto cross-reference label → the text Quarto renders ("Figure 5.1", "Section 5.2", ...)."""
    num = refs.get(label, "?")
    if bare:                                                          # [-@x]: number only
        return num
    kind = label.split("-", 1)[0]
    if kind == "sec":
        if num.isdigit():
            return f"Chapter {num}"
        if num.isalpha():
            return f"Appendix {num}"
        return f"Section {num}"
    if kind == "eq":
        return f"Equation ({num})"
    return f"{KIND[kind]} {num}"


XREF = r"@(?:fig|tbl|sec|eq)-[\w-]*\w"


def clean_markdown(md, refs):
    md = re.sub(r"\{\{<.*?>\}\}", "", md)                                  # shortcodes
    for cls, title in BOXES.items():                                       # boxes: bold title, as in the EPUB
        md = re.sub(r"^:::+\s*\{\." + cls + r"\b.*$", f"**{title}**\n", md, flags=re.M)
    md = re.sub(r"^:::.*$", "", md, flags=re.M)                            # other div fences
    md = re.sub(r"!\[(.*?)\]\(\.\./figures/build/(.*?)\.svg\)\{(.*?)\}",
                lambda m: _figure_note(m, refs), md, flags=re.S)
    # cross-references (before the citations, so that [@fig-x] is not taken for a citation)
    md = re.sub(r"\[-(" + XREF + r")\]", lambda m: ref_text(m.group(1)[1:], refs, bare=True), md)
    md = re.sub(r"\[(" + XREF + r"(?:\s*[;,]\s*" + XREF + r")*)\]",
                lambda m: ", ".join(ref_text(x[1:], refs) for x in re.findall(XREF, m.group(1))), md)
    md = re.sub(r"(?<![\w@])(" + XREF + r")",
                lambda m: ref_text(m.group(1)[1:], refs), md)
    md = re.sub(r"@(Fig|Tbl|Sec|Eq)(-[\w-]*\w)",                           # capitalised form, e.g. @Fig-x
                lambda m: ref_text(m.group(1).lower() + m.group(2), refs), md)
    md = re.sub(r"[ \t]*\[@([\w-]+)(;\s*@[\w-]+)*\]", "", md)                     # literature citations
    md = re.sub(r"@([a-z][a-z0-9]+[0-9]{4}[a-z]*)", r"\1", md)
    md = re.sub(r"\{#[\w-]+\}", "", md)
    md = re.sub(r"\{\.unnumbered\}", "", md)
    md = re.sub(r"\n{3,}", "\n\n", md)
    return md.strip()


def _figure_note(m, refs):
    lab = re.search(r"#(fig-[\w-]+)", m.group(3))
    name = f"Figure {refs.get(lab.group(1), '?')}" if lab else "Figure"
    cap = m.group(1)
    return f"*[{name} in the web book: {cap[:90]}{'…' if len(cap) > 90 else ''}]*"


def cells_from_qmd(text, refs):
    cells, buf = [], []
    parts = re.split(r"(```\{python\}.*?```)", text, flags=re.S)
    for part in parts:
        if part.startswith("```{python}"):
            if buf:
                md = clean_markdown("".join(buf), refs)
                if md:
                    cells.append(("markdown", md, []))
                buf = []
            body = part[len("```{python}"):-3].strip("\n")
            opts = [l for l in body.splitlines() if l.startswith("#|")]
            code = "\n".join(l for l in body.splitlines() if not l.startswith("#|")).strip()
            tags = ["skip-execution"] if any("eval: false" in o for o in opts) else []
            if tags:
                code = "# This cell requires the PyTorch package (pre-installed in Colab).\n" + code
            cells.append(("code", code, tags))
        else:
            buf.append(part)
    if buf:
        md = clean_markdown("".join(buf), refs)
        if md:
            cells.append(("markdown", md, []))
    return cells


def notebook(cells, title, nb_name, repo, branch, site):
    def md(src):
        return {"cell_type": "markdown", "metadata": {}, "source": src}

    def code(src, tags=()):
        meta = {"tags": list(tags)} if tags else {}
        return {"cell_type": "code", "execution_count": None, "metadata": meta, "outputs": [], "source": src}

    head = [
        md(f'<img src="{site.split("chapters/")[0]}assets/logo/pe-cimer-nevjel-fekvo-kek.png" '
           'alt="University of Pannonia" height="56">\n\n'
           f"# {title}\n\n*János Abonyi: Data Science – A Tool for Efficiency. Theory and Practice in Python "
           f"(2nd edition, 2026).* Web version of the chapter: <{site}>\n\n"
           f"[![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)]"
           f"(https://colab.research.google.com/github/{repo}/blob/{branch}/notebooks/{nb_name}.ipynb)\n\n"
           "The text may be used under CC BY-NC 4.0 (non-commercial use), the code under the MIT licence."),
        code("# Install the book's companion package (in Colab; for local runs: pip install -e .)\n"
             "import sys\n"
             "if 'google.colab' in sys.modules:\n"
             f"    !pip install -q git+https://github.com/{repo}.git"),
    ]
    body = [md(src) if kind == "markdown" else code(src, tags) for kind, src, tags in cells]
    return {"cells": head + body,
            "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
                         "language_info": {"name": "python"}, "colab": {"provenance": []}},
            "nbformat": 4, "nbformat_minor": 5}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default="ComplexSystemsIntelligence/data-mining")
    ap.add_argument("--branch", default="main")
    ap.add_argument("--site", default="https://complexsystemsintelligence.github.io/data-mining/")
    a = ap.parse_args()
    refs = numbering()
    out = ROOT / "notebooks"
    out.mkdir(exist_ok=True)
    listing = []
    for i, f in enumerate(CHAPTERS, start=1):
        text = f.read_text(encoding="utf-8")
        title = re.search(r"^# (.*?)\s*\{", text, re.M).group(1)
        cells = cells_from_qmd(number_headings(text, i), refs)
        if not any(k == "code" for k, _, _ in cells):
            continue
        nb = notebook(cells, f"{i}. {title}", f.stem, a.repo, a.branch, a.site + "chapters/" + f.stem + ".html")
        (out / f"{f.stem}.ipynb").write_text(json.dumps(nb, ensure_ascii=False, indent=1), encoding="utf-8")
        listing.append((f.stem, f"{i}. {title}"))
    readme = ["# Colab notebooks", "",
              "The code of the book's chapters as runnable notebooks. The notebooks are generated from the "
              "chapter sources by `scripts/make_notebooks.py` – do not edit them by hand.", "",
              "| Chapter | Open |", "|---|---|"]
    for stem, title in listing:
        readme.append(f"| {title} | [![Colab](https://colab.research.google.com/assets/colab-badge.svg)]"
                      f"(https://colab.research.google.com/github/{a.repo}/blob/{a.branch}/notebooks/{stem}.ipynb) |")
    (out / "README.md").write_text("\n".join(readme) + "\n", encoding="utf-8")
    print(f"{len(listing)} notebooks written to {out}.")


if __name__ == "__main__":
    main()
