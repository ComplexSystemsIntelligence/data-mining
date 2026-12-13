"""Build the social-media preview image (1280×640) of the GitHub repository.

Usage:  python scripts/make_social_preview.py   ->  assets/social-preview.png
Upload the image under the repository's Settings → Social preview.
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.font_manager import FontProperties
from matplotlib.patches import Polygon

ROOT = Path(__file__).resolve().parents[1]
FONTS = ROOT / "assets" / "fonts"
BLUE = "#285780"


def fp(name: str, size: float) -> FontProperties:
    return FontProperties(fname=FONTS / name, size=size)


def main() -> None:
    fig = plt.figure(figsize=(12.8, 6.4), dpi=100)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, 1280)
    ax.set_ylim(0, 640)
    ax.axis("off")
    ax.add_patch(Polygon([[0, 0], [1280, 0], [1280, 150], [0, 92]], closed=True, color=BLUE))
    rng = np.random.default_rng(2026)
    for cx, cy, c in [(990, 440, "#285780"), (1130, 335, "#5f8fbf"), (935, 275, "#9bbbd9")]:
        p = rng.normal([cx, cy], [42, 34], size=(70, 2))
        ax.scatter(p[:, 0], p[:, 1], s=26, color=c, alpha=0.55, lw=0)
        ax.scatter([cx], [cy], s=150, marker="x", color=BLUE, lw=2.4, alpha=0.9)
    logo = plt.imread(ROOT / "assets" / "logo" / "pe-cimer-nevjel-fekvo-kek.png")
    h = 56
    w = h * logo.shape[1] / logo.shape[0]
    ax.imshow(logo, extent=(82, 82 + w, 568, 568 + h), interpolation="lanczos", zorder=3)
    ax.set_xlim(0, 1280)
    ax.set_ylim(0, 640)
    ax.text(80, 470, "Data Science", fontproperties=fp("Raleway-Black.otf", 64), color=BLUE)
    ax.text(84, 405, "A Tool for Efficiency", fontproperties=fp("IBMPlexSerif-Regular.otf", 34), color="#1d2733")
    ax.text(84, 335, "Theory and Practice in Python", fontproperties=fp("IBMPlexSerif-Italic.otf", 24), color="#3a4654")
    ax.text(84, 295, "2nd, completely revised edition", fontproperties=fp("IBMPlexSans-Regular.otf", 20), color="#3a4654")
    ax.text(84, 205, "János Abonyi", fontproperties=fp("Raleway-Bold.otf", 27), color=BLUE)
    ax.text(84, 168, "University of Pannonia · Veszprém · 2026", fontproperties=fp("IBMPlexSans-Regular.otf", 18), color="#3a4654")
    ax.text(84, 40, "complexsystemsintelligence.github.io/data-mining",
            fontproperties=fp("IBMPlexSans-SemiBold.otf", 18), color="white")
    ax.text(1196, 40, "web book · PDF · EPUB · Colab", fontproperties=fp("IBMPlexSans-Regular.otf", 16),
            color="white", ha="right")
    out = ROOT / "assets" / "social-preview.png"
    fig.savefig(out, dpi=100, facecolor="white")
    print("written:", out)


if __name__ == "__main__":
    main()
