"""What the reports share: colours, axes, saving a plot, and how names and figures are written."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator

SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600"]
INK, MUTED, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
KINDS = {
    "definition": "from the question",
    "personal": "about you",
    "evidence": "evidence",
    "estimated": "fitted to data",
    "assumption": "**assumption**",
}


def _axes(width=7.2, height=3.2, columns=1):
    plt.rcParams.update({"font.size": 9, "font.family": "sans-serif", "text.color": INK, "axes.labelcolor": MUTED,
                         "xtick.color": MUTED, "ytick.color": MUTED})  # fmt: skip
    fig, axes = plt.subplots(1, columns, figsize=(width, height), squeeze=False, layout="constrained")
    for ax in axes[0]:
        ax.spines[["top", "right", "left"]].set_visible(False)
        ax.spines["bottom"].set_color(AXIS)
        ax.tick_params(length=0)
        ax.set_axisbelow(True)
    return fig, axes[0]


def _label(name: str) -> str:
    return name.replace("_", " ")


def _save(fig, root: Path, name: str, alt: str) -> str:
    (root / "figures").mkdir(exist_ok=True)
    fig.savefig(root / "figures" / f"{name}.png", dpi=160, facecolor="white")
    plt.close(fig)
    return f"![{alt}](figures/{name}.png)\n"


def _whole_years():
    return MaxNLocator(5, integer=True)


def number(value: float) -> str:
    """Four digits that matter, written out in full."""
    return f"{float(f'{value:.4g}'):,.10g}"
