#!/usr/bin/env python3
"""Build the teaching materials (lecture slides and self-check quizzes) from the textbook source.

Usage from the repository root:

    python teaching/generator/build.py quiz             # HTML quizzes and the overview page from the question banks
    python teaching/generator/build.py slides           # slides of every chapter (teaching/slides/*.pptx)
    python teaching/generator/build.py slides 3 7       # only those of chapters 3 and 7
    python teaching/generator/build.py digest 5         # digest of the sections of chapter 5 (for writing questions)

The slides need Pandoc, python-pptx, Pillow, segno, lxml and PyYAML, plus XeLaTeX and pdftoppm
for the fallback images of the formulas; the quizzes need Python only.
"""
import sys
from pathlib import Path

GEN = Path(__file__).resolve().parent
ROOT = GEN.parents[1]
sys.path.insert(0, str(GEN))


def main(argv):
    if not argv or argv[0] not in ("quiz", "slides", "digest"):
        print(__doc__)
        return 1
    command, rest = argv[0], argv[1:]
    if command == "quiz":
        from teaching.quiz import main as run
        return run(["--root", str(ROOT)] + rest)
    if command == "slides":
        from teaching.slides import main as run
        out = [] if "--out" in rest else ["--out", str(ROOT / "teaching" / "slides")]
        return run(rest + ["--root", str(ROOT)] + out)
    import runpy
    sys.argv = ["digest", str(ROOT)] + rest
    runpy.run_module("teaching.digest", run_name="__main__")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]) or 0)
