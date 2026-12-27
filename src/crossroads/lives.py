"""The simulated lives themselves: plots of many paths, and a few lives told step by step."""

from __future__ import annotations

from pathlib import Path

import numpy as np

from .drawing import _whole_years, number
from .schemas import Hypothesis, SimulationResult

SHOWN = 150  # paths per scenario in the plots; the quantiles use every simulated life


def _year(value: float) -> str:
    return f"{value:.1f}"


def load_samples(root: Path, calibrated: bool) -> dict[str, np.ndarray]:
    """Saved arrays, of all lives or only of those like the real one."""
    saved = np.load(root / "simulation" / "result_samples.npz")
    if calibrated:
        return {k[6:]: saved[k] for k in saved.files if k.startswith("like__")}
    return {k: saved[k] for k in saved.files if not k.startswith("like__")}


def load_lives(samples: dict[str, np.ndarray], hypothesis: Hypothesis) -> dict[str, dict[str, np.ndarray]]:
    """Scenario -> saved arrays, cut to the lives that meet the condition in every scenario, so indexes line up."""
    names = [s.name for s in hypothesis.scenarios]
    count = min(len(samples[f"{s}__track:{t.name}"]) for s in names for t in hypothesis.tracks)
    kept = np.all([samples[f"{s}__condition"][:count] for s in names], axis=0)
    keys = [f"track:{t.name}" for t in hypothesis.tracks] + [f"event:{e.name}" for e in hypothesis.events]
    return {s: {k: samples[f"{s}__{k}"][:count][kept] for k in keys} for s in names}


def path_figure(axes, hypothesis, result: SimulationResult, lives, colours, label):
    """Rows are tracks, columns are scenarios."""
    now = hypothesis.as_of_year
    for row, track in zip(axes, hypothesis.tracks, strict=True):
        shown = [lives[s.name][f"track:{track.name}"][:SHOWN] for s in hypothesis.scenarios]
        # One extreme life must not flatten all the others.
        pooled = np.concatenate([x.ravel() for x in shown])
        low, high = np.quantile(pooled, [0.005, 0.995])
        pad = 0.05 * ((high - low) or 1)
        for k, (ax, scenario, paths) in enumerate(zip(row, hypothesis.scenarios, shown, strict=True)):
            ax.plot(result.timeline, paths.T, color=colours[k], lw=0.6, alpha=0.22)
            q = result.scenarios[scenario.name].tracks[track.name]
            ax.plot(result.timeline, q["q50"], color="#191919", lw=2)
            for edge in ("q05", "q95"):
                ax.plot(result.timeline, q[edge], color="#191919", lw=1, ls=(0, (4, 3)))
            if now and result.timeline[0] < now < result.timeline[-1]:
                ax.axvline(now, color="#666666", lw=0.8)
                ax.annotate("now", (now, 1), xycoords=("data", "axes fraction"), xytext=(3, -9),
                            textcoords="offset points", fontsize=8, color="#666666")  # fmt: skip
            if result.calibrated and scenario.name == result.calibration.scenario:
                real = [f for f in result.calibration.facts if f.name == track.name]
                (rings,) = ax.plot([f.time for f in real], [f.value for f in real], "o", ms=7, mfc="white", mec="#191919", mew=2,
                                   clip_on=False, zorder=5)  # fmt: skip
                rings.set_in_layout(False)  # or an unclipped ring at the edge squeezes the panels
            ax.set_ylim(low - pad, high + pad)
            ax.set_xlim(result.timeline[0], result.timeline[-1])
            ax.xaxis.set_major_locator(_whole_years())
            ax.xaxis.set_major_formatter("{x:.0f}")
            ax.grid(axis="y", color="#e7e7e7")
            ax.set_title(label(scenario.name), fontsize=9, color="#191919", loc="left")
        row[0].set_ylabel(f"{label(track.name)}\n({track.unit})", fontsize=8)


def tell(hypothesis: Hypothesis, times: list[float], life: dict[str, np.ndarray], i: int) -> str:
    """One life in words, straight from the simulated numbers."""
    happened = sorted((float(life[f"event:{e.name}"][i]), e.name.replace("_", " ")) for e in hypothesis.events)
    steps = [f"{_year(when)} {what}" for when, what in happened if np.isfinite(when)] or ["none of the events"]
    ends = [f"{t.name.replace('_', ' ')} {number(life[f'track:{t.name}'][i][-1])} {t.unit}" for t in hypothesis.tracks]
    return f"{'; '.join(steps)}. In {_year(times[-1])}: {', '.join(ends)}."


def typical_lives(hypothesis: Hypothesis, lives) -> list[tuple[str, int]]:
    """A low, a middle and a high life by the first track at the end, in the scenario asked about."""
    final = lives[hypothesis.counterfactual.name][f"track:{hypothesis.tracks[0].name}"][:, -1]
    order = np.argsort(final, kind="stable")
    return [(name, int(order[int(q * (len(order) - 1))])) for name, q in (("low", 0.1), ("middle", 0.5), ("high", 0.9))]
