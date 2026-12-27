"""The GPU must give the same V as the solver, or step aside. Tests that need a GPU are skipped without one."""

import json
import shutil

import numpy as np
import pytest

from crossroads import backward, gpu, lookback, shader

MODEL = '''
import numpy as np

def start(p, data):
    return {"money": 5.0, "mood": 0.0, "ill": 0.0}

def luck(t, p, data):
    return {"income": ("normal", 0.5, p["sd"]), "blow": ("event", 0.2), "cure": ("event", 0.5)}

def step(t, dt, state, choice, luck, p, data):
    money, mood, ill = state["money"], state["mood"], state["ill"]
    sick = (ill > 0.5) & ~(luck["cure"] > 0.5) | (luck["blow"] > 0.5)
    if choice == "rest":
        mood = np.minimum(mood + 1, 2)
    money = money + luck["income"] * np.where(sick, 0.2, 1.0) - (2 if choice == "rest" else 1) * p["cost"]
    never = np.zeros(np.shape(money), dtype=bool)
    mood = np.clip(np.rint(mood - sick + (np.mod(mood, 2) == 1) * np.exp(-abs(money))), -2, 2)
    return {"money": np.maximum(money, -1), "mood": mood, "ill": sick | never}

def failed(state, p):
    return {"broke": state["money"] <= 0, "sad": (state["mood"] <= -2) | (state["money"] < -0.5)}
'''


def job(folder, model=MODEL, **more):
    (folder / "model.py").write_text(model)
    made = {
        "model": "model.py", "times": [0, 1, 2, 3, 4], "seed": 1, "facts": [], "versions": 60, "solves": 6, "lives": 200, "map": True,
        "states": {"money": {"low": -1, "high": 12, "points": 40}, "mood": {"low": -2, "high": 2, "points": 5},
                   "ill": {"low": 0, "high": 1, "points": 2}},
        "failures": [{"name": "broke", "time": 4}, {"name": "sad", "time": 4}],
        "decisions": [{"name": "break", "time": 1, "options": ["rest", "work"], "real": "work"},
                      {"name": "again", "time": 3, "options": ["rest", "work"], "real": "rest"}],
        "parameters": [{"name": "sd", "distribution": {"family": "uniform", "args": {"low": 0.5, "high": 1.5}}},
                       {"name": "cost", "distribution": {"family": "uniform", "args": {"low": 0.8, "high": 1.6}}}],
        "suggested": ["rest"],
    } | more  # fmt: skip
    (folder / "job.json").write_text(json.dumps(made))
    return made


@pytest.fixture
def device():
    pytest.importorskip("wgpu")
    try:
        gpu.Gpu.run("gpu.Gpu()")
    except Exception as exc:
        pytest.skip(f"no GPU: {exc}")
    return gpu.Gpu()


def test_the_gpu_finds_the_same_risk_everywhere(tmp_path, device):
    life = backward.Life(job(tmp_path), tmp_path)
    versions = life.versions([1], 3)
    assert backward.write_shaders([(life, f) for f in life.failures], versions, tmp_path) is None
    device.solve(tmp_path)
    for i, failure in enumerate(life.failures):
        got = np.load(tmp_path / f"solved-{i}.npy")
        real = np.array([life.solve(p, failure) for p in versions])
        assert real[:, 0].max() > 0.05 and np.allclose(got, real, rtol=0, atol=2e-5)


def far(a, b):
    """The largest difference between two results; infinite if they do not have the same form."""
    if isinstance(a, dict):
        return max([far(a[k], b[k]) for k in a], default=0) if a.keys() == b.keys() else np.inf
    if isinstance(a, list):
        return max([far(x, y) for x, y in zip(a, b, strict=True)], default=0)
    if isinstance(a, float) and isinstance(b, float):
        return abs(a - b)
    return 0 if a == b else np.inf


def test_a_whole_run_in_the_sandbox_gives_the_same_ledger(tmp_path, device):
    made = job(tmp_path, map=False, failures=[{"name": "broke", "time": 4}])
    for module in (backward, backward.runner, shader):
        shutil.copy(module.__file__, tmp_path)
    assert lookback.on_gpu(tmp_path, unsafe=False)
    got, real = json.loads((tmp_path / "result.json").read_text()), backward.run(made, tmp_path)
    assert real["own"]["failures"] and not real["problem"]
    for view, expected in ((got, real), (got["own"], real["own"])):
        assert far(view["failures"][0]["rows"], expected["failures"][0]["rows"]) < 0.01
    assert not [p.name for p in tmp_path.iterdir() if p.suffix in (".npy", ".npz")]


def test_what_cannot_be_a_shader_is_left_to_the_processor(tmp_path):
    for line in ("if money[0] > 3: money = money + 1", "money += 1", "money = np.sort(money)", "money = np.asarray(money, dtype=object)"):
        life = backward.Life(job(tmp_path, MODEL.replace("    never =", f"    {line}\n    never =")), tmp_path)
        assert backward.write_shaders([(life, "broke")], life.versions([1], 1), tmp_path)
        assert life.model.np is np  # the model works as before


def test_the_trusted_part_does_not_write_through_a_planted_link(tmp_path, device):
    life = backward.Life(job(tmp_path), tmp_path)
    backward.write_shaders([(life, "broke")], life.versions([1], 1), tmp_path)
    precious = tmp_path / "precious"
    precious.write_text("mine")
    (tmp_path / "solved-0.npy").symlink_to(precious)
    device.solve(tmp_path)
    assert precious.read_text() == "mine"


def test_a_constant_truth_is_turned_round_as_numpy_does(tmp_path, device):
    """After ones_like a comparison has a known answer. In plain Python ~True is -2, which would count as true."""
    lines = "    kept = np.ones_like(money)\n    lost = ~(kept > 0.5)\n    money = np.where(lost, 0.0, money) - np.where((money > 3) & ~lost, 0.4, 0.0)\n"
    life = backward.Life(job(tmp_path, MODEL.replace("    never =", lines + "    never =")), tmp_path)
    versions = life.versions([1], 2)
    assert backward.write_shaders([(life, "broke")], versions, tmp_path) is None
    device.solve(tmp_path)
    assert np.allclose(np.load(tmp_path / "solved-0.npy"), np.array([life.solve(p, "broke") for p in versions]), rtol=0, atol=2e-5)
