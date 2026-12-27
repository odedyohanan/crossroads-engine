"""The problem every version solves, and the file that hands it to Rust."""

import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.join(HERE, "work")
sys.path.insert(0, os.path.join(HERE, "../../src/crossroads"))
import backward  # noqa: E402  the engine's own solver, unchanged

NAMES = ["usual", "keep", "income_sd", "share", "chance", "loan", "return", "saved", "price_sd", "one_off"]
LOW, HIGH = [-1.0, -1.0, 0.0, 0.0], [48.0, 1.0, 1.0, 1.0]
SIZES = {"small": (51, 21, 2, 2), "real": (197, 41, 2, 2), "large": (401, 81, 2, 2)}
STEPS, BORROW, CUT = 14, 2, 8  # quarters, and the steps at which each choice is open


def life(size):
    times = [2020 + k / 4 for k in range(STEPS + 1)]
    job = {
        "model": "model.py", "times": times, "facts": [],
        "states": {s: {"low": lo, "high": hi, "points": n} for s, lo, hi, n in zip("xbfd", LOW, HIGH, SIZES[size], strict=True)},
        "failures": [{"name": "broke", "time": times[-1]}],
        "decisions": [{"name": "loan", "time": times[BORROW], "options": ["borrow", "wait"], "real": "borrow"},
                      {"name": "costs", "time": times[CUT], "options": ["cut", "keep"], "real": "keep"}],
    }  # fmt: skip
    backward.LARGEST = 10**9  # the engine's own limit would refuse "large"
    return backward.Life(job, HERE)


def versions(n):
    """Different values of what is unknown about the life, one row each."""
    low = [0.00, 0.6, 0.04, 0.2, 0.02, 3.0, -0.08, 0.05, 0.1, 0.2]
    high = [0.06, 0.9, 0.12, 0.6, 0.10, 9.0, 0.04, 0.20, 0.5, 1.0]
    return np.random.default_rng(1).uniform(low, high, (n, len(NAMES)))


def write(path, size, p):
    z = backward.spots(2)
    head = [len(p), STEPS, BORROW, CUT, *SIZES[size], *LOW, *HIGH, len(z)]
    np.concatenate([head, p.ravel(), z.ravel()]).astype("<f8").tofile(path)
