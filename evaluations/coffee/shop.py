"""Two coffee shops with the same events and different figures, so that another decision is the real mistake in each.

uv run --no-sync python evaluations/coffee/shop.py      # writes the stories, the monthly books and the true answers
"""

import csv
import json
import sys
from pathlib import Path

import numpy as np

from crossroads import backward

HERE = Path(__file__).parent
OUT = HERE.parents[1] / "stories" / "evaluation" / "coffee"
sys.path.insert(0, str(HERE))
import world  # noqa: E402

SHARED = {
    "cash": 20000, "sales": 17000, "share": 0.35, "wages": 5200, "rent": 2600, "other": 900, "owner": 2000,
    "evening_wages": 1700, "evening_other": 200, "repayment": 783, "counter": 3000, "cake_sales": 450,
    "drift": 0.012, "rival": 0.012, "rival_takes": 0.12,
}  # fmt: skip
SHOPS = {
    "a": {"lift": 0.10, "evening_sales": 1100},  # the evenings lose money, the renovation pays for itself
    "b": {"lift": 0.01, "evening_sales": 3900},  # the other way round
}
START, END = 2012.0, 2017.0
DECISIONS = {"renovate": (2012.5, "yes", "no"), "evenings": (2013.5, "yes", "no"), "cakes": (2015.25, "yes", "no")}


def job(shop, end=END):
    values = SHARED | SHOPS[shop]
    return {
        "model": "world.py", "times": [START + i / 12 for i in range(round((end - START) * 12) + 1)], "seed": 1, "facts": [],
        "states": {"cash": {"low": 0, "high": 80000, "points": 81}, "demand": {"low": 0.6, "high": 1.4, "points": 101},
                   **{s: {"low": 0, "high": 1, "points": 2} for s in ("renovated", "evenings", "cakes")}},
        "parameters": [{"name": n, "distribution": {"family": "fixed", "args": {"value": v}}} for n, v in values.items()],
        "decisions": [{"name": n, "time": t, "real": f"{n}.{real}", "options": [f"{n}.{real}", f"{n}.{other}"]}
                      for n, (t, real, other) in DECISIONS.items()],
        "failures": [{"name": "cash_gone", "time": end}],
    }  # fmt: skip


def lives(life, p, rng, n, choices=None, state=None, start=0):
    """Plain simulation without the solver: every state, the month of failure and the months in which a rival opened."""
    state, path, hits = state or life.begin(p, n), [], []
    end = np.full(n, 9999.0)
    path.append(state)
    for k in range(start, life.steps):
        name = life.decisions[k]["name"] if k in life.decisions else None
        choice = (choices or {}).get(name) or life.real(k)
        luck = life.sample(k, p, rng, n)
        hits.append(luck["rival"] > 0.5)
        state = life.move(k, state, choice, luck, p)
        path.append(state)
        end = np.where((state["cash"] <= 0) & (end > 9000), life.times[k + 1], end)
    return path, end, np.array(hits)


def pick(shop):
    """One life by a rule set beforehand: the first with a single rival, in spring 2014, whose cash ran out during 2016."""
    life = backward.Life(job(shop), HERE)
    p = life.versions([1], 1)[0]
    path, end, hits = lives(life, p, np.random.default_rng(2012), 5000)
    month = hits.argmax(0)
    fits = (hits.sum(0) == 1) & (life.times[month] >= 2014.2) & (life.times[month] < 2014.45) & (end >= 2016.2) & (end < 2016.9)
    i = int(np.flatnonzero(fits)[0])
    return p, [{s: v[i : i + 1] for s, v in moment.items()} for moment in path], float(end[i]), float(life.times[month[i]])


def truth(shop, p, path, failed):
    """The ledger of exactly this life under the true figures, by the solver and by plain simulation."""
    life = backward.Life(job(shop, round((failed + backward.WINDOW) * 12) / 12), HERE)
    solved = life.solve(p, "cash_gone")
    risk = [1.0 if life.times[k] >= failed - 1e-6 else float(life.look(solved[k], path[k])[0]) for k in range(life.steps + 1)]
    rows, names = [], list(DECISIONS)
    for k, d in life.decisions.items():
        chance = [float(life.ahead(k, path[k], o, p, solved[k + 1], "cash_gone")[0]) for o in d["options"]]
        later, plain = names[names.index(d["name"]) + 1 :], []
        for option in d["options"]:
            tried = []
            for mix in range(2 ** len(later)):  # every fixed plan for the later choices
                plan = {d["name"]: option} | {n: f"{n}.{DECISIONS[n][1 + (mix >> j & 1)]}" for j, n in enumerate(later)}
                here = {s: np.repeat(v, 20000) for s, v in path[k].items()}
                _, end, _ = lives(life, p, np.random.default_rng(7), 20000, plan, here, k)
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


