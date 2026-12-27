"""Backward reachability on small invented lives. Checked against exact answers."""

import base64
import json
from functools import cache

import numpy as np
import pytest
from scipy import stats

from crossroads import backward

# Strikes pile up; three are a failure. Every step may bring one, and a second source counts only after a careless choice.
STRIKES = """
import numpy as np
def start(p, data):
    return {"strikes": 0, "careless": 0}
def luck(t, p, data):
    return {"bad": ("event", p["bad"]), "extra": ("event", p["extra"])}
def step(t, dt, state, choice, luck, p, data):
    careless = np.where(choice == "careless", 1, np.where(choice == "careful", 0, state["careless"]))
    return {"strikes": np.minimum(state["strikes"] + luck["bad"] + luck["extra"] * careless, 3), "careless": careless}
def failed(state, p):
    return {"out": state["strikes"] > 2.5, "warned": state["strikes"] > 0.5}
"""
BAD, EXTRA = 0.2, 0.4


def fixed(name, value):
    return {"name": name, "distribution": {"family": "fixed", "args": {"value": value}}}


def strikes(tmp_path, facts=(), **kw):
    (tmp_path / "model.py").write_text(STRIKES)
    choice = {"options": ["careful", "careless"], "real": "careless"}
    return {
        "model": "model.py", "times": [0, 1, 2, 3, 4], "seed": 1, "parameters": [fixed("bad", BAD), fixed("extra", EXTRA)],
        "states": {"strikes": {"low": 0, "high": 3, "points": 4}, "careless": {"low": 0, "high": 1, "points": 2}},
        "decisions": [{"name": "first", "time": 0, **choice}, {"name": "second", "time": 2, **choice}],
        "failures": [{"name": "out", "time": 4}], "facts": list(facts), "versions": 40, "lives": 1000,
    } | kw  # fmt: skip


@cache
def best(t, n, careless):
    """The lowest chance of three strikes by time 4, worked out by hand-style recursion."""
    if n >= 3:
        return 1.0
    if t == 4:
        return 0.0
    if t in (0, 2):
        return min(after(t, n, 0), after(t, n, 1))
    return after(t, n, careless)


def after(t, n, careless):
    extra = EXTRA * careless
    return sum(
        (BAD if a else 1 - BAD) * (extra if b else 1 - extra) * best(t + 1, min(n + a + b, 3), careless)
        for a in (0, 1) for b in (0, 1)
    )  # fmt: skip


def at(state, time, value):
    return {"state": state, "time": time, "value": value, "tolerance": 0.05}


def test_the_ledger_matches_the_exact_answer(tmp_path):
    seen = [1, 2, 2, 3]  # strikes at times 1 to 4
    r = backward.run(strikes(tmp_path, [at("strikes", t, v) for t, v in enumerate(seen, 1)]), tmp_path)
    f = r["failures"][0]
    assert r["problem"] is None and abs(f["start"] - best(0, 0, 0)) < 1e-9
    first, luck, second, rest = f["rows"]
    # before the first decision nothing has passed, so there is no row of luck in front of it
    assert [x["kind"] for x in f["rows"]] == ["decision", "luck", "decision", "luck"]
    assert abs(first["change"] - (after(0, 0, 1) - after(0, 0, 0))) < 1e-9
    assert abs(luck["change"] - (best(2, 2, 1) - after(0, 0, 1))) < 1e-9
    assert abs(second["change"] - (after(2, 2, 1) - after(2, 2, 0))) < 1e-9
    assert abs(rest["change"] - (1 - after(2, 2, 1))) < 1e-9
    assert abs(f["start"] + sum(x["change"] for x in f["rows"]) - 1) < 1e-9
    assert second["costliest"] == 1 and first["first"] == 1 and f["no_mistake"] == 0
    assert first["blamed"] is None and abs(second["blamed"] - second["change"]) < 1e-9  # never and always the costliest
    assert r["solver_gap"] < 0.05  # direct simulation of every option agrees


def test_pure_bad_luck_is_a_possible_answer(tmp_path):
    j = strikes(tmp_path, [at("strikes", 1, 1), at("strikes", 2, 2), at("strikes", 3, 3)])
    for d in j["decisions"]:
        d["real"] = "careful"
    f = backward.run(j, tmp_path)["failures"][0]
    assert f["no_mistake"] == 1 and all(x["costliest"] == 0 for x in f["rows"] if x["kind"] == "decision")


