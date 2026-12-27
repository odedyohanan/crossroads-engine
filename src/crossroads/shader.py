"""Writes step models as shaders for the GPU. Copied beside a step model and run in the sandbox; gpu.py runs the shaders.

A step model stays the Python that was generated. Its step() and failed() run once on symbols instead of numbers, for each
version of the unknowns, moment and option. What they compute is the same as in `Life.ahead`, in 32-bit numbers. A model that
does something no symbol can follow, such as `if` on a state, raises Unsupported; backward.py then solves it on the processor.
"""

import types

import numpy as np

GROUP = 64  # grid points per workgroup
HUGE = 3e38  # near the largest 32-bit number; stands for infinity

NUMBERS = {  # NumPy's name, and the same in WGSL for numbers a and b
    "add": "({a} + {b})", "subtract": "({a} - {b})", "multiply": "({a} * {b})", "divide": "({a} / {b})", "negative": "(-{a})",
    "positive": "{a}", "maximum": "max({a}, {b})", "minimum": "min({a}, {b})", "fmax": "max({a}, {b})", "fmin": "min({a}, {b})",
    "absolute": "abs({a})", "fabs": "abs({a})", "sign": "sign({a})", "floor": "floor({a})", "ceil": "ceil({a})", "trunc": "trunc({a})",
    "rint": "round({a})", "sqrt": "sqrt({a})", "square": "({a} * {a})", "exp": "exp({a})", "log": "log({a})", "log2": "log2({a})",
    "tanh": "tanh({a})", "sin": "sin({a})", "cos": "cos({a})", "arctan": "atan({a})", "power": "power({a}, {b})",
    "remainder": "remainder({a}, {b})", "floor_divide": "floor({a} / {b})",
}  # fmt: skip
COMPARED = {"greater": ">", "greater_equal": ">=", "less": "<", "less_equal": "<=", "equal": "==", "not_equal": "!="}
JOINED = {"bitwise_and": "&&", "logical_and": "&&", "bitwise_or": "||", "logical_or": "||", "bitwise_xor": "!=", "logical_xor": "!="}

SHADER = """
struct Work { now: u32, first: u32, jobs: u32 }
@group(0) @binding(0) var<uniform> work: Work;
@group(0) @binding(1) var<storage, read> grid: array<f32>;       // the points of every axis, one axis after the other
@group(0) @binding(2) var<storage, read> constants: array<f32>;
@group(0) @binding(3) var<storage, read> jobs: array<vec2u>;     // version, and where its constants start
@group(0) @binding(4) var<storage, read> spots: array<f32>;
@group(0) @binding(5) var<storage, read_write> risk: array<f32>; // version x moment x grid point

fn power(a: f32, b: f32) -> f32 {
    if (b == 0) { return 1; }
    if (a == 0) { return 0; }
    if (a > 0) { return pow(a, b); }
    return pow(-a, b) * select(-1.0, 1.0, floor(b / 2) * 2 == b);  // a negative base makes sense for whole powers only
}
fn remainder(a: f32, b: f32) -> f32 { return a - b * floor(a / b); }
%(looks)s
@compute @workgroup_size(%(group)d)
fn main(@builtin(global_invocation_id) id: vec3u) {
    if (id.x >= %(points)du) { return; }
    let job = jobs[work.jobs + id.y];
    let c = job.y;
    let mine = (job.x * %(moments)du + work.now) * %(points)du + id.x;
    let after = (job.x * %(moments)du + work.now + 1) * %(points)du;
%(state)s
%(point)s
    var total = 0.0;
    for (var e = 0u; e < %(events)du; e++) {
        var chance = 1.0;
%(event)s
        if (chance <= 0) { continue; }
        var part = 0.0;
        for (var n = 0u; n < %(bends)du; n++) {
%(normal)s
            if (%(failed)s) { part += 1; } else { part += %(look)s; }
        }
        total += chance * part / %(bends)d;
    }
    if (work.first == 0) { total = min(total, risk[mine]); }
    risk[mine] = total;
}
"""


class Unsupported(Exception):
    """The model does something that cannot be written as a shader."""


