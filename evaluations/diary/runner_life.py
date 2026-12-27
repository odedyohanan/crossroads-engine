"""Two runners with the same events and different figures, so that another decision is the real mistake in each.

uv run --no-sync python evaluations/diary/runner_life.py      # writes the stories, the diaries and the true answers
"""

import csv
import json
import sys
from datetime import date, timedelta
from pathlib import Path

import numpy as np

from crossroads import backward

HERE = Path(__file__).parent
OUT = HERE.parents[1] / "stories" / "evaluation" / "diary"
START, END, WEEK = 2018.0, 2020.5, 7 / 365.25
SHARED = {"base": 0.55, "pace": 0.12, "form": 0.022, "sprain": 0.008, "sprain_load": 1.15, "km": 40, "club_km": 58}
RUNNERS = {
    "a": {"club_load": 1.0, "shoe_load": 1.0},  # the longer weeks wear the shin down, the shoes do nothing
    "b": {"club_load": 0.69, "shoe_load": 1.45},  # the club's soft paths make up for the distance, the shoes wear it down
}
DECISIONS = {"club": (2018.25, "yes", "no"), "shoes": (2018.75, "yes", "no"), "gymnastics": (2019.25, "stop", "go_on")}


def job(who, end=END):
    values = SHARED | RUNNERS[who]
    return {
        "model": "world.py", "times": [START + i * WEEK for i in range(round((end - START) / WEEK) + 1)], "seed": 1, "facts": [],
        "states": {"wear": {"low": 0.2, "high": 1.0, "points": 161}, "strain": {"low": -0.7, "high": 0.7, "points": 57},
                   **{s: {"low": 0, "high": 1, "points": 2} for s in ("club", "shoes", "sprained")}},
        "parameters": [{"name": n, "distribution": {"family": "fixed", "args": {"value": v}}} for n, v in values.items()],
        "decisions": [{"name": n, "time": t, "real": f"{n}.{real}", "options": [f"{n}.{real}", f"{n}.{other}"]}
                      for n, (t, real, other) in DECISIONS.items()],
        "failures": [{"name": "fracture", "time": end}],
    }  # fmt: skip


def lives(life, p, rng, n, choices=None, state=None, start=0):
    """Plain simulation without the solver: every state, the time of failure and the weeks with a sprain."""
    state, hits = state or life.begin(p, n), []
    path, end = [state], np.full(n, 9999.0)
    for k in range(start, life.steps):
        name = life.decisions[k]["name"] if k in life.decisions else None
        luck = life.sample(k, p, rng, n)
        hits.append(luck["sprain"] > 0.5)
        state = life.move(k, state, (choices or {}).get(name) or life.real(k), luck, p)
        path.append(state)
        end = np.where((state["wear"] >= 1) & (end > 9000), life.times[k + 1], end)
    return path, end, np.array(hits)


def pick(who):
    """One life by a rule set beforehand: the first with a single sprain, in spring 2019, and the fracture late in 2019."""
    life = backward.Life(job(who), HERE)
    p = life.versions([1], 1)[0]
    path, end, hits = lives(life, p, np.random.default_rng(2018), 20000)
    before = hits & (life.times[:-1, None] < end)
    week = before.argmax(0)
    fits = (before.sum(0) == 1) & (life.times[week] >= 2019.2) & (life.times[week] < 2019.5) & (end >= 2019.7) & (end < 2020.0)
    i = int(np.flatnonzero(fits)[0])
    return p, [{s: v[i : i + 1] for s, v in moment.items()} for moment in path], float(end[i]), float(life.times[week[i]])