def test_each_failure_is_traced_on_its_own(tmp_path):
    """The later decision cannot have caused the earlier failure."""
    j = strikes(tmp_path, [at("strikes", 1, 1)], failures=[{"name": "warned", "time": 1}, {"name": "out", "time": 4}])
    warned, out = backward.run(j, tmp_path)["failures"]
    assert [x["name"] for x in warned["rows"] if x["kind"] == "decision"] == ["first"]
    assert [x["name"] for x in out["rows"] if x["kind"] == "decision"] == ["first", "second"]
    for f in (warned, out):
        assert abs(f["start"] + sum(x["change"] for x in f["rows"]) - 1) < 1e-9


# Money moves by a normal amount; below zero is the failure. How dear the dear choice is, is not known.
MONEY = """
def start(p, data):
    return {"money": 4}
def luck(t, p, data):
    return {"noise": ("normal", 0, 1)}
def step(t, dt, state, choice, luck, p, data):
    return {"money": state["money"] - (p["dear"] if choice == "dear" else 0) + luck["noise"] * dt ** 0.5}
def failed(state, p):
    return {"broke": state["money"] < 0}
"""


def money(tmp_path, dear, **kw):
    (tmp_path / "model.py").write_text(MONEY)
    return {
        "model": "model.py", "times": [0, 1], "seed": 1, "parameters": [{"name": "dear", "distribution": dear}],
        "states": {"money": {"low": -4, "high": 8, "points": 121}}, "facts": [],
        "decisions": [{"name": "buy", "time": 0, "options": ["cheap", "dear"], "real": "dear"}],
        "failures": [{"name": "broke", "time": 1}], "versions": 400, "lives": 400,
    } | kw  # fmt: skip


def test_normal_luck_and_unknowns(tmp_path):
    r = backward.run(money(tmp_path, {"family": "uniform", "args": {"low": 1, "high": 6}}), tmp_path)
    row = r["failures"][0]["rows"][0]
    # Failing makes a high price likelier: weight each price by the chance it gives of failing
    price = np.linspace(1, 6, 2001)
    fails = stats.norm.cdf(price - 4)
    exact = np.average(fails, weights=fails) - stats.norm.cdf(-4)
    assert r["problem"] is None and abs(row["change"] - exact) < 0.03
    assert abs(row["mistake"] - np.average(fails >= 0.05, weights=fails)) < 0.04
    assert r["solver_gap"] < 0.03


def test_the_chance_near_a_sharp_limit(tmp_path):
    r = backward.run(money(tmp_path, {"family": "fixed", "args": {"value": 3.5}}), tmp_path)
    dear = r["failures"][0]["rows"][0]["options"][1]
    assert abs(dear["chance"] - stats.norm.cdf(-0.5)) < 0.02 and abs(dear["simulated"] - stats.norm.cdf(-0.5)) < 0.03


def test_the_point_of_no_return(tmp_path):
    """Two strikes and careless until the end: with a sure strike ahead nothing helps any more."""
    sure = [fixed("bad", 0.95), fixed("extra", EXTRA)]
    r = backward.run(strikes(tmp_path, [at("strikes", 1, 1), at("strikes", 2, 2), at("strikes", 3, 3)], parameters=sure), tmp_path)
    assert backward.passed(r["failures"][0], r["times"], backward.NO_RETURN)["time"] <= 2


def test_when_the_risk_passes_a_level_for_good():
    choice = {"kind": "decision", "name": "b", "time": 2, "before": 0.45, "change": 0.35}
    f = {"time": 5, "rows": [choice], "risk": [{"mean": m} for m in (0.2, 0.6, 0.45, 0.85, 0.95, 1.0)]}
    times = [0, 1, 2, 3, 4, 5]
    # Above 50% at time 1 too, but it came back; the choice at time 2 made it last
    assert backward.passed(f, times, 0.5) == {"time": 2, "decision": "b", "before": 0.45, "after": 0.8}
    assert backward.passed(f, times, 0.9) == {"time": 4, "decision": None, "before": 0.85, "after": 0.95}
    assert backward.passed(f, times, 0.97) is None  # the failure itself
    assert backward.passed(f, times, 0.1)["before"] is None  # from the start
    # Lives like this one may fail a little earlier, which must not look like a warning
    assert backward.passed(f | {"time": 4.4}, times, 0.9) is None