class Tape:
    """What a model computed, line by line, sorted by what each line depends on: the grid point, events, or normal luck."""

    def __init__(self):
        self.constants, self.lines = [], ([], [], [])
        self.count = 0

    def constant(self, value):
        if isinstance(value, np.ndarray) and value.size == 1:
            value = value.reshape(())[()]
        if isinstance(value, (bool, np.bool_)):
            return "true" if value else "false", True, 0
        if np.ndim(value) or np.isnan(value := float(value)):
            raise Unsupported("an array or NaN as a constant")
        self.constants.append(min(max(value, -HUGE), HUGE))
        return f"constants[c + {len(self.constants) - 1}]", False, 0

    def line(self, text, truth, level):
        name = f"v{self.count}"
        self.count += 1
        self.lines[level].append(f"let {name} = {text};")
        return Symbol(self, name, truth, level)

    def parts(self, value):
        return (value.name, value.truth, value.level) if isinstance(value, Symbol) else self.constant(value)

    def number(self, value):
        """A value as a number: its name and level. NumPy counts True as 1."""
        name, truth, level = self.parts(value)
        return (f"select(0.0, 1.0, {name})" if truth else name), level

    def compute(self, name, args):
        parts = [self.parts(a) for a in args]
        level, truths = max(p[2] for p in parts), all(p[1] for p in parts)
        if name in ("add", "multiply", "maximum", "minimum") and truths:  # what NumPy does with True and False
            name = {"add": "logical_or", "maximum": "logical_or"}.get(name, "logical_and")
        if name in JOINED:
            if not truths:
                raise Unsupported(f"{name} on numbers")
            return self.line(f"({parts[0][0]} {JOINED[name]} {parts[1][0]})", True, level)
        if name in ("invert", "logical_not"):
            if not truths:
                raise Unsupported(f"{name} on numbers")
            return self.line(f"!{parts[0][0]}", True, level)
        numbers = [f"select(0.0, 1.0, {n})" if truth else n for n, truth, _ in parts]
        if name in COMPARED:
            return self.line(f"({numbers[0]} {COMPARED[name]} {numbers[1]})", True, level)
        if name not in NUMBERS:
            raise Unsupported(f"np.{name}")
        return self.line(NUMBERS[name].format(**dict(zip("ab", numbers, strict=False))), False, level)

    def choose(self, condition, yes, no):
        (which, truth, a), y, n = self.parts(condition), self.parts(yes), self.parts(no)
        if not truth:
            which = f"({which} != 0)"
        both, level = y[1] and n[1], max(a, y[2], n[2])
        if both:
            return self.line(f"select({n[0]}, {y[0]}, {which})", True, level)
        return self.line(f"select({self.number(no)[0]}, {self.number(yes)[0]}, {which})", False, level)


class Symbol(np.lib.mixins.NDArrayOperatorsMixin):
    """Stands for a state or for luck while a model runs, and writes down what the model does with it."""

    def __init__(self, tape, name, truth, level):
        self.tape, self.name, self.truth, self.level = tape, name, truth, level

    def __bool__(self):
        raise Unsupported("`if` on a state or on luck")

    def __array__(self, *args, **kwargs):
        raise Unsupported("a NumPy function that needs real numbers")

    def __array_ufunc__(self, ufunc, method, *args, **kwargs):
        if method != "__call__" or kwargs:  # also changing an array in place, which would need its other names to follow
            raise Unsupported(f"np.{ufunc.__name__} with {method} {sorted(kwargs)}")
        return self.tape.compute(ufunc.__name__, args)

    def __array_function__(self, function, _, args, kwargs):
        name = function.__name__
        if name not in KNOWN:
            raise Unsupported(f"np.{name}")
        return KNOWN[name](self.tape, *args, **kwargs)

    def copy(self):
        return self

    def clip(self, *args, **kwargs):
        return clip(self.tape, self, *args, **kwargs)

    def astype(self, kind, copy=True):
        return cast(self.tape, self, kind)


def clip(tape, value, a_min=None, a_max=None, **more):
    low, high = more.pop("min", a_min), more.pop("max", a_max)
    if more:
        raise Unsupported("np.clip with " + ", ".join(more))
    value = value if low is None else tape.compute("maximum", [value, low])
    return value if high is None else tape.compute("minimum", [value, high])


def cast(tape, value, kind):
    kind = np.dtype(kind)
    if kind.kind == "b":
        return tape.compute("not_equal", [value, 0.0])
    if kind.kind not in "iuf":
        raise Unsupported(f"turning a state into {kind}")
    number, level = tape.number(value)
    return tape.line(f"trunc({number})" if np.issubdtype(kind, np.integer) else number, False, level)


def like(value):
    def make(tape, model, dtype=None):
        truth = np.dtype(dtype).kind == "b" if dtype is not None else tape.parts(model)[1]
        return plain(bool(value) if truth else float(value))

    return make


def plain(value):
    """NumPy's kind of number in place of Python's, as the model would really get: Python's ~True is -2, not False."""
    return value if isinstance(value, Symbol) or np.ndim(value) else np.asarray(value)[()]


def select(tape, conditions, choices, default=0):
    out = default
    for condition, choice in reversed(list(zip(conditions, choices, strict=True))):
        out = tape.choose(condition, choice, out)
    return out


KNOWN = {
    "where": Tape.choose, "clip": clip, "select": select, "zeros_like": like(0), "ones_like": like(1), "copy": lambda _, a: a,
    "round": lambda tape, a, decimals=0: tape.compute("rint", [a]) if not decimals else whole(decimals),
    "full_like": lambda _, a, value: plain(value),
}  # fmt: skip
KNOWN["around"] = KNOWN["round"]


def whole(decimals):
    raise Unsupported(f"rounding to {decimals} decimals")


