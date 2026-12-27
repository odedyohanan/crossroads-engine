"""A saved look back exactly as the engine runs it, in the sandbox, on the GPU and on the processor.

sandboxed_job.py FOLDER SOLVES [gpu|cpu]. FOLDER is a stories/NAME/simulation; it is copied to a temporary folder first.
Quiet as usual, unless CROSSROADS_FAST=1 is set. Needs the engine's own environment with its `gpu` extra.
"""

import json
import shutil
import sys
import tempfile
import time
from pathlib import Path

from crossroads import backward, lookback, runner, shader
from crossroads.sandbox import run_python


def largest(a, b):
    if isinstance(a, dict):
        return max([largest(a[k], b[k]) for k in a], default=0)
    if isinstance(a, list):
        return max([largest(x, y) for x, y in zip(a, b, strict=True)], default=0)
    return abs(a - b) if isinstance(a, float) else 0


results = {}
for way in sys.argv[3:] or ["gpu", "cpu"]:
    with tempfile.TemporaryDirectory() as home:
        folder = Path(home).resolve() / "job"
        shutil.copytree(sys.argv[1], folder)
        for module in (backward, runner, shader):
            shutil.copy(module.__file__, folder)
        job = json.loads((folder / "job.json").read_text()) | {"solves": int(sys.argv[2])}
        (folder / "job.json").write_text(json.dumps(job))
        (folder / "result.json").unlink(missing_ok=True)
        start = time.perf_counter()
        if way == "gpu":
            assert lookback.on_gpu(folder, unsafe=False), "not solved on the GPU"
        else:
            run_python("backward.py", ["job.json", "result.json"], folder, timeout=3600, long=True)
        results[way] = json.loads((folder / "result.json").read_text())
        print(f"{way}: {time.perf_counter() - start:.1f} s, {sys.argv[2]} solves", flush=True)
if len(results) == 2:
    for a, b in zip(results["gpu"]["failures"], results["cpu"]["failures"], strict=True):
        print(f"{a['failure']}: largest difference in the ledger {100 * largest(a['rows'], b['rows']):.3f} points")
