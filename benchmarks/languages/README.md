# Would Rust make the solver faster?

Measured on 2026-12-26 on an M3 Pro (11 cores, 14 GPU cores, 36 GB). The engine has since taken over the NumPy lookup and the GPU;
"before" below means its SciPy lookup until that day.

**Short answer:** a GPU shader makes the solver about 290 times faster. Rust does not add to that: Python starting the same shader is as fast.

## What was compared

One backward solve of an invented life: 4 state variables, 32,308 grid points, 110 combinations of luck, 14 steps, two decisions. That is the size
of real runs, which solve 160 versions. The reference is `Life.solve` in `backward.py` with the SciPy lookup. All others give the same V everywhere,
to 1e-14 with 64-bit numbers and 2e-6 (0.0002 percentage points) with the 32-bit numbers of the GPU.

| Way | Per solve | Times faster | Quiet mode | Model may stay generated Python |
|---|---|---|---|---|
| Python with SciPy, as before, 11 processes | 832 ms | 1 | 7,220 ms | yes |
| Python, lookup in NumPy (now in the engine) | 328 ms | 2.5 | 4,100 ms | yes |
| Python, lookup in Numba | 207 ms | 4.0 | 1,760 ms | yes |
| Python, lookup in Rust | 186 ms | 4.5 | 1,650 ms | yes |
| JAX on the GPU (jax-mps) | 82 ms | 10 | 198 ms | rewritten as array code |
| Rust on the processor | 68 ms | 12 | 647 ms | no |
| JAX on the processor | 67 ms | 12 | 730 ms | rewritten as array code |
| MLX on the GPU | 57 ms | 15 | 69 ms | rewritten as array code |
| Python + shader on the GPU (wgpu-py) | 3.1 ms | 272 | 23 ms | yes, translated (now in the engine) |
| Rust + the same shader on the GPU (wgpu) | 2.9 ms | 289 | 3.9 ms | would need a translator in Rust |

Throughput over many versions, start-up and compiling left out (under 5 s at full speed, up to 8 s in quiet mode). The order of the main groups is
the same on a grid 7.5 times smaller and one 4 times larger (`bench.py` writes `results.json`). The SciPy version was timed once per size, the quiet runs once each.

**Whole jobs** (`whole_job.py`, saved invented stories, fewer solves than usual), with every other part of the engine included:

| Job | Before | NumPy lookup | Rust lookup |
|---|---|---|---|
| `loan-1`, 22 solves | 24.1 s | 13.0 s | 9.1 s |
| `coffee-b-2`, 11 solves | 36.1 s | not run | 21.0 s |

For `loan-1` the largest difference anywhere in the result was 1e-14.

## Why

- **One SciPy call takes 55 to 87% of a solve** (three models): `map_coordinates`, which reads V between grid points. It always
  interpolates along every axis, although switches such as "has a loan" sit exactly on the grid. The replacements skip those.
- **Replacing only that call has a ceiling**, because the generated model still runs in NumPy.
- **JAX and MLX on the GPU lose to a shader** by 20 to 28 times. They write large intermediate arrays to memory; the shader keeps
  one grid point's work in registers. JAX on Apple GPUs is also a community plugin: Apple's own is abandoned.
- **Rust and JAX tie on the processor**: both end up as similar machine code.
- **Tuning mattered as much as the language.** The first Rust lookup was slower than Numba, and tuning made the first shader several times faster.

## Generated models on the GPU

A model is Python written by an LLM, so its shader is made from it. The engine does that now (`shader.py`, `gpu.py`; see `docs/ARCHITECTURE.md`).
`translate_check.py` compares it with the solver for saved models, and `sandboxed_job.py` times whole jobs. Results are in `docs/EVALUATION.md`.

## The projects looked at

| Project | Use here |
|---|---|
| [hj_reachability](https://github.com/StanfordASL/hj_reachability), [helperOC](https://github.com/HJReachability/helperOC), [BEACLS](https://hjreachability.github.io/beacls/) | Solve the continuous equation with a worst-case opponent. The engine has discrete steps and luck with chances, so they do not fit. |
| [optimized_dp](https://github.com/SFU-MARS/optimized_dp) | The closest relative: besides the continuous equation it has value iteration for problems with chance (MDPs). Tied to HeteroCL and LLVM 6, which are no longer maintained. |
| [arXiv 2611.04096](https://arxiv.org/abs/2611.04096) | Same lesson: a hand-written GPU kernel beat JAX 5.9 to 17.5 times. NVIDIA only. |
| [HopfReachability](https://github.com/UCSD-SASLab/HopfReachability) | Avoids the grid, but for a differential game and mainly linear dynamics; generated models have switches and thresholds. |
| [optimiz-rs](https://docs.rs/optimiz-rs/latest/optimizr/optimal_control/), [fast_sweeping](https://github.com/rekka/fast_sweeping), [heat-wgpu](https://github.com/vini-fda/heat-wgpu) | Other equations. heat-wgpu is a readable example of wgpu. |
| [numr](https://github.com/ml-rust/numr), [solvr](https://docs.rs/solvr/latest/solvr/), [wgmath](https://github.com/wgmath/wgmath) | Array libraries for Rust, young; not tried. They would likely write intermediate arrays as MLX does. |
| [marching_squares_wgpu](https://docs.rs/marching_squares_wgpu/latest/marching_squares_wgpu/) | Draws contour lines. Could one day draw the danger zone on the life map. |

## Run it again

From this folder. Needs Rust (`brew install rust`) and a Mac with Apple silicon.

```bash
uv venv --python 3.12 .venv && uv pip install --python .venv/bin/python -r requirements.txt && cargo build --release --manifest-path rust/Cargo.toml
```

```bash
.venv/bin/python bench.py real
```

`small`, `large` and `quiet` are the other settings. Each takes one to four minutes and the first two load every core.
