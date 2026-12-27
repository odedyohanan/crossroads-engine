"""The page that says where the failure started, with the risk over time and the lives that could have branched off."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from matplotlib.ticker import PercentFormatter

from .backward import MISTAKE, NO_RETURN, TURNING, WINDOW, passed
from .drawing import GRID, INK, KINDS, MUTED, SERIES, _axes, _label, _save, _whole_years, number, plt
from .schemas import EvidenceRegistry, LifeStory, Verdict

STATUS = {
    "estimate": "Answer",
    "conditional_estimate": "Answer, with reservations",
    "insufficient_evidence": "No reliable answer",
}
STANDS_OUT = 0.5
ALSO = 0.2  # share of versions from which another mistake is named too


def _cell(text) -> str:
    return " ".join(str(text).replace("|", "/").split())


def when(t: float) -> str:
    return f"{('early', 'mid', 'late')[int((t % 1) * 3)]} {int(t)}"


def _amount(value: float, unit: str) -> str:
    return f"{value:g}" if unit.endswith("year") and "per" not in unit and 1000 < value < 3000 else number(value)


def _points(x: float) -> str:
    return f"{100 * x:+.0f}"


def _range(row: dict) -> str:
    """The cost of a decision in 90% of the versions, or one number if they agree."""
    low, high = f"{100 * row['low']:.0f}", f"{100 * row['high']:.0f}"
    return low if low == high else f"{low} to {high}"


def _cost(row: dict) -> str:
    """The average, which adds up with the rest of the ledger, and the range that it hides."""
    return _points(row["change"]) + (f" ({_range(row)})" if " to " in _range(row) else "")


def decisions(failure: dict) -> list[dict]:
    return [r for r in failure["rows"] if r["kind"] == "decision"]


def headline(failure: dict, story: LifeStory) -> str:
    known = {d.name: d for d in story.decisions}
    rows = decisions(failure)
    top = max(rows, key=lambda r: r["costliest"], default=None)
    start = f"At the start, even the best choices left a risk of {failure['start']:.0%}."
    if top is None or failure["no_mistake"] >= max(STANDS_OUT, top["costliest"]):
        return (
            f"**Most likely no mistake, but bad luck.** In {failure['no_mistake']:.0%} of the versions of this life that fit the "
            f"facts, no choice raised the risk by {100 * MISTAKE:.0f} points or more. {start}"
        )
    d, option = known[top["name"]], top["real"].partition(".")[2]
    did = next(o.description for o in d.options if o.name == option)
    best = min(top["options"], key=lambda o: o["chance"])["name"].partition(".")[2]
    other = next(o.description for o in d.options if o.name == best)
    text = (
        f"In {top['costliest']:.0%} of the versions of this life that fit the facts, the costliest mistake was made in "
        f"{when(top['time'])}: {did}. The best alternative was: {other}."
    )
    if " to " in _range(top):
        text += (
            f" How much it cost is uncertain: it raised the lowest risk still achievable by {_range(top)} points in 90% of the versions, and by "
            f"about {100 * top['blamed']:.0f} where it was the costliest mistake. The average over all versions is {100 * top['change']:.0f}."
        )
    else:
        text += f" It raised the lowest risk still achievable by {_range(top)} points."
    if next(o.source for o in d.options if o.name == best) == "suggested":
        text += " Your story does not mention that option, so check that it was really open."
    for r in sorted(rows, key=lambda r: -r["costliest"]):
        if r is not top and r["costliest"] >= ALSO:
            did = next(o.description for o in known[r["name"]].options if o.name == r["real"].partition(".")[2])
            text += f" In {r['costliest']:.0%} it was another one, in {when(r['time'])}: {did}."
    stands = "**One choice stands out.** " if top["costliest"] >= STANDS_OUT else "**No choice stands out clearly.** The likeliest: "
    luck = f" In {failure['no_mistake']:.0%} there was no mistake at all. {start}"
    return stands + text + luck


def happened(luck: dict, story: LifeStory) -> str:
    """What the story reports from a stretch of luck."""
    met = "; ".join(_cell(c.description) for c in story.circumstances if c.time is not None and luck["from"] < c.time <= luck["to"])
    return "what happened" + (f", in a time with: {met}" if met else "")


def answers(failure: dict, story: LifeStory, times: list[float]) -> str:
    """Where it started means several things, and they need not agree."""
    known = {(d.name, o.name): o.description for d in story.decisions for o in d.options}
    chosen = decisions(failure)
    did = {r["name"]: _cell(known[tuple(r["real"].split(".", 1))]) for r in chosen}
    rows = ["| Where it started | Answer | How clear |", "|---|---|---|"]
    for title, key in (("First mistake", "first"), ("Costliest mistake", "costliest")):
        top = max(chosen, key=lambda r: r[key], default=None)
        if top is None or top[key] < 0.005:
            rows.append(f"| {title} | none | in {failure['no_mistake']:.0%} of versions |")
        else:
            rows.append(f"| {title} | {when(top['time'])}: {did[top['name']]} | in {top[key]:.0%} of versions |")
    for title, level in (("Turning point: from here on failure was more likely than not, even with the best choices", TURNING),
                         (f"Point of no return: even the best choices left a risk above {NO_RETURN:.0%}", NO_RETURN)):  # fmt: skip
        found = passed(failure, times, level)
        if found is None:
            left = f"after your last choice it could still be avoided in {1 - chosen[-1]['before'] - chosen[-1]['change']:.0%}" if chosen else ""
            rows.append(f"| {title} | none before the failure itself | {left} |")
        elif found["before"] is None:
            rows.append(f"| {title} | from the start | risk {found['after']:.0%} |")
        else:
            luck = next((r for r in failure["rows"] if r["kind"] == "luck" and r["from"] < found["time"] <= r["to"]), None)
            why = did[found["decision"]] if found["decision"] else happened(luck, story)
            rows.append(f"| {title} | {when(found['time'])}: {why} | risk {found['before']:.0%} → {found['after']:.0%} |")
    note = "If the risk moved only a few points at one of the last two, it was already near that level, and the exact moment says little."
    return "\n".join(rows) + f"\n\n{note}"


def ledger(failure: dict, story: LifeStory) -> str:
    known = {d.name: d for d in story.decisions}
    rows = ["| When | What | Risk before → after | Decision | Luck | Costliest mistake | First mistake |", "|---|---|---|---|---|---|---|"]
    risk = failure["start"]
    for r in failure["rows"]:
        moved = f"{risk:.0%} → {risk + r['change']:.0%}"
        if r["kind"] == "luck":
            rows.append(f"| {when(r['from'])} to {when(r['to'])} | {happened(r, story)} | {moved} |  | {_points(r['change'])} |  |  |")
        else:
            d, option = known[r["name"]], r["real"].partition(".")[2]
            did = _cell(next(o.description for o in d.options if o.name == option))
            did += " (you named no alternative)" if len(r["options"]) == 1 else ""
            rows.append(f"| {when(r['time'])} | {did} | {moved} | {_cost(r)} |  | {r['costliest']:.0%} | {r['first']:.0%} |")
        risk += r["change"]
    return "\n".join(rows)


def options(failure: dict, story: LifeStory) -> str:
    known = {(d.name, o.name): o for d in story.decisions for o in d.options}
    rows = ["| When | Option | Risk if chosen, with the best choices afterwards |", "|---|---|---|"]
    for r in decisions(failure):
        for o in r["options"]:
            option = known[tuple(o["name"].split(".", 1))]
            mark = {"taken": "**taken:** ", "suggested": "(suggested here) "}.get(option.source, "")
            rows.append(f"| {when(r['time'])} | {mark}{_cell(option.description)} | {o['chance']:.0%} |")
    return "\n".join(rows)


def of_failure(result: dict, name: str) -> dict:
    return next(f for f in result["failures"] if f["failure"] == name)


def risk_figure(root: Path, k: int, failure: dict, times: list[float]) -> str:
    fig, (ax,) = _axes(height=3.8)
    mean = [p["mean"] for p in failure["risk"]]
    ax.fill_between(times, [p["low"] for p in failure["risk"]], [p["high"] for p in failure["risk"]], color=SERIES[1], alpha=0.15, lw=0)
    ax.plot(times, mean, color=SERIES[1], lw=2)
    for i, r in enumerate(decisions(failure), 1):
        at = float(np.interp(r["time"], times, mean))
        ax.plot(r["time"], at, "o", ms=7, mfc="white", mec=INK, mew=1.6, zorder=3)
        ax.annotate(str(i), (r["time"], at), xytext=(0, 9), textcoords="offset points", ha="center", color=INK)
    ax.axvline(failure["time"], color=MUTED, lw=0.8, ls=(0, (4, 3)))
    ax.set_ylim(0, 1.09)
    ax.yaxis.set_major_formatter(PercentFormatter(1))
    ax.xaxis.set_major_locator(_whole_years())
    ax.xaxis.set_major_formatter("{x:.0f}")
    ax.grid(axis="y", color=GRID)
    ax.set_title("Lowest risk of the failure that good choices could still achieve", fontsize=10, color=INK, loc="left")
    return _save(fig, root, f"risk_{k}", "Risk over time along the real life")


def branch_figure(root: Path, k: int, failure: dict, result: dict, story: LifeStory, units: dict[str, str]) -> str:
    """The lives that could have branched off at the decision that mattered most."""
    rows = decisions(failure)
    if not rows:
        return ""
    top = max(rows, key=lambda r: (r["costliest"], r["change"]))
    found = [b for b in result["branches"] if b["failure"] == failure["failure"] and b["decision"] == top["name"] and b["paths"]]
    if not found:
        return ""
    known = {(d.name, o.name): o for d in story.decisions for o in d.options}
    times, states = np.array(result["times"]), list(units)
    fig, axes = plt.subplots(len(states), len(found), figsize=(3.4 * len(found) + 0.8, 2.4 * len(states)), squeeze=False,
                             sharex=True, sharey="row", layout="constrained")  # fmt: skip
    chance = {o["name"]: o["chance"] for o in top["options"]}
    for row, state in zip(axes, states, strict=True):
        pooled = np.concatenate([np.ravel(result["real"][state]), *(np.ravel(b["paths"][state]) for b in found)])
        low, high = np.quantile(pooled, [0.01, 0.99])
        pad = 0.05 * ((high - low) or 1)
        for ax, b, colour in zip(row, found, SERIES * 2, strict=False):
            ax.spines[["top", "right", "left"]].set_visible(False)
            ax.tick_params(length=0)
            ax.plot(times[: b["from"] + 1], np.array(result["real"][state]).T[: b["from"] + 1], color=MUTED, lw=0.6, alpha=0.25)
            ax.plot(times[b["from"] :], np.array(b["paths"][state]).T, color=colour, lw=0.7, alpha=0.35)
            ax.axvline(times[b["from"]], color=INK, lw=0.8)
            ax.set_ylim(low - pad, high + pad)
            ax.xaxis.set_major_locator(_whole_years())
            ax.xaxis.set_major_formatter("{x:.0f}")
            ax.grid(axis="y", color=GRID)
        row[0].set_ylabel(f"{_label(state)}\n({units[state]})", fontsize=8)
    for ax, b in zip(axes[0], found, strict=True):
        option = known[tuple(b["option"].split(".", 1))]
        mark = "taken" if option.source == "taken" else "not taken"
        ax.set_title(f"{_label(option.name)}\n({mark}, risk {chance[b['option']]:.0%})", fontsize=9, color=INK, loc="left")
    return _save(fig, root, f"branches_{k}", "Lives that could have branched off")


def compared(failure: dict, without: dict | None, story: LifeStory) -> str:
    """The answer with and without the records. Both come from the same model."""
    known = {(d.name, o.name): o.description for d in story.decisions for o in d.options}
    before = without and next((f for f in without["failures"] if f["failure"] == failure["failure"]), None)
    if not before:
        return "From the story alone this model gives no answer: too few simulated lives fit it.\n" if without else ""
    old = {r["name"]: r for r in decisions(before)}
    rows = ["| Costliest mistake | Story alone | With the records | Cost in points, story alone | With the records |", "|---|---|---|---|---|"]
    rows.append(f"| No real mistake | {before['no_mistake']:.0%} | {failure['no_mistake']:.0%} |  |  |")
    for r in decisions(failure):
        o = old[r["name"]]
        rows.append(f"| {when(r['time'])}: {_cell(known[tuple(r['real'].split('.', 1))])} | {o['costliest']:.0%} | {r['costliest']:.0%} | "
                    f"{_cost(o)} | {_cost(r)} |")  # fmt: skip
    return "\n".join(rows) + "\n"


def records_figure(root: Path, result: dict, tied: dict[str, list[dict]], units: dict[str, str]) -> str:
    """The records, and the lives that fit, for every state that has both."""
    fig, axes = plt.subplots(len(tied), 1, figsize=(7.6, 2.5 * len(tied)), squeeze=False, sharex=True, layout="constrained")
    for ax, (state, facts) in zip(axes[:, 0], tied.items(), strict=True):
        ax.spines[["top", "right", "left"]].set_visible(False)
        ax.tick_params(length=0)
        ax.plot(result["times"], np.array(result["real"][state]).T, color=SERIES[1], lw=0.6, alpha=0.25)
        ax.plot([f["time"] for f in facts], [f["value"] for f in facts], "o", ms=3.5, color=INK)
        ax.grid(axis="y", color=GRID)
        ax.xaxis.set_major_locator(_whole_years())
        ax.xaxis.set_major_formatter("{x:.0f}")
        ax.set_title(f"{_label(state)} ({units[state]})", fontsize=9, color=INK, loc="left")
    return _save(fig, root, "records", "Your records, and simulated lives that fit them")


def lines(result: dict, failure: dict, state: str) -> list[dict]:
    """For each decision, the lives that branched off the real one there, by the option they took."""
    return [
        {b["option"]: [[float(f"{v:.4g}") for v in path] for path in b["paths"][state]]
         for b in result["branches"] if b["failure"] == failure["failure"] and b["decision"] == r["name"] and b["paths"] and b["option"] != r["real"]}
        for r in decisions(failure)
    ]  # fmt: skip


def life_map(root: Path, story: LifeStory, final, verdict: Verdict) -> bool:
    """A page that names the costliest mistake, plays the life back to it, and lets the person choose differently."""
    result, spec = final.result, final.proposal.spec
    views = {"all": result} | ({"own": final.own} if final.own else {})
    if not all("map" in f for view in views.values() for f in view["failures"]):
        return False
    known, state, failures = {d.name: d for d in story.decisions}, spec.states[0], []
    for every in result["failures"]:
        described = next(f.description for f in story.failures if f.name == every["failure"])
        shown = [
            {"name": r["name"], "time": r["time"], "options": [
                {"id": o["name"], "text": known[r["name"]].options[i].description, "taken": o["name"] == r["real"],
                 "suggested": known[r["name"]].options[i].source == "suggested"}
                for o in r["options"] for i, x in enumerate(known[r["name"]].options) if f"{r['name']}.{x.name}" == o["name"]
            ]} for r in decisions(every)
        ]  # fmt: skip
        found = {name: of_failure(view, every["failure"]) for name, view in views.items()}
        failures.append({
            "title": f"{described} ({when(every['time'])})", "what": described, "time": every["time"],
            "state": _label(state.name), "unit": state.unit, "decisions": shown,
            "views": {name: f["map"] | {
                "matters": f["matters"], "lines": lines(views[name], f, state.name),
                "spans": [[r["low"], r["high"]] for r in decisions(f)], "order": [[o["name"] for o in r["options"]] for r in decisions(f)],
            } for name, f in found.items()},
        })  # fmt: skip
    unknowns = {p.name: {"text": p.question or p.description, "unit": p.unit, "ask": p.kind != "evidence", "own": p.kind == "personal"} for p in spec.parameters}
    warn = {
        "insufficient_evidence": "No reliable answer. This page shows how far the model got. Do not take it as an answer.",
        "conditional_estimate": "This answer comes with reservations.",
    }.get(verdict.status)
    data = {
        "times": result["times"], "failures": failures, "unknowns": unknowns, "met": [[c.time, c.description] for c in story.circumstances if c.time is not None],
        "turning": TURNING, "mistake": MISTAKE, "window": WINDOW, "clear": STANDS_OUT, "also": ALSO, "warn": warn and {"text": warn, "why": verdict.reasons},
    }  # fmt: skip
    page = (Path(__file__).parent / "lifemap.html").read_text()
    (root / "lifemap.html").write_text(page.replace("/*DATA*/null", json.dumps(data).replace("<", "\\u003c")))
    return True


def write_report(root: Path, story: LifeStory, registry: EvidenceRegistry, final, verdict: Verdict, notes: list[str]) -> None:
    doc = [f"# Where it started\n\n**{STATUS[verdict.status]}**\n", *(f"- {r}" for r in verdict.reasons), ""]
    doc += [f"> {n}\n" for n in notes if n not in verdict.reasons]
    if final is None or not final.result["failures"]:
        (root / "lookback.md").write_text("\n".join(doc))
        return
    spec, result = final.proposal.spec, final.result
    if verdict.status == "insufficient_evidence":
        doc.append("What follows shows how far the model got. **Do not take it as an answer.**\n")
    if life_map(root, story, final, verdict):
        doc.append("**[Open the life map](lifemap.html)** to play your life back to that point, choose differently, and add what only you know.\n")
    tied = {}
    for f in result["facts"]:
        if f.get("record"):
            tied.setdefault(f["state"], []).append(f)
    units = {s.name: s.unit for s in spec.states[:1]}  # the author lists the state that shows the failure best first
    for k, every in enumerate(result["failures"], 1):
        shown = final.own or result
        failure = of_failure(shown, every["failure"])
        described = next(f.description for f in story.failures if f.name == failure["failure"])
        doc += [
            f"## {_cell(described)} ({when(failure['time'])})\n",
            *(["### Among the options you named\n"] if final.own else []),
            headline(failure, story) + "\n",
            answers(failure, story, result["times"]) + "\n",
            risk_figure(root, k, failure, result["times"]),
            "Circles are your decisions, in order. The band holds 90% of the versions. The dashed line is the failure.\n",
            f"### Decision or luck\n\n{ledger(failure, story)}\n",
            "The parts add up from the risk at the start to 100%. They are averages; in brackets is the range that holds 90% of the versions. The last two columns say in how many versions this was the "
            f"costliest and the first choice that cost at least {100 * MISTAKE:.0f} points. Luck below zero means that things went better "
            "than could be expected at that time.\n",
            f"### What else was open\n\n{options(failure, story)}\n",
            *([
                "### If options you did not name count as well\n",
                headline(every, story) + "\n",
                answers(every, story, result["times"]) + "\n",
                f"{ledger(every, story)}\n",
                f"{options(every, story)}\n",
            ] if final.own else []),
            *(["### What your records changed\n", compared(failure, (final.without or {}).get("own") or final.without, story)] if tied else []),
            "### The lives that could have been\n\nFrom the decision that mattered most. Grey is the life as lived until then; "
            "each coloured line is one possible life after it.\n",
            branch_figure(root, k, failure, shown | {"times": result["times"]}, story, units),
        ]
    evidence = registry.verified()
    doc.append(f"## How it was worked out\n\n{spec.approach}\n")
    doc.append(
        f"Of {result['tried']:,} versions of what is unknown, about {result['fitting']:,.0f} fit the real life. The solver and direct "
        f"simulation differ by at most {100 * result['solver_gap']:.1f} points. A choice is judged by what could be known then.\n"
    )
    if found := result.get("search"):
        doc.append(
            f"Drawn blindly, only about {found['at_first']:.0f} versions fitted, so the program searched for more in rounds, "
            + (f"twice, each time from scratch. The two searches differ by at most {100 * found['apart']:.0f} points in the shares above.\n"
               if found["apart"] is not None else "twice, each time from scratch.\n")
        )  # fmt: skip
    if tied:
        doc.append("### Your records and the lives that fit\n\nBlack dots are your records, as the model was matched to them. Each line is a simulated life.\n")
        doc.append(records_figure(root, result, tied, {s.name: s.unit for s in spec.states}))
        rows = ["| State | Columns | Figures used | Matched to within |", "|---|---|---|---|"]
        for u in spec.records:
            if fs := tied.get(u.state):
                columns = " + ".join(u.add) + "".join(f" − {c}" for c in u.subtract)
                rows.append(f"| {_label(u.state)} | {_cell(columns)} ({u.how} of each step) | {len(fs)} | {number(fs[0]['tolerance'])} |")
        doc.append("\n".join(rows) + "\n")
    if remembered := [f for f in result["facts"] if not f.get("record")]:
        doc.append("| Fact | When | Your life | 90% of simulated lives |\n|---|---|---|---|\n" + "\n".join(
            f"| {_label(f['state'])} | {when(f['time'])} | {number(f['value'])} | {number(f['low'])} to {number(f['high'])} |"
            for f in remembered) + "\n")  # fmt: skip
    if spec.left_out:
        doc.append("Decisions not modelled:\n\n" + "\n".join(f"- {_label(d)}: {why}" for d, why in spec.left_out.items()) + "\n")
    rows = ["| Number | Value or range | Basis |", "|---|---|---|"]
    for p in spec.parameters:
        a = p.distribution.args
        value = _amount(a["value"], p.unit) if p.distribution.family == "fixed" else f"{p.distribution.family} " + ", ".join(
            f"{key} {_amount(v, p.unit)}" for key, v in a.items())  # fmt: skip
        links = ", ".join(f"[{evidence[e].source.title[:50]}]({evidence[e].source.url})" for e in p.evidence_ids if e in evidence)
        rows.append(f"| {_cell(p.description)} | {value} {_cell(p.unit)} | {KINDS[p.kind]}{': ' + links if links else ''}. {_cell(p.rationale)} |")
    doc.append("### Every number in the model\n\n" + "\n".join(rows) + "\n")
    if final.critique and final.critique.issues:
        doc.append("### What the reviewer still objects to\n\n" + "\n".join(
            f"- {i.severity}: {i.problem}" for i in final.critique.issues) + "\n")  # fmt: skip
    doc.append("## Limits\n\n" + "\n".join(f"- {x}" for x in spec.limitations) + "\n- The answer is only as good as the model: it finds the "
               "costly choice inside the model, not in life itself.\n- What has no number here was not weighed.\n")  # fmt: skip
    if story.questions:
        doc.append("## What would sharpen it\n\n" + "\n".join(f"- {q.question}" for q in story.questions) + "\n")
    (root / "lookback.md").write_text("\n".join(doc))