def test_a_life_the_model_never_produces_is_refused(tmp_path):
    r = backward.run(money(tmp_path, {"family": "uniform", "args": {"low": 1, "high": 6}}, facts=[at("money", 1, 90)]), tmp_path)
    assert "are needed" in r["problem"] and r["failures"] == []


def test_a_bad_grid_is_noticed(tmp_path):
    coarse = {"money": {"low": 3, "high": 8, "points": 3}}
    j = money(tmp_path, {"family": "fixed", "args": {"value": 1}}, states=coarse, times=[0, 1, 2, 3], versions=40)
    j["failures"][0]["time"] = 3
    assert "too coarse or too narrow" in backward.run(j, tmp_path)["problem"]


@pytest.mark.parametrize(
    "change, message",
    [
        ({"facts": [at("speed", 1, 1)]}, "not a state"),
        ({"facts": [at("money", 5, 1)]}, "outside the simulated time"),
        ({"decisions": [{"name": "buy", "time": 1, "options": ["a", "b"], "real": "a"}]}, "at the very end"),
        ({"decisions": [{"name": "buy", "time": 0, "options": ["a", "b"], "real": "c"}]}, "does not list the real option"),
        ({"states": {"money": {"low": 0, "high": 1, "points": 5_000_000}}}, "grid has more than"),
        ({"states": {"money": {"low": 0, "high": 1, "points": 2_000_000}}}, "combinations of luck"),
        ({"failures": [{"name": "sad", "time": 1}]}, "says nothing about sad"),
    ],
)
def test_jobs_that_make_no_sense_are_refused(tmp_path, change, message):
    with pytest.raises(ValueError, match=message):
        backward.run(money(tmp_path, {"family": "fixed", "args": {"value": 1}}, **change), tmp_path)


# Prices are data; a fall of the price in year 1 is luck that the data recorded afterwards.
RECORDED = """
import numpy as np
def start(p, data):
    return {"money": float(len(data["prices"]["year"]))}
def luck(t, p, data):
    return {"fall": ("event", 0.1)}
def step(t, dt, state, choice, luck, p, data):
    known = len(data["prices"]["year"])
    return {"money": np.where(luck["fall"] > 0, -1.0, state["money"] * 0 + known)}
def failed(state, p):
    return {"broke": state["money"] < 0}
def seen(t, dt, p, data):
    fell = data["prices"]["price"][data["prices"]["year"] == t + 1]
    return {"fall": float(fell[0] < 50)} if len(fell) else {}
"""


def test_nothing_later_is_known_but_history_happens(tmp_path):
    j = money(tmp_path, {"family": "fixed", "args": {"value": 1}}, times=[0, 1, 2, 3], versions=40)
    (tmp_path / "model.py").write_text(RECORDED)
    (tmp_path / "prices.csv").write_text("year,price\n0,100\n1,100\n2,40\n3,100\n")
    j |= {"data": {"prices": "prices.csv"}, "time_columns": {"prices": "year"}, "decisions": []}
    j["failures"][0]["time"] = 2
    r = backward.run(j, tmp_path)
    f = r["failures"][0]
    assert r["problem"] is None and abs(f["start"] - (1 - 0.9**3)) < 1e-9  # the solver does not expect the fall
    assert abs(f["risk"][1]["mean"] - (1 - 0.9**2)) < 1e-9 and f["risk"][2]["mean"] == 1  # the real life meets it in year 2
    assert {life[0] for life in r["real"]["money"]} == {1} and {life[1] for life in r["real"]["money"]} == {1}  # rows dated by then
    assert f["no_mistake"] == 1


def test_it_runs_from_files_and_repeats_exactly(tmp_path):
    (tmp_path / "job.json").write_text(json.dumps(money(tmp_path, {"family": "uniform", "args": {"low": 1, "high": 6}})))
    for name in ("a.json", "b.json"):
        backward.main(str(tmp_path / "job.json"), str(tmp_path / name))
    assert (tmp_path / "a.json").read_bytes() == (tmp_path / "b.json").read_bytes()


