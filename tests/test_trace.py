"""Risk over time along a life that ended in a failure. Checked against exact answers; all numbers are invented."""

import numpy as np
from scipy import stats

from crossroads import runner
from crossroads.cli import main
from crossroads.schemas import RiskTrace

from .test_calibration import level
from .test_pipeline import asking, run

# A walk of three steps; the failure happens at time 3 if it ends above zero.
WALK = """
import numpy as np
def simulate(rng, n, p, data, scenario):
    walk = np.concatenate([np.zeros((n, 1)), rng.standard_normal((n, 3)).cumsum(1)], axis=1)
    fails = walk[:, 3] > 0
    return {"outcome": fails, "paths": {"level": walk}, "events": {"fall": np.where(fails, 3, np.inf)}}
"""
# The same chance of falling at every step
HAZARD = """
import numpy as np
def simulate(rng, n, p, data, scenario):
    hit = rng.random((n, 4)) < p["hazard"][:, None]
    when = np.where(hit.any(1), 1 + hit.argmax(1), np.inf)
    return {"outcome": hit.any(1), "paths": {"level": rng.random((n, 5))}, "events": {"fall": when}}
"""


def fall(time):
    return {"name": "fall", "time": time, "value": None, "happened": True}


def traced(tmp_path, code, timeline, *facts, parameters=()):
    (tmp_path / "model.py").write_text(code)
    job = {
        "model": "model.py", "data": {}, "correlations": [], "metrics": [], "checks": [], "parameters": list(parameters) or [
            {"name": "unused", "uncertainty": "epistemic", "distribution": {"family": "fixed", "args": {"value": 1}}}],
        "scenarios": {"lived": {}}, "primary": "lived", "timeline": timeline, "tracks": ["level"], "events": ["fall"],
    }  # fmt: skip
    asked = {"scenario": "lived", "failure": "fall", "facts": list(facts)}
    result = runner.trace(runner.Engine(job, tmp_path), [1], asked)
    RiskTrace.model_validate(result)
    return result


def test_each_moment_uses_only_what_was_known_by_then(tmp_path):
    t = traced(tmp_path, WALK, [0, 1, 2, 3], level(-0.5, 2), level(1.0, 1), fall(3))  # given out of order
    assert t["problem"] is None and [f["time"] for f in t["facts"]] == [1, 2, 3]
    points = {(p["time"], p["fact"], p["known"]): p for p in t["points"]}

    def exact(seen):
        """The walk at time 3 given noisy sight of it earlier: all jointly normal, cov = the earlier time."""
        times, values, gaps = (np.array(x, float) for x in zip(*seen, strict=True))
        among = np.minimum.outer(times, times) + np.diag(gaps**2)
        weight = np.linalg.solve(among, times)
        return stats.norm.cdf(weight @ values / np.sqrt(3 - weight @ times))

    first, second = ((f["time"], f["value"], f["tolerance"]) for f in t["facts"][:2])
    assert abs(points[1, 0, False]["chance"] - 0.5) < 0.01
    assert abs(points[1, 0, True]["chance"] - exact([first])) < 0.02
    assert abs(points[2, 1, False]["chance"] - exact([first])) < 0.02  # the second fact is not known yet
    assert abs(points[2, 1, True]["chance"] - exact([first, second])) < 0.02
    assert points[3, 2, True]["chance"] == 1
    assert all(abs(p["plain"] - 0.5) < 0.01 for p in t["points"] if p["time"] < 3)


def test_time_without_the_failure_lowers_its_chance(tmp_path):
    hazard = {"name": "hazard", "uncertainty": "epistemic", "distribution": {"family": "fixed", "args": {"value": 0.3}}}
    t = traced(tmp_path, HAZARD, [0, 1, 2, 3, 4], fall(4), parameters=[hazard])
    by_time = {p["time"]: p for p in t["points"] if p["fact"] is None}
    for k in range(4):
        exact = 1 - 0.7 ** (4 - k)
        assert abs(by_time[k]["chance"] - exact) < 0.01 and by_time[k]["chance"] == by_time[k]["plain"]


def test_a_life_the_model_never_produces_ends_the_curve(tmp_path):
    t = traced(tmp_path, WALK, [0, 1, 2, 3], level(40.0, 1), fall(3))
    assert "are needed" in t["problem"] and t["points"][0]["chance"] is not None and t["points"][-1]["chance"] is None


def test_the_command_saves_a_page_and_leaves_the_experiment_alone(tmp_path, store, budget, capsys):
    root, _ = run(tmp_path, store, budget, asking())
    files = {p: p.read_bytes() for p in root.rglob("*") if p.is_file()}
    common = ["trace", str(root), "--path", "actual", "--failure", "crossing"]
    out = tmp_path / "traced"
    good = [*common, "--fact", "level@2021.5=1.1", "--fact", "crossing=2023"]
    assert main([*good, "--out", str(out), "--note", "Invented facts."]) == 0
    assert "| 2021.5 | level 1.1 |" in capsys.readouterr().out
    page = (out / "trace.md").read_text()
    assert "Invented facts." in page and "cannot tell these apart" in page and (out / "figures" / "risk.png").exists()
    saved = (out / "simulation" / "trace.json").read_bytes()
    runner.main(str(out / "simulation" / "job.json"), str(tmp_path / "again.json"))  # works without the engine
    assert (tmp_path / "again.json").read_bytes() == saved
    assert main([*good, "--out", str(out)]) == 1 and "already exists" in capsys.readouterr().err
    for facts, why in (
        (["level@2021.5=1.1"], "say when the failure happened"),
        (["crossing=yes"], "say when the failure happened"),
        (["crossing=2021", "level@2022=1.1"], "not from before the failure"),
        (["speed=1", "crossing=2021"], "not a track or event"),
    ):
        assert main([*common, *(x for f in facts for x in ("--fact", f))]) == 1
        assert why in capsys.readouterr().err
    assert main(["trace", str(root), "--path", "nowhere", "--failure", "crossing", "--fact", "crossing=2023"]) == 1
    assert main(["trace", str(root), "--path", "actual", "--failure", "level", "--fact", "crossing=2023"]) == 1
    assert files == {p: p.read_bytes() for p in root.rglob("*") if p.is_file()}
