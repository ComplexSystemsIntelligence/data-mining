"""Set the repository name in every configuration file of the book.

Usage:  python scripts/set_repo.py user/repository [--site https://user.github.io/repository/]

The command updates the links in _quarto.yml, CITATION.cff, .zenodo.json, README.md, index.qmd
and the appendices, then regenerates the Colab notebooks. To rebuild the covers
(figures/tikz/00-*.tex) and the preview image afterwards:
python scripts/build_figures.py --force 00-cover 00-back-cover and python scripts/make_social_preview.py.
"""
import argparse
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILES = ["_quarto.yml", "CITATION.cff", ".zenodo.json", "README.md", "index.qmd",
         "appendices/a-python.qmd", "_extensions/pannon/pannon-shortcodes.lua",
         "scripts/make_notebooks.py", "apps/README.md", "_extensions/pannon/pannon-header.tex",
         "figures/tikz/00-cover.tex", "figures/tikz/00-back-cover.tex", "scripts/make_social_preview.py"]

ap = argparse.ArgumentParser()
ap.add_argument("repo", help="GitHub repository: user/repository")
ap.add_argument("--site", help="address of the GitHub Pages site (default: https://user.github.io/repository/)")
a = ap.parse_args()
if not re.fullmatch(r"[\w.-]+/[\w.-]+", a.repo):
    sys.exit("Give the repository name in the form user/repository.")
user, name = a.repo.split("/")
site = a.site or f"https://{user.lower()}.github.io/{name}/"
cfg = (ROOT / "_quarto.yml").read_text(encoding="utf-8")
old_repo = re.search(r'book-repo:\s*"([^"]+)"', cfg).group(1)
old_site = re.search(r'book-site:\s*"([^"]+)"', cfg).group(1)
for f in FILES:
    p = ROOT / f
    if p.exists():
        t = p.read_text(encoding="utf-8").replace(old_site, site).replace(old_repo, a.repo)
        # on the covers and the preview image the address appears without scheme and trailing slash
        t = t.replace(old_site.split("://", 1)[1].rstrip("/"), site.split("://", 1)[1].rstrip("/"))
        p.write_text(t, encoding="utf-8")
        print("updated:", f)
subprocess.run([sys.executable, str(ROOT / "scripts" / "make_notebooks.py"), "--repo", a.repo, "--site", site], check=True)
print(f"Done: {old_repo} → {a.repo}, {old_site} → {site}")
