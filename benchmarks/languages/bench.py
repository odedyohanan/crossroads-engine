"""Time every way of solving, one after the other: bench.py small|real|large [quiet] [only=WORD]. Adds to results.json.

`quiet` runs each one like the engine does by default, on the efficiency cores (taskpolicy -b). Nothing else should run.
"""

import json
import os
import resource
import statistics
import subprocess
import sys

import numpy as np
from problem import HERE, SIZES, STEPS, WORK, versions, write

# Way: (what it is, versions of the unknowns solved for each size, repeats)
CORES = os.cpu_count()
WAYS = {
    f"engine:scipy,{CORES}": ("Python with SciPy, as before", (44, 22, 11), 1),
    f"engine:plain,{CORES}": ("Python, lookup in NumPy", (110, 44, 11), 2),
    f"engine:numba,{CORES}": ("Python, lookup in Numba", (110, 44, 11), 2),
    f"engine:rust,{CORES}": ("Python, lookup in Rust", (110, 44, 11), 2),
    "jaxcpu:8": ("JAX on the processor", (160, 80, 24), 3),
    "jaxgpu:8": ("JAX on the GPU (jax-mps)", (160, 80, 24), 3),
    "mlx:8": ("MLX on the GPU", (160, 80, 24), 3),
    "cpu": ("Rust on the processor", (160, 80, 24), 3),
    "gpu": ("Rust on the GPU (wgpu)", (320, 160, 48), 5),
    "shader:16": ("Python, the same shader on the GPU", (320, 160, 48), 5),
}


def main(size, quiet, only):
    os.makedirs(WORK, exist_ok=True)
    path, truth = os.path.join(HERE, "results.json"), None
    results = {}
    if os.path.exists(path):
        with open(path) as handle:
            results = json.load(handle)
    for way, (label, counts, repeats) in WAYS.items():
        if only not in label and not way.startswith("engine:scipy"):
            continue
        count, answer = counts[list(SIZES).index(size)], os.path.join(WORK, "answer.f8")
        if quiet:
            count, repeats = max(CORES, count // 4), 1
        if way in ("cpu", "gpu"):
            write(os.path.join(WORK, "problem.bin"), size, versions(count))
            command = [os.path.join(HERE, "rust/target/release/crossroads-bench"), way, os.path.join(WORK, "problem.bin"), answer, str(repeats), "16"]
        else:
            command = [sys.executable, os.path.join(HERE, "worker.py"), way, size, str(count), str(repeats), answer]
        before = resource.getrusage(resource.RUSAGE_CHILDREN)
        done = subprocess.run((["taskpolicy", "-b"] if quiet else []) + command, capture_output=True, text=True, check=True)
        after = resource.getrusage(resource.RUSAGE_CHILDREN)
        got = json.loads(done.stdout.splitlines()[-1])
        busy = after.ru_utime + after.ru_stime - before.ru_utime - before.ru_stime
        v = np.fromfile(answer).reshape(2, STEPS + 1, -1)
        truth = v if truth is None else truth  # the engine's own answer comes first
        each = statistics.median(got["took"]) / count
        results[f"{size}{' quiet' if quiet else ''} | {label}"] = row = {
            "ms_per_solve": 1000 * each, "spread": [1000 * min(got["took"]) / count, 1000 * max(got["took"]) / count],
            "setup_s": got["setup"], "core_ms_per_solve": 1000 * busy / count / repeats, "solves": count, "repeats": repeats,
            "largest_error": float(abs(v - truth).max()),
        }  # fmt: skip
        print(f"{label:32}", {k: x if isinstance(x, (int, list)) else float(f"{x:.3g}") for k, x in row.items() if k != "spread"}, flush=True)
    with open(path, "w") as handle:
        json.dump(results, handle, indent=1)


main(sys.argv[1], "quiet" in sys.argv, next((a[5:] for a in sys.argv if a.startswith("only=")), ""))
