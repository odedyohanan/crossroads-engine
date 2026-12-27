"""Risk over time: how likely a failure was at each moment of a life that ended in it. Computed by runner.trace."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from matplotlib.ticker import PercentFormatter

from . import runner
from .config import Budget
from .drawing import GRID, INK, MUTED, SERIES, _axes, _label, _save, _whole_years, number
from .sandbox import run_python
from .schemas import FactCheck, Hypothesis, RiskTrace

LIMITS = """- The chance at each moment uses only facts dated up to then. It is an average over everything unknown about the person.
- A rise shows when failure became likelier, not why. A fact can reveal what was true all along, be bad luck, or follow from
  a decision; this curve cannot tell these apart.
- It assumes the person goes on as the model's people do. So it shows no point of no return: a better choice might still
  have lowered the risk.
- History that the model takes from data, such as prices or a pandemic, happens in every simulated life. The early risk
  therefore includes events that nobody could have known about then.
"""


def ready(folder: Path, job: dict, hypothesis: Hypothesis, failure: str) -> None:
    """Turn a copy of a saved simulation folder into one that traces a failure. Raises ValueError if the facts do not allow it."""
    if failure not in {e.name for e in hypothesis.events}:
        raise ValueError(f"{failure} is not an event of this experiment; choose from {', '.join(e.name for e in hypothesis.events)}")
    end = next((f.time for f in hypothesis.facts if f.name == failure and f.happened), None)
    if end is None:
        raise ValueError(f"say when the failure happened, for example --fact {failure}=2021.5")
    if vague := [f.name for f in hypothesis.facts if f.happened and f.time is None]:
        raise ValueError(f"say in which year these happened: {', '.join(vague)}")
    if late := [f.name for f in hypothesis.facts if f.name != failure and f.time is not None and f.time >= end]:
        raise ValueError(f"these facts are not from before the failure: {', '.join(late)}")
    job.pop("facts", None)
    job["trace"] = {
        "scenario": hypothesis.real,
        "failure": failure,
        "facts": [f.model_dump(exclude={"stated_as"}) for f in hypothesis.facts],
    }
    shutil.copy(runner.__file__, folder / "runner.py")
    (folder / "job.json").write_text(json.dumps(job, indent=1))


def follow(folder: Path, budget: Budget) -> RiskTrace:
    run_python("runner.py", ["job.json", "trace.json"], folder, timeout=budget.simulation_seconds, unsafe=budget.unsafe, long=True)
    return RiskTrace.model_validate_json((folder / "trace.json").read_text())


def _said(f: FactCheck) -> str:
    return f"{_label(f.name)} {number(f.value)}" if f.happened is None else _label(f.name)


def _percent(chance: float | None) -> str:
    return "too few lives" if chance is None else f"{chance:.0%}"


def table(t: RiskTrace) -> str:
    """Where the chance moved: with each fact, and in the time between facts."""
    rows = ["| Moment | What became known | Chance before | Chance after | Change |", "|---|---|---|---|---|"]

    def row(when, what, before, after):
        change = "" if before is None or after is None else f"{100 * (after - before):+.0f}"
        rows.append(f"| {when} | {what} | {_percent(before)} | {_percent(after)} | {change} |")

    then = t.points[0]
    for k, f in enumerate(t.facts):
        before, after = (p for p in t.points if p.fact == k)
        if f.time > then.time:
            row(f"{then.time:.1f} to {f.time:.1f}", f"not yet: {_label(t.failure)}", then.chance, before.chance)
        row(f"{f.time:.1f}", _said(f), before.chance, after.chance)
        then = after
    return "\n".join(rows)


def _figure(root: Path, t: RiskTrace) -> str:
    fig, (ax,) = _axes(height=3.8)
    times = [p.time for p in t.points]
    before = [p for p in t.points if not (p.known and p.fact == len(t.facts) - 1)]
    ax.plot([p.time for p in before], [p.plain for p in before], color=MUTED, lw=1.2, ls=(0, (4, 3)),
            label=f"knowing only “{_label(t.failure)}”: not yet")  # fmt: skip
    ax.plot(times, [p.chance for p in t.points], color=SERIES[1], lw=2, label="knowing the facts so far")
    after = [next(p for p in t.points if p.fact == k and p.known) for k in range(len(t.facts))]
    marked = [(k, p) for k, p in enumerate(after, 1) if p.chance is not None]
    ax.plot([p.time for _, p in marked], [p.chance for _, p in marked], "o", ms=7, mfc="white", mec=SERIES[1], mew=2, zorder=3)
    for k, p in marked:
        ax.annotate(str(k), (p.time, p.chance), xytext=(0, 8), textcoords="offset points", ha="center", color=INK)
    ax.set_ylim(0, 1.09)
    ax.yaxis.set_major_formatter(PercentFormatter(1))
    ax.xaxis.set_major_locator(_whole_years())
    ax.xaxis.set_major_formatter("{x:.0f}")
    ax.grid(axis="y", color=GRID)
    ax.set_title(f"Chance of “{_label(t.failure)}”, as it stood at each moment", fontsize=10, color=INK, loc="left")
    ax.legend(frameon=False, loc="lower left", fontsize=8)
    return _save(fig, root, "risk", f"Chance of {_label(t.failure)} over time")


def write(root: Path, t: RiskTrace, hypothesis: Hypothesis, source: str, note: str) -> None:
    fits = []
    for k, f in enumerate(t.facts, 1):
        if f.happened is None:
            fits.append(f"| {k} | {_said(f)} | {f.time:.1f} | {number(f.low)} to {number(f.high)} | {f.share:.0%} lie below |")
        else:
            fits.append(f"| {k} | {_said(f)} | {f.time:.1f} |  | happens in {f.share:.0%}, whatever the date |")
    fits += [f"|  | never: {_said(f)} |  |  | {f.share:.0%} agree |" for f in t.never]
    event = next(e for e in hypothesis.events if e.name == t.failure)
    known = [p for p in t.points if p.error is not None]
    doc = [
        f"# How likely was the failure, and when?\n\nFailure: **{_label(t.failure)}**. {event.description}\n",
        f"Path: “{_label(t.scenario)}”. Model: `{source}`, unchanged.\n",
        f"> {note}\n" if note else "",
        f"**No full curve.** {t.problem}\n" if t.problem else "",
        _figure(root, t),
        "Numbers mark the facts. The dashed line uses no facts except that the failure had not happened yet.\n",
        f"## Where the chance moved\n\n{table(t)}\n",
        f"Simulation error is at most {196 * max(p.error for p in known):.1f} points (95%), and slightly more "
        "between seeds, because how close a match must be is itself simulated.\n" if known else "",
        "## The facts against the model\n\nCompared with simulated lives on this path that had not failed by then.\n",
        "| | Fact | When | 90% of simulated lives | Where it falls |\n|---|---|---|---|---|\n" + "\n".join(fits) + "\n",
        f"The scarcest moment rests on about {min(p.effective for p in t.points):,.0f} matching lives out of {t.tried:,}.\n",
        f"## What this cannot show\n\n{LIMITS}",
    ]
    (root / "trace.md").write_text("\n".join(part for part in doc if part))
