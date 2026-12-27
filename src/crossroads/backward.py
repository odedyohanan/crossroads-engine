"""Backward reachability: where a real life started towards its failure. Copied beside a step model, with runner.py.

    python backward.py job.json result.json

With `plan` as a third word it stops before solving and writes shaders for the GPU (shader.py, gpu.py); with `solved` it goes on from there.

This is Hamilton-Jacobi reachability in its discrete-time, probabilistic form. Dynamic programming runs from the end to
the start and gives V(t, state): the lowest chance of the failure that good choices could still achieve. Walking the real
life through V splits every change of that chance into a decision and luck, which add up exactly.

The model describes one step for one version of the unknowns `p` (plain numbers). States are arrays, one entry per life.
    start(p, data) -> {<state>: number}
    luck(t, p, data) -> {<source>: ("normal", mean, sd) or ("event", chance)}     independent sources in the step from t
    step(t, dt, state, choice, luck, p, data) -> {<state>: array}     choice: an option's name, or None at other moments
    failed(state, p) -> {<failure>: bool array}
    seen(t, dt, p, data) -> {<source>: value}     optional: luck that history has recorded for the step from t

`data` holds only what was dated up to t, so that no choice is judged by what came later. Only seen() gets all of it: the
real life is walked with the luck that really came, while V and the other lives do not know it.
"""

import base64
import copy
import importlib.util
import itertools
import json
import os
import sys
import types

import numpy as np


