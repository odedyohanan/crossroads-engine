"""The whole solver as array code. The same lines run on JAX (jax.numpy) and on MLX (mlx.core)."""

import itertools

import numpy as np
from problem import BORROW, CUT, HIGH, LOW, SIZES, STEPS

SWITCHES = (2, 3)  # array code cannot find out while it runs, so it is told


def solver(xp, size, real):
    """A function from the versions' parameters (a list of columns) to V, shaped version x moment x grid point."""
    shape = SIZES[size]
    points = int(np.prod(shape))
    mesh = np.meshgrid(*[np.linspace(lo, hi, n) for lo, hi, n in zip(LOW, HIGH, shape, strict=True)], indexing="ij")
    grid = [xp.array(m.reshape(1, 1, -1), dtype=real) for m in mesh]
    strides = [int(np.prod(shape[d + 1 :])) for d in range(4)]

    def look(values, state):
        count = values.shape[0]
        at, shares = xp.arange(count, dtype=xp.int32).reshape(count, 1, 1) * points, []
        open_ = []
        for d, s in enumerate(state):
            where = (s - LOW[d]) * ((shape[d] - 1) / (HIGH[d] - LOW[d]))
            if d in SWITCHES:  # always exactly on the grid
                at = at + xp.round(where).astype(xp.int32) * strides[d]
                continue
            low = xp.minimum(xp.floor(where), shape[d] - 2)
            at, shares, open_ = at + low.astype(xp.int32) * strides[d], [*shares, where - low], [*open_, strides[d]]
        flat, total = values.reshape(-1), 0.0
        for corner in itertools.product((0, 1), repeat=len(open_)):
            weight = 1.0
            for up, share in zip(corner, shares, strict=True):
                weight = weight * (share if up else 1 - share)
            total = total + weight * xp.take(flat, at + sum(up * s for up, s in zip(corner, open_, strict=True)))
        return total

    def solve(columns, z):
        usual, keep, income_sd, share, chance, loan, back, saved, price_sd, one_off = [c.reshape(-1, 1, 1) for c in columns]
        income, prices = z[:, 0].reshape(1, -1, 1), z[:, 1].reshape(1, -1, 1)
        after = xp.zeros((usual.shape[0], points), dtype=real)
        every = [after]
        for k in reversed(range(STEPS)):
            best = None
            for option in {BORROW: ["borrow", None], CUT: ["cut", None]}.get(k, [None]):
                x, b, f, d = grid
                if option == "borrow":
                    x, f = x + loan, xp.ones_like(f)
                elif option == "cut":
                    x, d = x - one_off, xp.ones_like(d)
                x = xp.clip(x + 3 * (0.7 * b + f * back + d * saved) - price_sd * prices, -1, 48)
                calm = usual + (b - usual) * keep + income_sd * income
                total = 0.0
                for lost in (1, 0):
                    new = xp.clip(calm - lost * share * (1 + b), -1, 1)
                    risk = xp.where(x <= 0, 1.0, look(after, [x, new, f, d]))
                    total = total + (chance if lost else 1 - chance)[:, 0] * xp.mean(risk, axis=1)
                best = total if best is None else xp.minimum(best, total)
            after = best
            every.append(after)
        return xp.stack(every[::-1], axis=1)

    return solve