def test_two_normal_sources_share_few_points():
    z = backward.spots(2)
    assert len(z) == 55 and np.allclose(z.mean(0), 0) and np.allclose(z.std(0), 1) and abs((z[:, 0] * z[:, 1]).mean()) < 1e-9
    # The chance that a mix of both lies under a limit, against the exact one
    for limit in (-1.0, 0.3, 1.2):
        assert abs((0.6 * z[:, 0] + 0.8 * z[:, 1] < limit).mean() - stats.norm.cdf(limit)) < 0.05
    assert backward.spots(0).shape == (1, 0) and backward.spots(3).shape == (125, 3)


def test_the_map_shows_every_route(tmp_path):
    f = backward.run(strikes(tmp_path, map=True), tmp_path)["failures"][0]
    chart = f["map"]
    assert chart["routes"][0] == ["careless", "careless"] and len(chart["routes"]) == 4
    share = dict(zip(map(tuple, chart["routes"]), chart["share"][0], strict=True))
    never = 1 - stats.binom.cdf(2, 4, BAD)
    assert abs(share["careful", "careful"] - never) < 0.1 and share["careless", "careless"] > share["careful", "careful"] + 0.15
    risk = np.frombuffer(base64.b64decode(chart["risk"]), np.uint8).reshape(4, 5, backward.LEVELS) / 255
    assert abs(risk[0, 0, 0] - best(0, 0, 0)) < 0.01 and (risk[:, :, -1] == 1).all()  # no strikes at the start; three are the end


def test_options_that_do_not_count_are_left_out(tmp_path):
    job = strikes(tmp_path, suggested=["careful"])
    r = backward.run(job, tmp_path)
    assert r["failures"][0]["rows"][0]["change"] > 0.05
    own = r["own"]["failures"][0]
    assert own["no_mistake"] == 1 and all(len(x["options"]) == 1 for x in own["rows"] if x["kind"] == "decision")
    assert own["start"] > r["failures"][0]["start"]


def test_only_what_moves_the_verdict_matters():
    rng = np.random.default_rng(1)
    known, weight = rng.random((120, 10)), np.ones(120)
    guilty = (known[:, 3] > 0.5) * 0.8 + 0.1
    names = [f"u{i}" for i in range(10)]
    found = backward.matters(names, known, np.stack([guilty, 1 - guilty], axis=1), weight, rng)
    assert [f["parameter"] for f in found] == ["u3"] and abs(found[0]["change"]) > 0.7
    noise = rng.random(120)
    assert not backward.matters(names, known, np.stack([noise, 1 - noise], axis=1), weight, rng)


# The table the idea was explained with. Nothing in it says what the life is about: two choices, one blow, one end.
TABLE = """
import numpy as np
def start(p, data):
    return {"first": 0, "blow": 0, "second": 0, "over": 0}
def luck(t, p, data):
    return {"blow": ("event", p["blow"] if t < 2020 else 0), **{n: ("event", p[n] if t >= 2021 else 0) for n in ENDS}}
def step(t, dt, state, choice, luck, p, data):
    first = np.where(choice == "yes", 1, state["first"])
    second = np.where(choice == "carry_on", 1, state["second"])
    blow = np.maximum(state["blow"], luck["blow"])
    end = np.select([first * blow * second > 0.5, first * blow > 0.5, first > 0.5, blow > 0.5],
                    [luck["all"], luck["first_blow"], luck["first_only"], luck["blow_only"]], luck["neither"])
    return {"first": first, "blow": blow, "second": second, "over": np.maximum(state["over"], end)}
def failed(state, p):
    return {"end": state["over"] > 0.5}
ENDS = ["all", "first_blow", "first_only", "blow_only", "neither"]
"""


