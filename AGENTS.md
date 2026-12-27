# Guide for coding agents

Read [PROGRESS.md](PROGRESS.md) first: it says where the work stands and what is next.

Crossroads traces a life story backwards to where a failure started, with Hamilton-Jacobi (HJ) reachability:
[docs/WHERE_IT_STARTED.md](docs/WHERE_IT_STARTED.md). This is the main part: `story` and `lookback`. The earlier part, `run`,
simulates possible lives forward with Monte Carlo. It came from another project, Regret Engine, and still works.

The user's own words, from the start of this project:

> I want to see if I could use Hamilton–Jacobi Reachability. What I mean - to give my trajectory of life choices. And I consider
> some point as a point of failure. Can you trace back from several positions and tell - backwards - this was the point where it
> all started.

"Backward reachability" in the code and documents is the same idea: the form of HJ reachability that works in steps and gives luck
probabilities.

## Running it for someone

When the user asks to run Crossroads on their story, follow "Run it from the command line" in [README.md](README.md):

1. Install with `uv sync --all-extras`. The model is the user's `claude` login and uses their plan.
2. The story is a text file under `stories/`. Run `crossroads story` with `--no-interactive` and a new `--out` folder.
3. Show the user `timeline.md`, and ask them what is under "Still unknown". To answer or correct, add their words to the story
   file and run `story` again into a new folder. Never add anything they did not say.
4. Run `lookback` only after they agree to the timeline and to "What would be looked up", and have heard that it takes up to
   about half an hour. Run it in the background.
5. Give them the answer from `lookback.md` and the path to `lifemap.html`, with its open questions.

## Working on this project

- It is a personal project. Commit with the hidden GitHub address already set in this repository's git config, and publish
  only under the owner's personal account. Check both first: the global git settings and `gh` may point to a work account.
- Commit or push only when asked. The repository is public: push only `main`, and read "Publishing" in PROGRESS.md first.
- It stands alone. Do not depend on, or change, the similar projects in neighbouring folders.
- Long calculations run gently (efficiency cores) so the fans stay quiet; keep that the default. Agree new milestones with the user.

## Keeping track of progress

- Update PROGRESS.md when a milestone changes state, when you stop with work unfinished, and at the end of a session.
- Rewrite "Now" and "Next" so someone with no memory of the conversation can continue. Give exact commands.
- Add one line to "Log" per session. Do not log routine edits.
- Record only what was actually run. Anything untested goes under "Not verified".

## Commands

```bash
uv sync --all-extras
```

```bash
uv run --no-sync pytest -n 6 -q
```

```bash
uv run --no-sync ruff check .
```

Tests take about a minute and make no model calls. Live runs take many minutes and use the user's Claude plan.

## Where things are

| Path in `src/crossroads/` | Role |
|---|---|
| `cli.py` | `run`, `rerun`, `story`, `lookback`, `trace`, `report` |
| `pipeline.py` | Order of the stages of `run` |
| `schemas.py` | Pydantic models passed between stages |
| `prompts.py` | Every prompt |
| `llm.py` | Providers, token budget, saved calls |
| `research.py` | Evidence checks and the built-in research loop |
| `sdk_research.py` | Claude Agent SDK research sessions |
| `web.py` | Search, fetch, saved documents |
| `modeling.py` | Static checks on generated models |
| `runner.py` | Monte Carlo harness, copied beside each model |
| `sandbox.py` | Isolation for generated code |
| `lives.py` | Life-path plots and sample lives for the report of `run` |
| `story.py` | Life story in free text to a checked timeline |
| `backward.py` | Backward reachability solver and ledger, copied beside step models |
| `shader.py`, `gpu.py` | Turns a step model into shaders (in the sandbox), and runs them on the GPU (outside it) |
| `records.py` | A table of dated figures beside a story: read, describe without giving it away, turn into facts |
| `lookback.py`, `lookback_report.py` | From a checked story to where the failure started: research, step model, review, page. Start here. |
| `lifemap.html` | Template of the interactive life map that `lookback` writes |
| `trace.py` | Page and plot of risk over time; the calculation is `trace` in `runner.py` |
| `run_report.py` | Report of `run` |
| `drawing.py` | Colours, axes and number format that all reports share |
| `config.py`, `log.py` | Budgets, event log |

The design and its reasons are in `docs/ARCHITECTURE.md`; results and known weaknesses are in `docs/EVALUATION.md`;
the design of milestone 10 is in `docs/WHERE_IT_STARTED.md`, the design of 11 in `docs/RECORDS.md`.
To debug a run, read its `log.jsonl`, then `llm_calls/`.

## Rules that must hold

- The LLM never supplies the probability. Only `runner.py` (for `run`) and `backward.py` (for `lookback`) compute it.
- In `run`, the product is many possible lives for any life choice, not one yes/no answer about one topic. Test on varied choices.
- No domain terms in engine code or prompts. Domain content comes from LLM output.
- Every parameter has a verified source or is labelled an assumption. Never weaken a check to make a run pass.
- Test fixtures are synthetic and must never be presented as evidence.
- `runner.py` depends only on NumPy and SciPy, so saved experiments run on their own.
- `stories/` holds private life stories. Never commit it, quote it in notes or tests, or put it in web searches.
- Do not hand-edit files in `experiments/`. They record what actually ran.
- Simulation and control theory only: no reinforcement learning or other machine learning.
- Keep it small: no new frameworks or infrastructure without a need shown by a run.
