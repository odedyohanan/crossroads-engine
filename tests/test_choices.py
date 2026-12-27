"""What each choice cost. Checked against exact answers; all numbers are invented."""

import json

import numpy as np
import pytest
from scipy import stats

from crossroads import runner

from .test_calibration import level
from .test_trace import fall

# A walk of three steps, pushed up by choices made at times 1 and 2. It fails at time 3 if it ends below zero.
WALK = """
import numpy as np
def simulate(rng, n, p, data, scenario):
    steps = rng.standard_normal((n, 3))
    steps[:, 1] += scenario["push_1"] + scenario["early"]
    steps[:, 2] += scenario["push_2"]
    steps[:, 0] += scenario["early"]
    walk = np.concatenate([np.zeros((n, 1)), steps.cumsum(1)], axis=1)
    fails = walk[:, 3] < 0
    return {"outcome": fails, "paths": {"level": walk}, "events": {"fall": np.where(fails, 3, np.inf)}}
"""
# A chance of falling at every step, which the choice at time 2 changes from then on
HAZARD = """
import numpy as np
def simulate(rng, n, p, data, scenario):
    hit = rng.random((n, 4)) < np.array([0.3, 0.3, scenario["later"], scenario["later"]])
    when = np.where(hit.any(1), 1 + hit.argmax(1), np.inf)
    return {"outcome": hit.any(1), "paths": {"level": np.zeros((n, 5))}, "events": {"fall": when}}
"""
LIVED = {"push_1": 0, "push_2": 0, "early": 0, "ignored": 0}


def decision(time, **options):
    return {"name": f"at_{time}", "time": time, "options": options}


def job(tmp_path, code, settings, facts, decisions):
    (tmp_path / "model.py").write_text(code)
    timeline = [0, 1, 2, 3, 4] if code == HAZARD else [0, 1, 2, 3]
    return {
        "model": "model.py", "data": {}, "correlations": [], "metrics": [], "checks": [], "seed": 1,
        "parameters": [{"name": "unused", "uncertainty": "epistemic", "distribution": {"family": "fixed", "args": {"value": 1}}}],
        "scenarios": {"lived": settings}, "primary": "lived", "timeline": timeline, "tracks": ["level"], "events": ["fall"],
        "choices": {"scenario": "lived", "failure": "fall", "facts": facts, "decisions": decisions},
    }  # fmt: skip


def costs(tmp_path, decisions, *facts, code=WALK, **settings):
    j = job(tmp_path, code, (LIVED if code == WALK else {}) | settings, list(facts), decisions)
    return runner.choice_costs(runner.Engine(j, tmp_path), [1], j["choices"])


def chance(seen, push):
    """Of ending below zero, given noisy sight of the walk earlier: all jointly normal."""
    times, values, gaps = (np.array(x, float) for x in zip(*seen, strict=True))
    weight = np.linalg.solve(np.minimum.outer(times, times) + np.diag(gaps**2), times)
    return stats.norm.cdf(-(weight @ values + push) / np.sqrt(3 - weight @ times))


def test_costs_match_the_exact_answer_and_use_only_what_was_known(tmp_path):
    choices = [decision(2, up={"push_2": 2}, down={"push_2": -1}), decision(1, up={"push_1": 0.5})]
    got = costs(tmp_path, choices, level(0.5, 1), level(-0.5, 2), fall(3))
    seen = [(f["time"], f["value"], f["tolerance"]) for f in got["facts"][:2]]
    one, two = got["decisions"]  # in order of time
    assert (one["time"], two["time"], got["unmeasured"]) == (1, 2, [])
    for d, known in ((one, seen[:1]), (two, seen)):
        assert abs(d["chance"] - chance(known, 0)) < 0.02
        for o in d["options"]:
            push = {(1, "up"): 0.5, (2, "up"): 2, (2, "down"): -1}[d["time"], o["name"]]
            assert abs(o["cost"] - (chance(known, 0) - chance(known, push))) < 0.02
            assert abs(o["spared"] - o["harmed"] - o["cost"]) < 1e-9
    assert two["cost"] == two["options"][0]["cost"] and two["options"][1]["cost"] < 0
    assert got["costliest"] == ["at_2"]


def test_a_later_real_choice_stays_in_both_versions(tmp_path):
    got = costs(tmp_path, [decision(1, up={"push_1": 1})], level(0.0, 1), fall(3), push_2=-1)
    known = [(1, 0.0, got["facts"][0]["tolerance"])]
    assert abs(got["decisions"][0]["cost"] - (chance(known, -1) - chance(known, 0))) < 0.02


def test_only_lives_that_had_not_failed_yet_count(tmp_path):
    got = costs(tmp_path, [decision(2, safer={"later": 0.1})], fall(4), code=HAZARD, later=0.5)["decisions"][0]
    assert abs(got["chance"] - 0.75) < 0.01 and abs(got["cost"] - (0.75 - 0.19)) < 0.01
    assert got["options"][0]["harmed"] == pytest.approx(0, abs=1e-9)  # the same luck, so the safer choice harms nobody


@pytest.mark.parametrize("alternative", [-1, 0.05])
def test_no_mistake_is_a_possible_answer(tmp_path, alternative):
    """The alternatives were worse, or better by too little to matter."""
    got = costs(tmp_path, [decision(1, other={"push_1": alternative})], level(0.0, 1), fall(3))
    assert got["costliest"] == [] and got["unmeasured"] == [] and 0 <= got["decisions"][0]["cost"] < 0.05


def test_equal_mistakes_are_both_named(tmp_path):
    got = costs(tmp_path, [decision(1, up={"push_1": 1}), decision(2, up={"push_2": 1})], fall(3))
    assert sorted(got["costliest"]) == ["at_1", "at_2"]


def test_a_life_the_model_never_produces_is_not_judged(tmp_path):
    got = costs(tmp_path, [decision(0, up={"push_1": 1}), decision(1, up={"push_1": 1})], level(40.0, 1), fall(3))
    assert got["unmeasured"] == ["at_1"] and got["decisions"][0]["cost"] > 0.05 and got["decisions"][1]["cost"] is None


@pytest.mark.parametrize(
    "choice, message",
    [
        (decision(1, x={"early": 1}), "change what came before"),
        (decision(1, x={"ignored": 1}), "changes nothing"),
        (decision(1, x={"typo": 1}), "no such setting"),
        (decision(3, x={"push_2": 1}), "not between the start and the failure"),
        (decision(1), "no decision has an alternative"),
    ],
)
def test_choices_the_model_cannot_judge_are_refused(tmp_path, choice, message):
    with pytest.raises(ValueError, match=message):
        costs(tmp_path, [choice], fall(3))


def test_it_runs_from_a_saved_job(tmp_path):
    j = job(tmp_path, WALK, LIVED, [fall(3)], [decision(1, up={"push_1": 1})])
    (tmp_path / "job.json").write_text(json.dumps(j))
    runner.main(str(tmp_path / "job.json"), str(tmp_path / "out.json"))
    assert json.loads((tmp_path / "out.json").read_text())["costliest"] == ["at_1"]