def test_the_table_the_idea_was_explained_with(tmp_path):
    (tmp_path / "model.py").write_text(TABLE)
    chances = {"blow": 0.3, "all": 0.8, "first_blow": 0.45, "first_only": (0.27 - 0.3 * 0.45) / 0.7, "blow_only": 0.29, "neither": 0.09}
    job = {
        "model": "model.py", "times": [2019, 2020, 2021, 2022], "seed": 1, "parameters": [fixed(n, v) for n, v in chances.items()],
        "states": {s: {"low": 0, "high": 1, "points": 2} for s in ("first", "blow", "second", "over")},
        "decisions": [{"name": "a", "time": 2019, "options": ["yes", "no"], "real": "yes"},
                      {"name": "b", "time": 2021, "options": ["carry_on", "stop"], "real": "carry_on"}],
        "failures": [{"name": "end", "time": 2022}], "facts": [at("blow", 2020, 1)], "versions": 40, "lives": 400,
    }  # fmt: skip
    f = backward.run(job, tmp_path)["failures"][0]
    assert abs(f["start"] - 0.15) < 1e-9
    assert [(r["kind"], round(100 * r["change"], 6)) for r in f["rows"]] == [("decision", 12), ("luck", 18), ("decision", 35), ("luck", 20)]
    a, b = (r for r in f["rows"] if r["kind"] == "decision")
    assert a["first"] == 1 and b["costliest"] == 1
    assert backward.passed(f, job["times"], backward.TURNING)["decision"] == "b"  # 45% to 80%
    assert backward.passed(f, job["times"], backward.NO_RETURN) is None  # only the end itself
    # The zone on the map is the one this life was in: it had met the blow, which most lives that start over do not
    job |= {"states": dict(reversed(job["states"].items())), "map": True}
    chart = backward.run(job, tmp_path)["failures"][0]["map"]
    near = np.frombuffer(base64.b64decode(chart["near"]), np.uint8).reshape(-1, 4, backward.LEVELS) / 255
    assert np.allclose(near[:, :3, 0], [0.15, 0.45, 0.45], atol=0.003) and (near[:, :, -1] == 1).all()
    over = np.frombuffer(base64.b64decode(chart["risk"]), np.uint8).reshape(len(near), 4, 4, backward.LEVELS)[:, 0, 1, 0] / 255
    assert over.mean() < 0.4
    beyond = np.frombuffer(base64.b64decode(chart["beyond"][1]["stop"]), np.uint8).reshape(2, backward.LEVELS) / 255
    assert abs(beyond[0, 0] - 0.45) < 0.003 and set(chart["beyond"][0]) == {"no"}


def test_values_between_grid_points_match_scipy():
    from types import SimpleNamespace

    from scipy.ndimage import map_coordinates

    rng = np.random.default_rng(0)
    axes = [np.linspace(-1, 48, 50), np.linspace(-1, 1, 21), np.linspace(0, 1, 2), np.linspace(0, 7, 8)]
    values = rng.random([len(a) for a in axes])
    life = SimpleNamespace(states=list("abcd"), axes=axes)
    loose = [rng.uniform(a[0] - 1, a[-1] + 1, 500) for a in axes]  # some lie outside the grid
    exact = [rng.choice(a, 500) for a in axes]
    for state in (loose, exact, loose[:2] + exact[2:], exact[:2] + loose[2:]):
        where = [(np.clip(s, a[0], a[-1]) - a[0]) / (a[1] - a[0]) for s, a in zip(state, axes, strict=True)]
        expected = map_coordinates(values, where, order=1, mode="nearest")
        assert np.allclose(backward.Life.look(life, values, dict(zip("abcd", state, strict=True))), expected, rtol=0, atol=1e-12)


def test_history_is_read_again_only_when_it_could_differ(tmp_path):
    life = backward.Life(money(tmp_path, {"family": "fixed", "args": {"value": 3}}), tmp_path)
    calls = []

    def seen(t, dt, p, data):
        calls.append(dict(p) if p["whole"] else None)
        return {"income": p["b"] if p["a"] > 0 else 0.0}

    life.model.seen = seen
    p = {"a": 1.0, "b": 2.0, "c": 3.0, "whole": 0}
    assert life.history(0, 0, 1, p) == life.history(0, 0, 1, p | {"c": 9.0}) == {"income": 2.0} and len(calls) == 1  # c is never read
    assert life.history(0, 0, 1, p | {"b": 5.0}) == {"income": 5.0} and len(calls) == 2
    assert life.history(0, 0, 1, p | {"a": -1.0, "b": 7.0}) == {"income": 0.0} and len(calls) == 3
    assert life.history(1, 1, 1, p) == {"income": 2.0} and len(calls) == 4  # another moment
    life.history(0, 0, 1, p | {"whole": 1})
    life.history(0, 0, 1, p | {"whole": 1, "c": 9.0})
    assert len(calls) == 6  # dict(p) looks at everything