def truth(who, p, path, failed):
    """The ledger of exactly this life under the true figures, by the solver and by plain simulation."""
    life = backward.Life(job(who, failed + backward.WINDOW), HERE)
    solved = life.solve(p, "fracture")
    risk = [1.0 if life.times[k] >= failed - 1e-6 else float(life.look(solved[k], path[k])[0]) for k in range(life.steps + 1)]
    rows, names = [], list(DECISIONS)
    for k, d in life.decisions.items():
        chance = [float(life.ahead(k, path[k], o, p, solved[k + 1], "fracture")[0]) for o in d["options"]]
        later, plain = names[names.index(d["name"]) + 1 :], []
        for option in d["options"]:
            tried = []
            for mix in range(2 ** len(later)):  # every fixed plan for the later choices
                plan = {d["name"]: option} | {n: f"{n}.{DECISIONS[n][1 + (mix >> j & 1)]}" for j, n in enumerate(later)}
                _, end, _ = lives(life, p, np.random.default_rng(7), 20000, plan, {s: np.repeat(v, 20000) for s, v in path[k].items()}, k)
                tried.append(float((end < 9000).mean()))
            plain.append(min(tried))
        rows.append({"kind": "decision", "name": d["name"], "time": float(life.times[k]), "before": min(chance), "change": chance[0] - min(chance),
                     "chance": dict(zip(d["options"], chance, strict=True)), "without_solver": dict(zip(d["options"], plain, strict=True))})  # fmt: skip
        risk[k] = min(chance)
    ledger = {"time": failed, "rows": rows, "risk": [{"mean": r} for r in risk]}
    passed = {str(level): backward.passed(ledger, life.times.tolist(), level) for level in (backward.TURNING, backward.NO_RETURN)}
    costliest = max(rows, key=lambda r: r["change"])
    first = next((r for r in rows if r["change"] >= backward.MISTAKE), None)
    return {"costliest": costliest["name"], "first": first and first["name"], "passed": passed, "start": risk[0], "rows": rows,
            "times": life.times.tolist(), "risk": risk}  # fmt: skip


def diary(p, path, failed):
    """One line a week: kilometres, pain from 0 to 10 as felt that week, and two things that have nothing to do with it."""
    rng, rows = np.random.default_rng(99), []
    for k, state in enumerate(path[1:]):
        t = START + k * WEEK
        if t + WEEK > failed + 1e-6:
            break
        if rng.random() < 0.06:  # forgotten, or on holiday
            continue
        usual = p["club_km"] if state["club"][0] > 0.5 else p["km"]
        pain = np.clip(10 * (state["wear"][0] - 0.4) / 0.85 + rng.normal(0, 0.7), 0, 10)
        rows.append({"week": (date(2018, 1, 1) + timedelta(weeks=k)).isoformat(), "km": round(usual * float(rng.normal(1, 0.08)), 1),
                     "shin_pain": int(round(pain)), "sleep_hours": round(float(rng.normal(7.1, 0.4)), 1),
                     "morning_pulse": int(round(rng.normal(52, 2)))})  # fmt: skip
    return rows


def tell(rows):
    """What the runner would remember, in round figures from the diary, without saying what mattered."""

    def mean(key, low, high):
        found = [r[key] for r in rows if low <= START + (date.fromisoformat(r["week"]) - date(2018, 1, 1)).days / 365.25 < high]
        return round(float(np.mean(found)))

    def km(low, high):
        return 5 * round(mean("km", low, high) / 5)

    return f"""I have been running since I was a student, and I kept a training diary. At the beginning of 2018 I ran about {km(2018, 2018.25)} kilometres a week, mostly on roads. My left shin hurt a little now and then, about {mean("shin_pain", 2018, 2018.25)} on a scale from 0 to 10.
In spring 2018 I joined a running club. With the club I ran about {km(2018.3, 2018.75)} kilometres a week, a good part of it on forest paths. I could have gone on by myself as before.
In autumn 2018 I changed to thin, flat shoes, which many in the club wore, and I wore them for every run after that. I could have kept my old cushioned shoes. At the end of 2018 the shin was at about {mean("shin_pain", 2018.85, 2019.05)} out of 10.
In spring 2019 I gave up the weekly gymnastics class because I had no time. I could have kept going. A little later I sprained my right ankle on a kerb. It healed, but I never ran quite evenly after that. In the summer of 2019 the pain in the shin was about {mean("shin_pain", 2019.45, 2019.7)}.
At the end of 2019 the shin bone broke, a stress fracture, and I have not been able to run since. That is the failure.
"""  # noqa: E501


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for who in sys.argv[1:] or RUNNERS:
        p, path, failed, sprain = pick(who)
        rows = diary(p, path, failed)
        with (OUT / f"diary-{who}.csv").open("w", newline="") as handle:
            writer = csv.DictWriter(handle, rows[0])
            writer.writeheader()
            writer.writerows(rows)
        (HERE.parent / "texts" / f"diary-{who}.txt").write_text(tell(rows))
        answer = truth(who, p, path, failed)
        (OUT / f"truth-{who}.json").write_text(json.dumps(answer, indent=1))
        print(who, f"failed {failed:.2f}, sprain {sprain:.2f}, start {answer['start']:.0%}, costliest {answer['costliest']}, passed {answer['passed']}")
        for r in answer["rows"]:
            print("  ", r["name"], f"{r['change']:+.0%}", {o: (round(c, 3), round(r["without_solver"][o], 3)) for o, c in r["chance"].items()})