class Numpy(types.ModuleType):
    """NumPy for a model that runs on symbols: what would turn a symbol into an array leaves it alone."""

    def __getattr__(self, name):
        real = getattr(np, name)
        if name == "shape":  # an array made with this shape then fits every state
            return lambda value: () if isinstance(value, Symbol) else real(value)
        if name in ("asarray", "array", "asanyarray", "atleast_1d", "float64"):
            return lambda value, *args, **kwargs: value if isinstance(value, Symbol) and not args and not kwargs else (
                cast(value.tape, value, kwargs.get("dtype", *args[:1])) if isinstance(value, Symbol) else real(value, *args, **kwargs))  # fmt: skip
        return real


def record(life, k, p, option, failure, spots):
    """The shader for one version, moment and option, its constants, and how many normal sources of luck it has."""
    next(life.nodes(k, p))  # refuses what is too large, like the solver
    tape, model = Tape(), life.model
    state = {s: Symbol(tape, f"s{i}", False, 0) for i, s in enumerate(life.states)}
    luck, events, normals, chances = {}, 0, 0, []
    for name, (kind, *numbers) in life.chances(k, p).items():
        if kind == "event":
            happens = tape.line(f"f32((e >> {events}u) & 1u)", False, 1)
            chance = tape.constant(float(numbers[0]))[0]
            chances.append(f"chance *= select(1 - {chance}, {chance}, {happens.name} > 0);")
            luck[name], events = happens, events + 1
        else:
            luck[name] = numbers[0] + numbers[1] * Symbol(tape, f"spots[n * SOURCES + {normals}]", False, 2)
            normals += 1
    names = [n for n, v in vars(model).items() if v is np]
    for n in names:
        setattr(model, n, Numpy("numpy"))
    try:
        t, dt = float(life.times[k]), float(life.times[k + 1] - life.times[k])
        got = model.step(t, dt, dict(state), option, luck, dict(p), life.known(k))
        if set(got) != set(life.states):
            raise ValueError(f"step() returned {sorted(got)}, expected {sorted(life.states)}")
        new = {}
        for s in life.states:  # the solver too turns every state into numbers before it asks whether they failed
            number, level = tape.number(got[s])
            new[s] = tape.line(number, False, level)
        failed, truth, _ = tape.parts(model.failed(dict(new), dict(p))[failure])
    except (TypeError, AttributeError, IndexError) as exc:
        raise Unsupported(f"{type(exc).__name__}: {exc}") from exc
    finally:
        for n in names:
            setattr(model, n, np)
    return text(life, tape, chances, events, normals, len(spots(normals)), new, failed if truth else f"({failed} != 0)"), tape.constants, normals


def text(life, tape, chances, events, normals, bends, new, failed):
    shape = [len(a) for a in life.axes]
    strides, starts = [int(np.prod(shape[d + 1 :])) for d in range(len(shape))], np.cumsum([0, *shape])
    # Interpolation along the last axis, the last two, and so on. An axis on which the state sits on a grid point costs nothing.
    looks, inner = [], "risk[at]"
    for d in reversed(range(len(shape))):
        above = "risk[at + {s}]" if inner == "risk[at]" else f"look{d + 1}(at + {{s}}, share)"
        looks.append(
            f"fn look{d}(at: u32, share: array<f32, {len(shape)}>) -> f32 {{\n"
            f"    if (share[{d}] > 0) {{ return mix({inner}, {above.format(s=strides[d])}, share[{d}]); }}\n    return {inner};\n}}"
        )
        inner = f"look{d}(at, share)"
    cells = []
    for d, axis in enumerate(life.axes):
        low, high = f"grid[{starts[d]}]", f"grid[{starts[d + 1] - 1}]"
        cells.append(f"let x{d} = (clamp(state[{d}], {low}, {high}) - {low}) * {float((len(axis) - 1) / (axis[-1] - axis[0]))!r};")
        cells.append(f"let k{d} = min(u32(x{d}), {len(axis) - 1}u);")
    share = ", ".join(f"x{d} - f32(k{d})" for d in range(len(shape)))
    at = " + ".join(["after", *[f"k{d} * {stride}u" for d, stride in enumerate(strides)]])
    looks.append(f"fn look(after: u32, state: array<f32, {len(shape)}>) -> f32 {{\n    " + "\n    ".join(cells)
                 + f"\n    return look0({at}, array<f32, {len(shape)}>({share}));\n}}")  # fmt: skip
    here = [f"let s{d} = grid[{starts[d]} + id.x / {stride}u % {shape[d]}u];" for d, stride in enumerate(strides)]
    point, event, normal = ("\n".join("    " * (i + 1) + line for line in lines) for i, lines in enumerate(tape.lines))
    return (SHADER % {
        "looks": "\n".join(looks), "group": GROUP, "points": life.points, "moments": life.steps + 1, "state": "\n".join("    " + h for h in here),
        "point": point, "events": 2**events, "event": "\n".join([event, *["        " + c for c in chances]]), "normal": normal,
        "bends": bends, "failed": failed,
        "look": f"look(after, array<f32, {len(shape)}>({', '.join(new[s].name for s in life.states)}))",
    }).replace("SOURCES", str(normals))  # fmt: skip