def test_few_lives_get_the_same_risk_as_one_call_for_each_piece_of_luck(tmp_path, monkeypatch):
    life = backward.Life(money(tmp_path, {"family": "uniform", "args": {"low": 1, "high": 6}}), tmp_path)
    p, rng = life.versions([1], 1)[0], np.random.default_rng(0)
    after = rng.random([len(a) for a in life.axes])
    state = {s: rng.uniform(a[0], a[-1], 7) for s, a in zip(life.states, life.axes, strict=True)}
    failure, option = next(iter(life.failures)), (life.decisions[0]["options"][0] if 0 in life.decisions else None)
    together = life.ahead(0, state, option, p, after, failure)
    monkeypatch.setattr(backward, "TOGETHER", 1)
    assert (life.ahead(0, state, option, p, after, failure) == together).all()


# Straight-line motion with a random walk on top, seen many times: everything about it has an exact answer.
WALK = """
def start(p, data):
    return {"money": p["first"], "owned": 0}
def luck(t, p, data):
    return {"noise": ("normal", 0, p["sd"])}
def step(t, dt, state, choice, luck, p, data):
    owned = state["owned"] * 0 + 1 if choice == "buy.dear" else state["owned"]
    return {"money": state["money"] + p["drift"] - p["price"] * owned + luck["noise"], "owned": owned}
def failed(state, p):
    return {"broke": state["money"] < 0}
"""


def walk(tmp_path, rho=0.0, **kw):
    (tmp_path / "model.py").write_text(WALK)
    n, half, sd = 16, 8, 0.4
    t, rng = np.arange(1, n + 1), np.random.default_rng(3)
    line = np.stack([np.ones(n), t, -np.clip(t - half, 0, None)], axis=1)
    y = line @ [21, 0.5, 3.5] + np.cumsum(rng.normal(0, sd, n))
    y += (-1.5 - y[-1]) * t / n  # it ends just below zero, so the failure itself adds nothing
    unknown = {"first": (20, 2), "drift": (0, 0.5), "price": (1, 0.8)}
    job = {
        "model": "model.py", "times": list(range(n + 1)), "seed": 1,
        "parameters": [fixed("sd", sd), *({"name": k, "distribution": {"family": "normal", "args": {"mean": m, "sd": s}}} for k, (m, s) in unknown.items())],
        "correlations": [{"a": "drift", "b": "price", "rho": rho}] if rho else [],
        "states": {"money": {"low": -5, "high": 45, "points": 101}, "owned": {"low": 0, "high": 1, "points": 2}},
        "facts": [{"state": "money", "time": int(a), "value": float(b), "tolerance": 0.3} for a, b in zip(t, y, strict=True)],
        "decisions": [{"name": "buy", "time": half, "options": ["buy.none", "buy.dear"], "real": "buy.dear"}],
        "failures": [{"name": "broke", "time": n}], "versions": 3000, "solves": 40, "lives": 200,
    } | kw  # fmt: skip
    mean, scale = np.array([m for m, _ in unknown.values()]), np.array([s for _, s in unknown.values()])
    prior = np.outer(scale, scale) * np.array([[1, 0, 0], [0, 1, rho], [0, rho, 1]])
    seen = sd**2 * np.minimum.outer(t, t) + 0.3**2 * np.eye(n)
    cover = np.linalg.inv(np.linalg.inv(prior) + line.T @ np.linalg.solve(seen, line))
    return job, cover @ (np.linalg.solve(prior, mean) + line.T @ np.linalg.solve(seen, y)), np.sqrt(np.diag(cover))


