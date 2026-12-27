"""One way of solving, in its own process: worker.py WAY SIZE VERSIONS REPEATS ANSWER. Prints JSON like the Rust program."""

import json
import os
import sys
import time

os.environ["OPENBLAS_NUM_THREADS"] = os.environ["OMP_NUM_THREADS"] = "1"
import numpy as np
import problem

way, size, count, repeats, answer = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), sys.argv[5]
p, setup = problem.versions(count), 0.0
kind, _, more = way.partition(":")

if kind == "engine":  # the engine's own solver, one process per core as it does today; `more` picks the lookup
    import lookups

    lookup, cores = more.split(",")
    problem.backward.Life.look = getattr(lookups, lookup)
    life = problem.life(size)
    if lookup == "numba":  # compile once, before the processes split
        start = time.perf_counter()
        life.look(np.zeros(problem.SIZES[size]), {s: np.zeros(1) for s in life.states})
        setup = time.perf_counter() - start

    def one(row):
        values = np.array(life.solve(dict(zip(problem.NAMES, map(float, row), strict=True)), "broke"))
        return values.reshape(len(values), -1)

    def work():
        # Only the first two answers travel back between processes; the engine too keeps V inside the worker
        tasks = [lambda i=i: one(p[i])[: None if i < 2 else 0] for i in range(count)]
        return np.array(problem.backward.runner.spread(tasks, int(cores))[:2])

elif kind == "shader":
    import shader

    start = time.perf_counter()
    solver, spots = shader.Solver(), problem.backward.spots(2)
    setup = time.perf_counter() - start

    def work():
        return np.concatenate([solver(size, p[k : k + int(more)], spots) for k in range(0, count, int(more))])

else:
    batch = int(more)
    if kind == "mlx":
        import mlx.core as xp

        real, keep = xp.float32, lambda x: np.array(x)
        finish = xp.compile
    else:
        import jax

        jax.config.update("jax_platforms", "cpu" if kind == "jaxcpu" else "mps")
        if kind == "jaxcpu":
            jax.config.update("jax_enable_x64", True)
        import jax.numpy as xp

        real, keep = xp.float64 if kind == "jaxcpu" else xp.float32, lambda x: np.asarray(x)
        finish = jax.jit
    import arrays

    solve = finish(arrays.solver(xp, size, real))
    z = xp.array(problem.backward.spots(2), dtype=real)

    def part(rows):
        return keep(solve([xp.array(c, dtype=real) for c in rows.T], z))

    def work():
        return np.concatenate([part(p[k : k + batch]) for k in range(0, count, batch)])

    start = time.perf_counter()
    part(p[:batch])
    setup = time.perf_counter() - start  # compiling, plus one batch

took = []
for _ in range(repeats):
    start = time.perf_counter()
    out = work()
    took.append(time.perf_counter() - start)
np.asarray(out[:2], dtype="<f8").tofile(answer)
print(json.dumps({"setup": setup, "took": took}))
