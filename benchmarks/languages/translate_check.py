"""Do generated models give the same V on the GPU? translate_check.py VERSIONS FOLDER... (each holds job.json and model.py)

Solves every model for a few versions of its unknowns with `Life.solve` (64-bit) and on the GPU (32-bit), and compares every
grid point at every moment. Differences are in percentage points of risk.
"""

import json
import os
import sys
import tempfile
import time
from pathlib import Path

import problem  # noqa: F401  finds the engine

sys.path.insert(0, os.path.join(problem.HERE, "../../src"))
import numpy as np  # noqa: E402

from crossroads import backward, gpu  # noqa: E402

count = int(sys.argv[1])
cases = []
for folder in sys.argv[2:]:
    with open(os.path.join(folder, "job.json")) as handle:
        job = json.load(handle)
    life = backward.Life(job, folder)
    cases.append((folder.rstrip("/").split("/")[-2], life, life.versions([job["seed"], 1], 40)[:count]))
tasks = [lambda c=c, p=p, f=f: np.array(c[1].solve(p, f)) for c in cases for f in c[1].failures for p in c[2]]
start = time.perf_counter()
truth = iter(backward.runner.spread(tasks))
print(f"processor, all cores: {time.perf_counter() - start:.1f} s")
device, total = gpu.Gpu(), 0.0
for name, life, versions in cases:
    with tempfile.TemporaryDirectory() as folder:
        start = time.perf_counter()
        reason = backward.write_shaders([(life, f) for f in life.failures], versions, folder)
        if not reason:
            device.solve(Path(folder))
        total += time.perf_counter() - start
        for i in range(len(life.failures)):
            real = np.array([next(truth) for _ in versions])
            if reason:
                print(f"{name:18} NOT ON THE GPU: {reason}")
                continue
            off = 100 * abs(np.load(Path(folder) / f"solved-{i}.npy") - real)
            print(f"{name:18} mean {off.mean():.1e}  worst {off.max():7.4f}")
print(f"GPU, with recording and compiling: {total:.1f} s")