@pytest.mark.parametrize("rho", [0.0, 0.7])
def test_a_search_in_rounds_gives_the_exact_answer(tmp_path, rho):
    job, mean, sd = walk(tmp_path, rho)
    result, ready = backward.prepare(job, tmp_path)
    assert result["search"]["at_first"] < 20 and result["fitting"] > 1000 and len(ready.versions) == result["tried"]
    x, logs = ready.known["versions"][:, 1:], ready.known["logs"]
    for who in (ready.start == 0, ready.start == 1):  # each search on its own
        w = np.exp(logs - logs.max()) * who
        w /= w.sum()
        found = w @ x
        assert (np.abs(found - mean) < 0.12 * sd).all() and np.allclose(np.sqrt(w @ (x - found) ** 2), sd, rtol=0.1)


@pytest.mark.parametrize("unknowns, wide", [(3, 0.3), (5, 0.3), (6, 0.15)])
def test_a_search_finds_both_of_two_separate_groups(unknowns, wide):
    """One group has three times the weight of the other. The narrower they are, the fewer versions count, and that is said."""

    def fit(x, number):
        groups = [-0.5 * ((x - at) ** 2).sum(1) / wide**2 for at in (np.full(unknowns, 1.2), np.full(unknowns, -1.2))]
        return np.logaddexp(groups[0] + np.log(3), groups[1])

    for start in range(2):
        x, logs, trail = backward.search(fit, 1500, unknowns, np.random.default_rng(start))
        w = np.exp(logs - logs.max())
        assert abs((w * (x[:, 0] > 0)).sum() / w.sum() - 0.75) < 4 * (0.75 * 0.25 / trail[-1]) ** 0.5
        assert trail[-1] > 300 or wide < 0.3


def test_a_life_that_already_fits_is_not_searched_for(tmp_path):
    r = backward.run(money(tmp_path, {"family": "uniform", "args": {"low": 1, "high": 6}}), tmp_path)
    assert r["search"] is None and r["fitting"] > 60


def test_two_searches_are_compared(tmp_path):
    job, _, _ = walk(tmp_path, solves=20, versions=1500)
    r = backward.run(job, tmp_path)
    assert r["problem"] is None and r["search"]["apart"] < 0.2 and r["failures"][0]["rows"][1]["costliest"] > 0.9
    assert all(abs(f["matched"] - f["value"]) < 3 * f["tolerance"] for f in r["facts"])
    told = [{"rows": [{"kind": "decision", "costliest": c}], "no_mistake": 1 - c} for c in (0.2, 0.7)]
    assert backward.apart(told) == pytest.approx(0.5)


def test_a_finer_grid_comes_closer(tmp_path):
    """The grid halves its cells within the limit, keeps its old points, and the gap to direct simulation shrinks."""
    job = money(tmp_path, {"family": "fixed", "args": {"value": 1}}, times=[0, 1, 2, 3], versions=40, lives=2000)
    job["states"]["money"]["points"], job["failures"][0]["time"] = 9, 3
    coarse = backward.run(job, tmp_path)
    fine = backward.run(job | {"finer": 1}, tmp_path)
    assert fine["solver_gap"] < coarse["solver_gap"] / 1.5
    life = backward.Life(job | {"finer": 1}, tmp_path)
    old = life.axes[0]
    life.refine(life.versions([1], 1)[0])
    assert len(life.axes[0]) == 17 == life.points and np.allclose(life.axes[0][::2], old)
    life = backward.Life(job, tmp_path)
    life.largest = 16 * 25  # one point less than it would take
    life.refine(life.versions([1], 1)[0])
    assert life.points == 9


def test_the_cost_where_a_decision_is_to_blame_leaves_out_the_other_lives(tmp_path):
    """Money is short, so bad luck alone may have done it. The dear choice is anything from free to ruinous."""
    job = money(tmp_path, {"family": "uniform", "args": {"low": 0, "high": 1}})
    (tmp_path / "model.py").write_text(MONEY.replace('"money": 4', '"money": 1'))
    failure = backward.run(job, tmp_path)["failures"][0]
    dear = next(r for r in failure["rows"] if r["kind"] == "decision")
    assert failure["no_mistake"] > 0.02 and abs(failure["no_mistake"] + dear["costliest"] - 1) < 1e-9 and dear["change"] < dear["blamed"] <= 1
    # in the other lives it cost less than a mistake
    assert 0 <= dear["change"] - dear["costliest"] * dear["blamed"] < backward.MISTAKE * failure["no_mistake"]