def beside(name):
    """A module from the folder of this file, which is the engine's or that of a saved run."""
    spec = importlib.util.spec_from_file_location(name, os.path.join(os.path.dirname(os.path.abspath(__file__)), f"{name}.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


runner = beside("runner")

# Equally likely points that stand for each normal source of luck in the solver, by how many such sources there are.
# Few points misjudge how near a sharp limit is. Simulated lives draw from the real curve.
BENDS = {1: 25, 3: 5}
# Two sources share one Fibonacci lattice. With 55 points it came closer to a 35 by 35 grid than a 9 by 9 grid did.
LATTICE = (55, 34)
LARGEST = 4_000_000  # grid points times combinations of luck, which decides how long a step takes
MISTAKE = runner.COSTLY  # a smaller cost is not called a mistake
TURNING, NO_RETURN = 0.5, 0.9  # levels of the lowest risk still achievable: more likely than not, and hardly avoidable
WINDOW = 0.5  # years by which a matching life may fail earlier or later than the real one
TOGETHER = 30_000  # states that a model moves in one call, when several combinations of luck are tried on a few lives
DISK = 8 * 10**9  # bytes of V that the GPU may leave on disk for a moment
FEWEST_VERSIONS = 20  # different versions of the unknowns that must fit the real life
ROUNDS = 10  # at most, of a search for versions that fit
STARTS = 2  # searches that know nothing of each other
LEARN, TAILS = 10, 5  # versions for each free unknown that a round learns from, and degrees of freedom of its draws
WHOLE = 0.1  # share of versions always drawn from the whole range, so that a search rules nothing out for good
SHOWN = 60  # branching lives kept for plots
ROUTES = 24  # combinations of choices on the map; with more, only those that differ from the real life in one choice
LEVELS, FLYING = 48, 6  # height of the map, and lives drawn on it for each version of the unknowns


def spots(sources):
    """Equally likely points for this many independent normal sources, one row each: mean 0 and deviation 1."""
    if sources == 2:
        count, stride = LATTICE
        i = np.arange(count)
        where = np.stack([i, i * stride % count], axis=1)
    else:
        count = BENDS.get(sources, 3)
        where = np.array(list(itertools.product(range(count), repeat=sources)), dtype=int).reshape(count**sources, sources)
    points = runner.stats.norm.ppf((np.arange(count) + 0.5) / count)[where]
    if sources == 2:  # a lattice alone leaves the two slightly correlated, and then they would no longer be independent luck
        size, turn = np.linalg.eigh(points.T @ points / count)
        points = points @ turn @ np.diag(size**-0.5) @ turn.T
    return points / points.std(0)


class Read(runner.Tracked):
    """The unknowns, noting which of them a model looks at. Going through all of them counts as looking at each."""

    def everything(self):
        self.read.update(dict.keys(self))
        return dict(self.raw())

    def raw(self):
        return zip(dict.keys(self), dict.values(self), strict=True)

    def __iter__(self):
        return iter(self.everything())

    def keys(self):
        return self.everything().keys()

    def values(self):
        return self.everything().values()

    def items(self):
        return self.everything().items()

    def copy(self):
        return self.everything()

    def __contains__(self, key):
        self.read.add(key)
        return super().__contains__(key)


class Life:
    def __init__(self, job, base):
        self.job, self.model = job, runner.load_model(os.path.join(base, job["model"]))
        self.data = {k: runner.load_csv(os.path.join(base, v)) for k, v in job.get("data", {}).items()}
        self.times = np.array(job["times"], dtype=float)
        self.steps = len(self.times) - 1
        self.states = list(job["states"])
        self.axes = [np.linspace(s["low"], s["high"], s["points"]) for s in job["states"].values()]
        self.sorted_out, self.recorded = {}, {}
        self.points = int(np.prod([len(a) for a in self.axes]))
        self.largest = LARGEST * job.get("finer", 1)  # how many times the usual work may go into a finer grid
        if self.points > LARGEST:
            raise ValueError(f"the grid has more than {LARGEST:,} points; use fewer states or coarser ones")
        self.failures = {f["name"]: f["time"] for f in job["failures"]}
        self.decisions = {}
        for d in sorted(job["decisions"], key=lambda d: d["time"]):
            k = self.index(d["time"])
            if k >= self.steps:
                raise ValueError(f"decision {d['name']} is at the very end, so it cannot change anything")
            if k in self.decisions:
                raise ValueError(f"decisions {self.decisions[k]['name']} and {d['name']} fall in the same step; merge them")
            if d["real"] not in d["options"]:  # it may be the only option: then the moment happens, but nothing could be decided
                raise ValueError(f"decision {d['name']} does not list the real option")
            self.decisions[k] = d
        self.facts = {}
        for f in job["facts"]:
            if f["state"] not in self.states:
                raise ValueError(f"fact about {f['state']}, which is not a state")
            self.facts.setdefault(self.index(f["time"]), []).append(f)

    def refine(self, p):
        """Halve the cells of the grid, state by state in the order given, as far as the limits allow. Old points stay points."""
        pieces = max(len(list(self.nodes(k, p))) for k in range(self.steps))
        views = 2 if self.job.get("suggested") else 1
        most = min(self.largest // pieces, DISK // (4 * views * len(self.failures) * self.job.get("solves", 60) * (self.steps + 1)))
        for i, axis in enumerate(self.axes):
            if (points := self.points // len(axis) * (2 * len(axis) - 1)) <= most:
                self.points = points
                self.axes[i] = np.linspace(axis[0], axis[-1], 2 * len(axis) - 1)

    def index(self, time):
        if not self.times[0] - 1e-6 <= time <= self.times[-1] + 1e-6:
            raise ValueError(f"{time:g} lies outside the simulated time")
        return int(np.argmin(np.abs(self.times - time)))

    def known(self, k):
        """The data as far as they were dated by then. Undated data are always known."""
        if k not in self.sorted_out:
            columns, cut = self.job.get("time_columns", {}), {}
            for name, table in self.data.items():
                keep = table[columns[name]] <= self.times[k] + 1e-6 if columns.get(name) else slice(None)
                cut[name] = {c: v[keep] for c, v in table.items()}
            self.sorted_out[k] = cut
        return {name: dict(table) for name, table in self.sorted_out[k].items()}

    def versions(self, seed, n):
        return self.placed(runner.stream(seed, 1).standard_normal((n, len(self.job["parameters"]))))

    def placed(self, z):
        """Versions of the unknowns for independent standard normal numbers, one row each."""
        p = runner.placed(z, self.job["parameters"], self.job.get("correlations", []))
        return [{name: float(v[i]) for name, v in p.items()} for i in range(len(z))]

    def begin(self, p, n):
        got = self.model.start(dict(p), self.known(0))
        return self.tidy(got, n, "start")

    def tidy(self, got, n, where):
        if set(got) != set(self.states):
            raise ValueError(f"{where}() returned {sorted(got)}, expected {sorted(self.states)}")
        out = {}
        for name in self.states:
            value = np.array(np.broadcast_to(np.asarray(got[name], dtype=float), (n,)))
            if not np.isfinite(value).all():
                raise ValueError(f"{where}(): {name} contains NaN or infinity")
            out[name] = value
        return out

    def chances(self, k, p):
        sources = self.model.luck(float(self.times[k]), dict(p), self.known(k))
        for name, (kind, *numbers) in sources.items():
            bad = kind not in ("normal", "event") or not np.isfinite(numbers).all()
            if bad or (kind == "event" and not 0 <= numbers[0] <= 1) or (kind == "normal" and numbers[1] < 0):
                raise ValueError(f"luck(): {name} must be ('normal', mean, sd) or ('event', chance from 0 to 1)")
        return sources

    def nodes(self, k, p):
        """Every combination of luck in this step that the solver looks at, with its probability."""
        sources = self.chances(k, p)
        events = [(name, numbers[0]) for name, (kind, *numbers) in sources.items() if kind == "event"]
        normal = [(name, *numbers) for name, (kind, *numbers) in sources.items() if kind == "normal"]
        bends = spots(len(normal))
        if (work := self.points * len(bends) * 2 ** len(events)) > self.largest:
            raise ValueError(f"grid points times combinations of luck are {work:,}, at most {self.largest:,}; use fewer points or sources")
        for happens in itertools.product((1.0, 0.0), repeat=len(events)):
            chance = float(np.prod([q if yes else 1 - q for yes, (_, q) in zip(happens, events, strict=True)]))
            if chance > 0:
                fixed = {name: yes for yes, (name, _) in zip(happens, events, strict=True)}
                for bend in bends:
                    yield fixed | {name: mean + sd * z for z, (name, mean, sd) in zip(bend, normal, strict=True)}, chance / len(bends)

    def sample(self, k, p, rng, n):
        return {
            name: (rng.random(n) < numbers[0]).astype(float) if kind == "event" else rng.normal(numbers[0], numbers[1], n)
            for name, (kind, *numbers) in self.chances(k, p).items()
        }

    def lived(self, k, p, rng, n):
        """Luck for the real life: what history recorded, and chance for the rest. Also how likely the recorded part was."""
        luck, likely = self.sample(k, p, rng, n), 1.0
        if not hasattr(self.model, "seen"):
            return luck, likely
        sources = self.chances(k, p)
        t, dt = float(self.times[k]), float(self.times[k + 1] - self.times[k])
        for name, value in self.history(k, t, dt, p).items():
            if name not in sources:
                raise ValueError(f"seen(): {name} is not a source of luck")
            if value is None or not np.isfinite(value):
                continue  # not recorded for this step
            kind, *numbers = sources[name]
            if kind == "event":
                likely *= numbers[0] if value else 1 - numbers[0]
            elif numbers[1] > 0:
                likely *= np.exp(-0.5 * ((value - numbers[0]) / numbers[1]) ** 2) / numbers[1]
            luck[name] = np.full(n, float(value))
        return luck, float(likely)

    def history(self, k, t, dt, p):
        """What seen() says. It often reads tables, so an answer is kept for all versions alike in what it looked at."""
        for looked_at, answer in self.recorded.setdefault(k, []):
            if all(p.get(name) == value for name, value in looked_at):
                return answer
        noted = Read(p)
        answer = dict(self.model.seen(t, dt, noted, self.data))
        if len(self.recorded[k]) < 20:  # if every version differs, keeping them only costs time
            self.recorded[k].append(([(name, p.get(name)) for name in noted.read], answer))
        return answer

    def move(self, k, state, choice, luck, p):
        n = len(state[self.states[0]])
        luck = {name: np.broadcast_to(v, (n,)) for name, v in luck.items()}
        dt = float(self.times[k + 1] - self.times[k])
        got = self.model.step(float(self.times[k]), dt, {s: v.copy() for s, v in state.items()}, choice, luck, dict(p), self.known(k))
        return self.tidy(got, n, "step")

    def fails(self, state, p):
        got = self.model.failed({s: v.copy() for s, v in state.items()}, dict(p))
        if missing := set(self.failures) - set(got):
            raise ValueError(f"failed() says nothing about {', '.join(sorted(missing))}")
        n = len(state[self.states[0]])
        return {name: np.array(np.broadcast_to(np.asarray(got[name], dtype=bool), (n,))) for name in self.failures}

    # --- The backward part ---

    def look(self, values, state):
        """V between grid points. A state outside the grid is treated like the nearest one on it.

        The solver spends most of its time here. An axis on which every state sits exactly on the grid, such as a yes/no
        switch, needs no interpolation; skipping those makes this much faster than SciPy's map_coordinates.
        """
        flat, at, between, stride = values.ravel(), 0, [], values.size
        for s, a in zip(self.states, self.axes, strict=True):
            stride //= len(a)
            where = (np.clip(state[s], a[0], a[-1]) - a[0]) / (a[1] - a[0])
            low = np.minimum(where.astype(np.int64), len(a) - 2)
            at, share = at + low * stride, where - low
            if ((share == 0) | (share == 1)).all():
                at = at + share.astype(np.int64) * stride
            else:
                between.append((stride, share))

        def mix(at, axes):
            if not axes:
                return flat[at]
            (stride, share), *rest = axes
            below = mix(at, rest)
            return below + share * (mix(at + stride, rest) - below)

        return mix(at, between)

    def ahead(self, k, state, option, p, after, failure):
        """Q: the chance of the failure if this option is taken now and every later choice is the best one."""
        n, total, nodes = len(state[self.states[0]]), 0.0, list(self.nodes(k, p))
        some = max(1, TOGETHER // max(n, 1))
        for first in range(0, len(nodes), some):
            part = nodes[first : first + some]
            many, luck = state, part[0][0]
            if len(part) > 1:
                many = {s: np.tile(v, len(part)) for s, v in state.items()}
                luck = {name: np.repeat([values[name] for values, _ in part], n) for name in luck}
            new = self.move(k, many, option, luck, p)
            risk = np.where(self.fails(new, p)[failure], 1.0, self.look(after, new)).reshape(len(part), n)
            for (_, chance), row in zip(part, risk, strict=True):
                total = total + chance * row
        return total

    def without(self, options):
        """The same life when some options do not count. The real choices always do."""
        other = copy.copy(self)
        other.decisions = {k: d | {"options": [o for o in d["options"] if o not in options or o == d["real"]]} for k, d in self.decisions.items()}
        return other

    def solve(self, p, failure, known=None):
        """V at every moment, from the last to the first. `known`: V of another view of this life, reused where it is the same."""
        mesh = np.meshgrid(*self.axes, indexing="ij")
        state = {s: m.ravel() for s, m in zip(self.states, mesh, strict=True)}
        values = [np.zeros(mesh[0].shape)]
        same = self.steps
        if known:
            view, solved = known
            same = max([k for k, d in self.decisions.items() if d != view.decisions[k]], default=-1) + 1
            values = solved[same:][::-1]
        for k in range(min(self.steps, same) - 1, -1, -1):
            options = self.decisions[k]["options"] if k in self.decisions else [None]
            best = np.min([self.ahead(k, state, o, p, values[-1], failure) for o in options], axis=0)
            values.append(best.reshape(mesh[0].shape))
        return values[::-1]

    # --- The real life ---

    def real(self, k):
        return self.decisions[k]["real"] if k in self.decisions else None

    def follow(self, p, rng, n, tolerance, solved=None):
        """Lives that make the real choices and go like the facts say (a particle filter).

        Returns how well this version of the unknowns explains the real life, as a logarithm because many facts multiply to
        very small numbers, and, if V is given, the ledger of every life.
        """
        state = self.begin(p, n)
        gone = self.fails(state, p)
        evidence, weight = 0.0, np.ones(n)
        kept = {"path": [state], "gone": [gone]}
        if solved:
            kept["value"], kept["cost"] = [], []
        for k in range(self.steps + 1):
            if k:
                luck, likely = self.lived(k - 1, p, rng, n)
                weight = weight * likely
                state = self.move(k - 1, state, self.real(k - 1), luck, p)
                gone = {f: gone[f] | v for f, v in self.fails(state, p).items()}
                kept["path"].append(state)
                kept["gone"].append(gone)
            for f in self.facts.get(k, []):
                off = 0.5 * ((state[f["state"]] - f["value"]) / tolerance[f["state"], f["time"]]) ** 2
                nearest = off[weight > 0].min(initial=np.inf)
                if nearest < np.inf:  # taken out of the weights, which would all become zero if no life is near
                    weight, evidence = weight * np.exp(nearest - off), evidence - nearest
            for f, when in self.failures.items():
                if self.times[k] < when - WINDOW:
                    weight = weight * ~gone[f]
                elif self.times[k] >= min(when + WINDOW, self.times[-1]) - 1e-9:
                    weight = weight * gone[f]
            if solved:
                value, cost = {}, {}
                for f in self.failures:
                    if k in self.decisions:
                        q = [self.ahead(k, state, o, p, solved[f][k + 1], f) for o in self.decisions[k]["options"]]
                        now, mine = np.min(q, axis=0), q[self.decisions[k]["options"].index(self.real(k))]
                        cost[f] = np.where(gone[f], 0.0, mine - now)
                        cost[f, "options"] = np.array(q).T
                    else:
                        now = self.look(solved[f][k], state) if k < self.steps else np.zeros(n)
                    value[f] = np.where(gone[f], 1.0, now)
                kept["value"].append(value)
                kept["cost"].append(cost)
            total = weight.sum()
            if total <= 0:
                return -np.inf, None
            if total**2 / (weight**2).sum() < n / 2 or k == self.steps:
                evidence += float(np.log(total / n))
                picks = np.searchsorted(np.cumsum(weight) / total, (np.arange(n) + rng.random()) / n).clip(max=n - 1)
                kept = {name: [{key: v[picks] for key, v in moment.items()} for moment in moments] for name, moments in kept.items()}
                state, gone, weight = kept["path"][-1], kept["gone"][-1], np.ones(n)
        return evidence, kept

    def branch(self, k, p, state, option, solved, failure, rng):
        """New lives from the real position at a decision: this option, then the best choices. Also tests the solver."""
        n = len(state[self.states[0]])
        gone, path = np.zeros(n, dtype=bool), [state]
        for j in range(k, self.steps):
            if j == k:
                picked = {option: np.ones(n, dtype=bool)}
            elif j in self.decisions:
                options = self.decisions[j]["options"]
                best = np.argmin([self.ahead(j, state, o, p, solved[failure][j + 1], failure) for o in options], axis=0)
                picked = {o: best == i for i, o in enumerate(options)}
            else:
                picked = {None: np.ones(n, dtype=bool)}
            luck, new = self.sample(j, p, rng, n), {s: np.empty(n) for s in self.states}
            for choice, who in picked.items():
                if who.any():
                    moved = self.move(j, {s: v[who] for s, v in state.items()}, choice, {s: v[who] for s, v in luck.items()}, p)
                    for s in self.states:
                        new[s][who] = moved[s]
            state = new
            gone = gone | self.fails(state, p)[failure]
            path.append(state)
        return float(gone.mean()), path


    # --- The map ---

    def routes(self):
        """Combinations of choices, the real one first."""
        real = {k: d["real"] for k, d in self.decisions.items()}
        every = [dict(zip(self.decisions, mix, strict=True)) for mix in itertools.product(*(d["options"] for d in self.decisions.values()))]
        if len(every) > ROUTES:
            every = [real | {k: o} for k, d in self.decisions.items() for o in d["options"] if o != d["real"]]
        return [real, *(route for route in every if route != real)]

    def zone(self, p, solved, failure, states, first=0):
        """The risk at every height around lives that are in `states` one moment after another, from moment `first`.

        The height is the first state. The other states are those that these lives really have at that moment.
        """
        name, axis = self.states[0], self.axes[0]
        height, gone, slices = np.linspace(axis[0], axis[-1], LEVELS), False, []
        for k, state in enumerate(states, first):
            gone = gone | self.fails(state, p)[failure]
            around = np.argsort(gone, kind="stable")[:FLYING]  # lives that go on, as far as there are any
            spot = {s: np.repeat(v[around], LEVELS) for s, v in state.items()} | {name: np.tile(height, len(around))}
            v = np.where(self.fails(spot, p)[failure], 1.0, self.look(solved[k], spot))
            slices.append(v.reshape(len(around), LEVELS).mean(0))
        return np.round(np.array(slices) * 255)

    def fly(self, p, solved, failure, key, n):
        """Lives that start over on every route under the same luck, and the zone around them."""
        name, axis = self.states[0], self.axes[0]
        share, risk, lives, ends = [], [], [], []
        for route in self.routes():
            rng = runner.stream(key, 0)
            state = self.begin(p, n)
            gone = self.fails(state, p)[failure]
            end, states = np.where(gone, 0, 255), [state]
            for k in range(1, self.steps + 1):
                state = self.move(k - 1, state, route.get(k - 1), self.sample(k - 1, p, rng, n), p)
                now = self.fails(state, p)[failure] & ~gone
                end[now], gone = k, gone | now
                states.append(state)
            share.append(float(gone.mean()))
            risk.append(self.zone(p, solved, failure, states))
            lives.append(np.round((np.array([s[name][:FLYING] for s in states]).T.clip(axis[0], axis[-1]) - axis[0]) / (axis[-1] - axis[0]) * 255))
            ends.append(end[:FLYING])
        return {"share": share, "risk": np.array(risk, np.uint8), "lives": np.array(lives, np.uint8), "ends": np.array(ends, np.uint8)}


def spans(life, versions, rng_seed):
    """Facts against lives simulated without them. Also settles how close a match must be."""
    lives = []
    for i, p in enumerate(versions):
        rng, state, path = runner.stream(rng_seed, 2, i), life.begin(p, 20), []
        for k in range(life.steps + 1):
            path.append(state)
            if k < life.steps:
                state = life.move(k, state, life.real(k), life.lived(k, p, rng, 20)[0], p)
        lives.append(path)
    spread = {}
    for s in life.states:
        spread[s] = {}
        for k in sorted({round(i * life.steps / 6) for i in range(7)}):
            values = np.concatenate([path[k][s] for path in lives])
            spread[s][f"{life.times[k]:.2f}"] = [float(f"{v:.5g}") for v in np.quantile(values, [0.05, 0.5, 0.95])]
    checks, tolerance = [], {}
    for k, facts in sorted(life.facts.items()):
        for f in facts:
            values = np.concatenate([path[k][f["state"]] for path in lives])
            low, high = (float(v) for v in np.quantile(values, [0.05, 0.95]))
            # How precisely the person knows it, if they said so
            near = f.get("tolerance") or max(runner.ALIKE * (high - low), runner.ROUNDED * abs(f["value"]), 1e-9)
            tolerance[f["state"], f["time"]] = near
            checks.append({**f, "low": low, "high": high, "share": float((values < f["value"]).mean()), "tolerance": near})
    return checks, tolerance, spread


def average(x, w):
    return float((x * w).sum() / w.sum())


def quantile(x, w, q):
    order = np.argsort(x)
    return float(x[order][np.searchsorted(np.cumsum(w[order]) / w.sum(), q).clip(max=len(x) - 1)])


def ledger(life, failure, found):
    """One failure over all matching lives. `found`: (weight, kept, branches) for each version of the unknowns."""
    n = len(found[0][1]["path"][0][life.states[0]])
    w = np.concatenate([np.full(n, weight / n) for weight, _, _ in found])

    def gather(name, k, key=failure):
        return np.concatenate([kept[name][k][key] for _, kept, _ in found])

    value = np.array([gather("value", k) for k in range(life.steps + 1)])
    # A life that never failed within the window was already dropped, so every one ends at 1
    ks = [k for k in life.decisions if life.times[k] < life.failures[failure]]
    costs = np.array([gather("cost", k) for k in ks]).reshape(len(ks), len(w))
    change = np.diff(value, axis=0)
    rows, last = [], 0
    for i, k in enumerate(ks):
        d = life.decisions[k]
        if k > last:
            rows.append({"kind": "luck", "from": float(life.times[last]), "to": float(life.times[k]),
                         "change": average(change[last:k].sum(0) - (costs[i - 1] if i else 0), w)})  # fmt: skip
        options, chance = [], gather("cost", k, (failure, "options"))
        still = ~gather("gone", k)
        for j, name in enumerate(d["options"]):
            seen = [(weight * (~kept["gone"][k][failure]).mean(), branches[failure, k, name][0]) for weight, kept, branches in found]
            options.append({"name": name, "chance": average(chance[still, j], w[still]),
                            "simulated": average(np.array([x for _, x in seen]), np.array([x for x, _ in seen]))})  # fmt: skip
        costliest = (costs.argmax(0) == i) & (costs[i] >= MISTAKE)
        rows.append({
            "kind": "decision", "name": d["name"], "time": float(life.times[k]), "real": d["real"],
            "before": average(value[k], w), "change": average(costs[i], w),
            "low": quantile(costs[i], w, 0.05), "high": quantile(costs[i], w, 0.95),
            "mistake": average(costs[i] >= MISTAKE, w), "costliest": average(costliest, w),
            "blamed": average(costs[i], w * costliest) if (w * costliest).any() else None,  # its cost in the lives where it is the costliest
            "first": average((costs[i] >= MISTAKE) & (costs[:i] < MISTAKE).all(0), w), "options": options,
        })  # fmt: skip
        last = k
    rows.append({"kind": "luck", "from": float(life.times[last]), "to": float(life.times[-1]),
                 "change": average(change[last:].sum(0) - (costs[-1] if ks else 0), w)})  # fmt: skip
    return {
        "failure": failure, "time": life.failures[failure], "start": average(value[0], w),
        "risk": [{"mean": average(v, w), "low": quantile(v, w, 0.05), "high": quantile(v, w, 0.95)} for v in value],
        "rows": rows, "no_mistake": average((costs < MISTAKE).all(0), w) if ks else 1.0,
    }  # fmt: skip


def passed(failure, times, level):
    """When the average risk of a ledger rose above the level for good, and by which decision, if by one.

    Not a share of versions above the level: many lie close to it, so that share jumps when a model changes a little.
    None if only the failure itself did it, which includes the matching lives that fail a little before the real one.
    """
    chosen = {r["time"]: r for r in failure["rows"] if r["kind"] == "decision"}
    moments = []
    for t, risk in zip(times, failure["risk"], strict=True):
        moments.append((t, risk["mean"], None))
        if t in chosen:
            moments.append((t, chosen[t]["before"] + chosen[t]["change"], chosen[t]["name"]))
    k = len(moments)
    while k and moments[k - 1][1] >= level:
        k -= 1
    if k == len(moments):
        return None
    time, after, decision = moments[k]
    if k and decision is None and time > failure["time"] - WINDOW - 1e-6:
        return None
    return {"time": time, "decision": decision, "before": moments[k - 1][1] if k else None, "after": after}


def effective(logs):
    """How many equally good versions these are worth, given the logarithm of each one's weight."""
    if not len(logs) or np.max(logs) == -np.inf:
        return 0.0
    w = np.exp(logs - np.max(logs))
    return float(w.sum() ** 2 / (w**2).sum())


def search(fit, size, d, rng):
    """Versions that fit, found in rounds (population Monte Carlo), for when hardly any drawn blindly does.

    Each round draws near the versions that fitted best so far, first by a loose standard and then a stricter one. A
    version weighs its fit times how likely it was before over how likely all rounds together were to draw it, so
    searching does not favour what it finds. Works on `d` independent standard normal numbers, one for each free unknown.
    """
    def near(x, middle, root):  # heavier tails than a normal curve, so that no region near a find is forgotten
        far = (np.linalg.solve(root, (x - middle).T) ** 2).sum(0)
        return ROOM - np.log(np.diag(root)).sum() - 0.5 * (TAILS + d) * np.log1p(far / TAILS)

    ROOM = float(runner.stats.multivariate_t.logpdf(np.zeros(d), np.zeros(d), np.eye(d), TAILS))
    x, explained, rounds, trail, strict = np.zeros((0, d)), np.zeros(0), [], [], 0.0
    while True:
        many = rng.standard_normal((size, d))
        if rounds:
            wide = np.sqrt(TAILS / rng.chisquare(TAILS, (size, 1)))
            many = np.where(rng.random((size, 1)) < WHOLE, many, rounds[-1][0] + many * wide @ rounds[-1][1].T)
        x, explained = np.concatenate([x, many]), np.concatenate([explained, fit(many, len(trail))])
        before = -0.5 * (x**2).sum(1) - 0.5 * d * np.log(2 * np.pi)
        shares = [before + np.log((1 + WHOLE * len(rounds)) / (1 + len(rounds)))]
        shares += [near(x, *r) + np.log((1 - WHOLE) / (1 + len(rounds))) for r in rounds]
        drawn = np.logaddexp.reduce(shares)
        possible = explained > -np.inf
        loose = np.where(possible, explained, 0)

        def weights(strict):
            return np.where(possible, strict * loose + before - drawn, -np.inf)  # noqa: B023

        trail.append(effective(weights(1)))
        if len(trail) > ROUNDS or trail[-1] > size or not possible.any():
            return x, weights(1) - np.log(len(x)), trail
        low, strict = 0.0, 1.0  # as strict as still leaves enough versions to learn from
        enough = min(max(LEARN * d, size / 10), effective(weights(0)))
        if effective(weights(1)) < enough:
            for _ in range(30):
                half = (low + strict) / 2
                low, strict = (half, strict) if effective(weights(half)) > enough else (low, half)
            strict = low
        w = np.exp(weights(strict) - weights(strict).max())
        w /= w.sum()
        middle = w @ x
        cover = (x - middle).T @ ((x - middle) * w[:, None])
        cover = 0.9 * cover + 0.1 * np.diag(np.diag(cover)) + 1e-4 * np.eye(d)
        rounds.append((middle, np.linalg.cholesky(cover)))


def prepare(job, base, known=None):
    """Everything before the solver: which versions of the unknowns fit the real life. `known`: that answer, if already found."""
    life, seed = Life(job, base), [job["seed"]]
    tries, solves, lives = job.get("versions", 2000), job.get("solves", 60), job.get("lives", 400)
    versions = life.versions([*seed, 1], tries)
    if job.get("finer"):
        life.refine(versions[0])
    checks, tolerance, spread = spans(life, versions[:200], [*seed, 2])
    free = [i for i, p in enumerate(job["parameters"]) if p["distribution"]["family"] != "fixed"]

    def fit(versions, *key):
        parts = [range(k, len(versions), 40) for k in range(min(40, len(versions)))]
        logs = np.zeros(len(versions))
        tasks = [lambda r=r: [life.follow(versions[i], runner.stream([*seed, 3, *key], i), lives, tolerance)[0] for i in r] for r in parts]
        for rows, got in zip(parts, runner.spread(tasks), strict=True):
            logs[list(rows)] = got
        return logs

    if known is None:
        logs = fit(versions)
        known = {"logs": logs, "start": np.zeros(tries, int), "at_first": effective(logs), "trail": []}
        if free and effective(logs) < max(FEWEST_VERSIONS, solves):
            def near(start):
                def place(x):
                    z = np.zeros((len(x), len(job["parameters"])))
                    z[:, free] = x
                    return life.placed(z)

                x, logs, trail = search(lambda x, number: fit(place(x), start + 1, number), tries // 3, len(free), runner.stream([*seed, 7], start))
                return place(x), logs, trail

            found = [near(start) for start in range(STARTS)]
            if effective(np.concatenate([f[1] for f in found])) > effective(logs):
                versions = [v for f in found for v in f[0]]
                known = {"logs": np.concatenate([f[1] for f in found]), "start": np.repeat(range(STARTS), [len(f[0]) for f in found]),
                         "at_first": effective(logs), "trail": [f[2] for f in found]}  # fmt: skip
        known["versions"] = np.array([list(v.values()) for v in versions])
    names = [p["name"] for p in job["parameters"]]
    versions = [dict(zip(names, map(float, row), strict=True)) for row in known["versions"]]
    logs, start, unknown = known["logs"], known["start"], bool(free)
    worth = effective(logs)
    searched = {"at_first": float(known["at_first"]), "rounds": [list(map(float, t)) for t in known["trail"]], "apart": None}
    result = {"seed": job["seed"], "times": life.times.tolist(), "tried": len(versions), "fitting": worth, "facts": checks, "spread": spread,
              "search": searched if len(known["trail"]) else None,
              "problem": None, "failures": [], "branches": [], "outside": {}, "solver_gap": None}  # fmt: skip
    if worth == 0 or (unknown and worth < FEWEST_VERSIONS):
        result["problem"] = (
            f"Of {len(versions):,} versions of what is unknown, only about {worth:.0f} produce a life like the real one; "
            f"{FEWEST_VERSIONS} are needed. Either the model does not describe this life well, or it was a rare one."
        )
        return result, None
    evidence = np.exp(logs - logs.max())
    rng = runner.stream([*seed, 4])
    chosen, often = [], []
    for one in np.unique(start):  # each search gets as many solves, so that their answers can be compared
        mine, count = np.where(start == one, evidence, 0), solves // len(np.unique(start))
        if not mine.any():
            continue
        picks = np.searchsorted(np.cumsum(mine) / mine.sum(), (np.arange(count) + rng.random()) / count)
        picks, times = np.unique(picks.clip(max=len(versions) - 1), return_counts=True)
        chosen.append(picks)
        often.append(times * (mine.sum() / evidence.sum() * solves / count))
    chosen, often = np.concatenate(chosen), np.concatenate(often)
    if not unknown:
        chosen, often = chosen[:1], often.sum(keepdims=True)

    views = {"all": life}
    if any(o in job.get("suggested", []) and o != d["real"] for d in life.decisions.values() for o in d["options"]):
        views["own"] = life.without(job["suggested"])

    return result, types.SimpleNamespace(
        life=life, seed=seed, lives=lives, versions=versions, tolerance=tolerance, known=known, start=start, unknown=unknown, rng=rng,
        chosen=chosen, often=often, views=views,
    )  # fmt: skip


def run(job, base, known=None, solved_at=None):
    """`solved_at`: gives V for a view, a failure and a row of the chosen versions, if the GPU has found it already."""
    result, ready = prepare(job, base, known)
    if not ready:
        return result
    life, seed, lives, versions, tolerance = ready.life, ready.seed, ready.lives, ready.versions, ready.tolerance
    unknown, rng, chosen, often, views = ready.unknown, ready.rng, ready.chosen, ready.often, ready.views

    def study(row, i):
        p, seen, out = versions[i], {}, {}
        for name, view in views.items():
            luck = runner.stream([*seed, 5], i)
            if solved_at:
                solved = {f: solved_at(name, f, row) for f in view.failures}
            else:
                solved = {f: view.solve(p, f, (life, seen[f]) if seen else None) for f in view.failures}
                seen = seen or solved
            kept = view.follow(p, luck, lives if unknown else lives * 10, tolerance, solved)[1]
            if kept is None:
                return None
            branches = {}
            for f, k in itertools.product(view.failures, view.decisions):
                start = {s: v[~kept["gone"][k][f]] for s, v in kept["path"][k].items()}
                for option in view.decisions[k]["options"]:
                    if not len(start[view.states[0]]):
                        branches[f, k, option] = (1.0, None)
                        continue
                    share, path = view.branch(k, p, start, option, solved, f, luck)
                    few = [{s: v[: SHOWN if not unknown else 3] for s, v in moment.items()} for moment in path]
                    branches[f, k, option] = (share, few)
            maps = {f: view.fly(p, solved[f], f, [*seed, 6, i], 200) for f in view.failures} if job.get("map") else {}
            for f, told in maps.items():
                told["near"] = view.zone(p, solved[f], f, kept["path"]).astype(np.uint8)
                told["beyond"] = {
                    (k, o): view.zone(p, solved[f], f, few, k) for (g, k, o), (_, few) in branches.items()
                    if g == f and few and o != view.decisions[k]["real"]
                }  # fmt: skip
            out[name] = kept, branches, maps
        return out

    got = runner.spread([lambda row=row, i=i: study(row, i) for row, i in enumerate(chosen)])
    found = [(i, float(c), g) for i, c, g in zip(chosen, often, got, strict=True) if g]
    if not found:
        result["problem"] = "No simulated life went like the real one."
        return result
    for fact in result["facts"]:  # how closely the lives that count follow it, for whoever checks the model
        k, w = life.index(fact["time"]), np.concatenate([np.full(lives if unknown else lives * 10, c) for _, c, _ in found])
        fact["matched"] = average(np.concatenate([g["all"][0]["path"][k][fact["state"]] for _, _, g in found]), w)
    names = [q["name"] for q in job["parameters"] if q["distribution"]["family"] != "fixed"]
    known = np.array([[versions[i][q] for q in names] for i, _, _ in found])
    for name, view in views.items():
        told = summary(view, [(c, *g[name]) for _, c, g in found], rng, names, known, bool(job.get("map")))
        if name == "all":
            result |= told
        else:
            result[name] = told
    if result["search"]:
        groups = [[(c, i, g) for i, c, g in found if ready.start[i] == one] for one in range(STARTS)]
        if all(groups):
            result["search"]["apart"] = max(
                apart([ledger(view, f, [(c, *g[name][:2]) for c, _, g in group]) for group in groups])
                for name, view in views.items() for f in view.failures
            )  # fmt: skip
    return result


def apart(ledgers):
    """How far the shares of the costliest mistake, or of none, differ between two answers to the same question."""
    one, two = ([r["costliest"] for r in told["rows"] if r["kind"] == "decision"] + [told["no_mistake"]] for told in ledgers)
    return float(np.abs(np.subtract(one, two)).max())


def plan(job, base):
    """Everything up to the solver, whose work is written down for the GPU. If that is not possible, the reason is printed."""
    result, ready = prepare(job, base)
    if not ready:
        return result
    told = {k: ready.known.pop(k) for k in ("at_first", "trail")}
    np.savez(os.path.join(base, "fits.npz"), told=json.dumps(told), **ready.known)
    sets = [(view, f) for view in ready.views.values() for f in view.failures]
    if reason := write_shaders(sets, [ready.versions[i] for i in ready.chosen], base):
        print("Not on the GPU:", reason)
    return None


def write_shaders(sets, versions, base):
    """plan.json and plan.npz for gpu.py: V for every pair of a view and a failure, and every version. Or why that cannot be."""
    shader, life = beside("shader"), sets[0][0]
    if (size := 4 * len(sets) * len(versions) * (life.steps + 1) * life.points) > DISK:
        return f"V would take {size / 1e9:.0f} GB"

    def write(p):
        try:
            return [[(k, o, *shader.record(view, k, p, option, f, spots))
                     for k in range(life.steps) for o, option in enumerate(view.decisions[k]["options"] if k in view.decisions else [None])]
                    for view, f in sets]  # fmt: skip
        except Exception as exc:  # whatever it is, the processor will either manage or report it properly
            return f"{type(exc).__name__}: {exc}"

    got = runner.spread([lambda p=p: write(p) for p in versions])
    if refused := [g for g in got if isinstance(g, str)]:
        return refused[0]
    shaders, constants, work = {}, [], [[] for _ in sets]
    for row, version in enumerate(got):
        for lines, passes in zip(work, version, strict=True):
            for k, o, text, numbers, normals in passes:
                lines.append((k, o, row, shaders.setdefault((text, normals), len(shaders)), len(constants)))
                constants += numbers
    normals = [n for _, n in shaders]
    np.savez(os.path.join(base, "plan.npz"), grid=np.concatenate(life.axes), constants=np.array(constants, float),
             **{f"spots-{n}": spots(n) for n in set(normals)}, **{f"work-{i}": np.array(w, np.uint32) for i, w in enumerate(work)})  # fmt: skip
    with open(os.path.join(base, "plan.json"), "w") as handle:
        json.dump({"shape": [life.steps + 1, *map(len, life.axes)], "versions": len(versions), "solves": len(sets),
                   "groups": -(-life.points // shader.GROUP), "shaders": [text for text, _ in shaders], "normals": normals}, handle)  # fmt: skip
    return None


def solved(job, base):
    """The result, with V from the GPU."""
    names = ["all", "own"]
    failures = [f["name"] for f in job["failures"]]
    files = [np.load(path, mmap_mode="r") if os.path.exists(path := os.path.join(base, f"solved-{i}.npy")) else None
             for i in range(len(names) * len(failures))]  # fmt: skip
    known = dict(np.load(os.path.join(base, "fits.npz")))
    known |= json.loads(str(known.pop("told")))
    return run(job, base, known, lambda view, f, row: list(files[names.index(view) * len(failures) + failures.index(f)][row]))


def summary(life, found, rng, names, known, mapped):
    """What a set of matching lives says, for one view of which options count."""
    result = {"failures": [ledger(life, f, [g[:3] for g in found]) for f in life.failures], "branches": [], "outside": {}, "problem": None}
    gaps = [abs(o["chance"] - o["simulated"]) for f in result["failures"] for r in f["rows"] for o in r.get("options", [])]
    result["solver_gap"] = max(gaps, default=0.0)
    paths = {s: np.concatenate([[m[s] for m in kept["path"]] for _, kept, *_ in found], axis=1) for s in life.states}
    # Only while some failure is still to come; afterwards the grid no longer matters
    alive = np.concatenate([[~np.all(list(m.values()), axis=0) for m in kept["gone"]] for _, kept, *_ in found], axis=1)
    for s, axis in zip(life.states, life.axes, strict=True):
        result["outside"][s] = float(((paths[s] < axis[0]) | (paths[s] > axis[-1]))[alive].mean())
    some = rng.permutation(paths[life.states[0]].shape[1])[:SHOWN]
    result["real"] = {s: np.round(v[:, some].T, 4).tolist() for s, v in paths.items()}
    for f, k in itertools.product(life.failures, life.decisions):
        for option in life.decisions[k]["options"]:
            few = [b[f, k, option][1] for _, _, b, _ in found if b[f, k, option][1]]
            lines = {s: np.concatenate([[m[s] for m in path] for path in few], axis=1).T[:SHOWN] for s in life.states} if few else {}
            result["branches"].append({"failure": f, "decision": life.decisions[k]["name"], "option": option, "from": k,
                                       "paths": {s: np.round(v, 4).tolist() for s, v in lines.items()}})  # fmt: skip
    if result["solver_gap"] > MISTAKE:
        result["coarse"] = True
        result["problem"] = (
            f"The solver and direct simulation differ by {100 * result['solver_gap']:.0f} points somewhere. "
            "The grid is too coarse or too narrow for these figures to be trusted."
        )
    for told in result["failures"]:
        each = [ledger(life, told["failure"], [g[:3]]) for g in found]  # one version at a time
        blame = np.array([[r["costliest"] for r in e["rows"] if r["kind"] == "decision"] + [e["no_mistake"]] for e in each])
        weight = np.array([g[0] for g in found])
        told["matters"] = matters(names, known, blame, weight, rng)
        if mapped:
            told["map"] = packed(life, told["failure"], found, each, blame, names, known)
    return result


def matters(names, known, blame, weight, rng, shuffles=400):
    """Which unknowns move the verdict: its largest change between the lower and the upper half of each.

    With many unknowns some seem to matter by chance. `chance` is what the largest of them reaches in 95% of random
    reassignments of the versions, so only larger changes count.
    """
    if len(known) < 8 or not names:
        return []
    upper = np.array([known[:, j] > quantile(known[:, j], weight, 0.5) for j in range(len(names))], dtype=float)

    def change(order):
        w, b = weight[order], blame[order]
        high, low = upper @ (w[:, None] * b), (1 - upper) @ (w[:, None] * b)
        return high / np.maximum(upper @ w, 1e-9)[:, None] - low / np.maximum((1 - upper) @ w, 1e-9)[:, None]

    real = change(np.arange(len(known)))
    chance = float(np.quantile([np.abs(change(rng.permutation(len(known)))).max() for _ in range(shuffles)], 0.95))
    found = [{"parameter": n, "change": float(row[np.abs(row).argmax()]), "about": int(np.abs(row).argmax()), "chance": chance}
             for n, row in zip(names, real, strict=True) if np.abs(row).max() > chance]  # fmt: skip
    return sorted(found, key=lambda f: -abs(f["change"]))


def packed(life, failure, found, each, blame, names, known):
    """Everything the page needs to weigh the versions anew without the solver. Arrays: version, route, then the rest."""
    maps = [g[3][failure] for g in found]

    def text(key):
        return base64.b64encode(np.array([m[key] for m in maps]).tobytes()).decode()

    def beyond(k, option):
        """The zone after another choice, over all versions. The branched lives on the page do not follow answers either."""
        seen = [(g[0], m["beyond"][k, option]) for g, m in zip(found, maps, strict=True) if (k, option) in m["beyond"]]
        return base64.b64encode(np.round(sum(w * v for w, v in seen) / sum(w for w, _ in seen)).astype(np.uint8).tobytes()).decode() if seen else None

    ks = [k for k in life.decisions if life.times[k] < life.failures[failure]]
    decided = [[r for r in e["rows"] if r["kind"] == "decision"] for e in each]
    return {
        "routes": [list(route.values()) for route in life.routes()], "low": float(life.axes[0][0]), "high": float(life.axes[0][-1]),
        "levels": LEVELS, "flying": FLYING, "weight": [g[0] for g in found],
        "share": [m["share"] for m in maps], "risk": text("risk"), "lives": text("lives"), "ends": text("ends"),
        "near": text("near"),  # the zone as it was for the real life, which had luck that few lives share
        "beyond": [{o: beyond(k, o) for o in life.decisions[k]["options"] if o != life.decisions[k]["real"]} for k in ks],
        "names": names, "known": [[float(f"{x:.5g}") for x in row] for row in known],
        "start": [round(e["start"], 4) for e in each], "blame": np.round(blame, 4).tolist(),
        "cost": [[round(r["change"], 4) for r in rows] for rows in decided],
        "chance": [[[round(o["chance"], 4) for o in r["options"]] for r in rows] for rows in decided],
        "along": [[round(m["mean"], 3) for m in e["risk"]] for e in each],
        "path": [np.round(np.array([m[life.states[0]][:2] for m in g[1]["path"]]).T, 3).tolist() for g in found],
    }  # fmt: skip


def main(job_path, out_path, stage=None):
    with open(job_path) as handle:
        job = json.load(handle)
    result = {None: run, "plan": plan, "solved": solved}[stage](job, os.path.dirname(os.path.abspath(job_path)))
    if result is None:
        return
    with open(out_path, "w") as handle:
        json.dump(result, handle, indent=1, allow_nan=False)


if __name__ == "__main__":
    main(*sys.argv[1:])