def books(p, path, failed):
    rows = []
    for k, state in enumerate(path[:-1]):
        t = START + k / 12
        if t >= failed - 1e-6:
            break
        now = {s: v.copy() for s, v in state.items()}
        for name, flag in (("renovate", "renovated"), ("evenings", "evenings"), ("cakes", "cakes")):
            if abs(DECISIONS[name][0] - t) < 0.01:
                now[flag] = np.ones(1)
        day, evening, costs = world.month(now, p)
        cakes = p["cake_sales"] * state["demand"] * now["cakes"]
        counter = p["counter"] if abs(DECISIONS["cakes"][0] - t) < 0.01 else 0
        rows.append({"year": int(t + 1e-6), "month": round((t % 1) * 12) % 12 + 1, "sales_day": day[0] - cakes[0], "sales_cakes": cakes[0],
                     "sales_evening": evening[0], **{f"cost_{n}": np.ravel(c)[0] for n, c in costs.items()}, "cost_counter": counter,
                     "cash_end": path[k + 1]["cash"][0]})  # fmt: skip
    return [{n: round(float(v), 2) if n not in ("year", "month") else v for n, v in r.items()} for r in rows]


def tell(rows, p, rival):
    """What the owner would remember, in round figures from the books, without saying what mattered."""

    def mean(key, low, high):
        return np.mean([r[key] for r in rows if low - 1e-6 <= r["year"] + (r["month"] - 1) / 12 < high - 1e-6])

    def cash(year):
        return f"{round(next(r['cash_end'] for r in rows if (r['year'], r['month']) == (year, 12)), -3):,.0f}"

    def about(x):
        return f"{round(x, -2):,.0f}"

    opened = rival + 1 / 12
    return f"""I have run a small coffee shop in a town since 2010. At the beginning of 2012 it had {p["cash"]:,.0f} euros in the bank. We sold for about {about(mean("sales_day", 2012, 2012.5))} euros a month. Coffee, milk and other ingredients took {p["share"]:.0%} of sales. Each month I paid {p["wages"]:,.0f} in wages, {p["rent"]:,.0f} in rent and {p["other"]:,.0f} for everything else, and I took {p["owner"]:,.0f} for myself.
In the middle of 2012 I borrowed 40,000 euros and renovated the shop. All of the loan went into the work. I paid back {p["repayment"]:,.0f} a month for five years. I could have left the shop as it was. In the year after that we sold for about {about(mean("sales_day", 2012.5, 2013.5))} a month.
In the middle of 2013 I began to open in the evenings too. That took {p["evening_wages"]:,.0f} a month in extra wages and {p["evening_other"]:,.0f} for light and heating. I could have kept closing at five. In the first year the evenings sold for about {about(mean("sales_evening", 2013.5, 2014.5))} a month, on top of the daytime sales. At the end of 2013 there were {cash(2013)} euros in the bank.
In spring 2014 a chain opened a coffee shop across the street. Our daytime sales were about {about(mean("sales_day", rival - 0.5, opened))} a month in the half year before and about {about(mean("sales_day", opened, opened + 0.5))} in the half year after. At the end of 2014 there were {cash(2014)} euros in the bank.
In spring 2015 I bought a glass counter for {p["counter"]:,.0f} euros and began to sell cakes. I could have done without it. The cakes sold for about {about(mean("sales_cakes", 2015.25, 2016))} a month. At the end of 2015 there were {cash(2015)} euros in the bank.
In 2016 the money ran out and I had to close the shop. That is the failure.
"""  # noqa: E501


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for shop in sys.argv[1:] or SHOPS:
        p, path, failed, rival = pick(shop)
        rows = books(p, path, failed)
        with (OUT / f"books-{shop}.csv").open("w", newline="") as handle:
            writer = csv.DictWriter(handle, rows[0])
            writer.writeheader()
            writer.writerows(rows)
        (HERE.parent / "texts" / f"coffee-{shop}.txt").write_text(tell(rows, p, rival))
        answer = truth(shop, p, path, failed)
        (OUT / f"truth-{shop}.json").write_text(json.dumps(answer, indent=1))
        print(shop, f"failed {failed:.2f}, rival {rival:.2f}, start {answer['start']:.0%}, costliest {answer['costliest']}, passed {answer['passed']}")
        for r in answer["rows"]:
            print("  ", r["name"], f"{r['change']:+.0%}", {o: (round(c, 3), round(r["without_solver"][o], 3)) for o, c in r["chance"].items()})
