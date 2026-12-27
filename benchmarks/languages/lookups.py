"""Versions of Life.look, the one call where the engine spends most of its time."""

import ctypes
import os

import numpy as np
from problem import backward
from scipy.ndimage import map_coordinates

HERE = os.path.dirname(os.path.abspath(__file__))


def scipy(self, values, state):
    """What the engine used until 2026-12-26."""
    where = [(np.clip(state[s], a[0], a[-1]) - a[0]) / (a[1] - a[0]) for s, a in zip(self.states, self.axes, strict=True)]
    return map_coordinates(values, where, order=1, mode="nearest")


plain = backward.Life.look  # the engine's own, NumPy only


_rust = None


def rust(self, values, state):
    global _rust
    if _rust is None:
        _rust = ctypes.CDLL(os.path.join(HERE, "rust/target/release/libcrossroads_bench.dylib")).lookup
        _rust.argtypes = [ctypes.c_void_p, ctypes.c_size_t, *[ctypes.c_void_p] * 4, ctypes.c_size_t, ctypes.c_void_p]
        _rust.restype = None
    where = np.ascontiguousarray([state[s] for s in self.states], dtype=float)
    values, out = np.ascontiguousarray(values, dtype=float), np.empty(where.shape[1])
    shape = np.array(values.shape, dtype=np.uint64)
    low, high = np.array([a[0] for a in self.axes]), np.array([a[-1] for a in self.axes])
    _rust(values.ctypes.data, len(shape), shape.ctypes.data, low.ctypes.data, high.ctypes.data, where.ctypes.data, len(out), out.ctypes.data)
    return out


_numba = None


def numba(self, values, state):
    global _numba
    if _numba is None:
        import numba as nb

        @nb.njit(error_model="numpy", boundscheck=False)
        def _numba(flat, shape, low, high, where, out):  # one state at a time: Numba handles plain loops best
            dims, n = where.shape
            at, weight = np.zeros(1 << dims, np.int64), np.zeros(1 << dims)
            scale = (shape - 1) / (high - low)
            for i in range(n):
                corners, base = 1, 0
                at[0], weight[0] = 0, 1.0
                for d in range(dims):
                    x = (min(max(where[d, i], low[d]), high[d]) - low[d]) * scale[d]
                    k = min(int(x), shape[d] - 1)  # on the upper edge the share is 0
                    share, base = x - k, base * shape[d] + k
                    for c in range(corners):
                        at[c] *= shape[d]
                    if share > 0:
                        for c in range(corners):
                            at[corners + c], weight[corners + c] = at[c] + 1, weight[c] * share
                            weight[c] *= 1 - share
                        corners *= 2
                total = 0.0
                for c in range(corners):
                    total += weight[c] * flat[base + at[c]]
                out[i] = total

        globals()["_numba"] = _numba
    where = np.ascontiguousarray([state[s] for s in self.states], dtype=float)
    out = np.empty(where.shape[1])
    low, high = np.array([a[0] for a in self.axes]), np.array([a[-1] for a in self.axes])
    _numba(np.ascontiguousarray(values, dtype=float).ravel(), np.array(values.shape), low, high, where, out)
    return out
