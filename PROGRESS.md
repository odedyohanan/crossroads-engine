# Progress

Where the project stands. Read this first when resuming, and update it before stopping (rules in [AGENTS.md](AGENTS.md)).

Last updated: 2026-12-27

## State at a glance (night of 2026-12-25)

Merged into `main` on 2026-12-26 at the user's request, including the changes from the check that `lookback` is generic. The evaluations and the turning point were committed to `main` the same day; the solver speed and the records on 2026-12-27, as two commits. Published on 2026-12-27 (see "Publishing"). Commit or push only when asked.

- `crossroads story` and `crossroads lookback` work from free text to an answer: how often no choice was a real mistake,
  which one was the costliest, luck against decisions, point of no return. The first answer counts only options the person named.
- **The life map** (`lifemap.html` beside `lookback.md`) opens with the costliest mistake, draws the real life and plays it back
  from the failure (2026-12-27). Other choices and answers change it at once, in the browser, without model calls.
- **New: gentle mode**, the default after the user's laptop fans got loud. Eight times slower; `--fast` turns it off.
- New: 55 points of luck in place of 81, with smaller errors.
- Small models where they hold up: Sonnet 5.6 reads, repairs and researches (low effort); Opus 5.6 writes and reviews. Haiku failed
  at each of these. Figures in `docs/EVALUATION.md`, reasons in `docs/ARCHITECTURE.md`.

## Goal

Main goal: take a life story in free text and trace it backwards to where a failure started, with Hamilton-Jacobi reachability
(milestones 10 and 11).

The first goal, which the project began with (milestones 1 to 9):

Show someone the lives they might have had, or might still have, for any choice: country, university, business. An LLM
interviews them, decides what to find out, research agents collect it, and generated code simulates thousands of lives.
The result is a probability of what they have in mind plus a plot of possible lives, or a statement that the evidence is
not good enough. The LLM never states a probability. Mortgage and cities were only one example.

## Plan

| # | Milestone | Status |
|---|---|---|
| 1 | Pipeline from question to report, with evidence checks and sandbox | Done |
| 2 | First experiment: Moscow mortgage, 2018 vs 2021 | Done |
| 3 | Second, unrelated experiment: JLPT N2 | Done |
| 4 | Typical borrower details for the mortgage case | Done |
| 5 | Claude Agent SDK research agents | Done |
| 6 | Whole lives over time, turning points, interview | Done |
| 7 | Faster and cheaper runs, separate budgets | Done |
| 8 | Ask about personal unknowns that decide a result; `--reuse`, `--answer` | Done |
| 9 | Compare with the real life: facts, `--fact`, only people who went alike | Done |
| 10 | Trace a life backwards to where a failure started | All stages built and run live; answers still rest on many assumptions |
| 11 | Records beside the story ([design](docs/RECORDS.md)) | Done, both rounds of its evaluation pass |

## Now

Six runs from Regret Engine were removed from `experiments/` on 2026-12-27; see `experiments/README.md`. Their results stay in
`docs/EVALUATION.md`.

For `story` and `lookback`, see "State at a glance" above and "Next" below. This section is about the earlier work.

`experiments/cafe-or-job-3` (invented person) reuses the evidence of `cafe-or-job-2` and gives a conditional estimate:
54% overall, 29% to 83% by the answer to one question. `experiments/cafe-or-job-real-life` adds invented facts about the
path really lived: 60%, with hardly a narrower range. Details in `docs/EVALUATION.md`. Nothing is in progress.

Milestone 10, step 1 is built: `crossroads trace` shows how likely a failure was at each moment of a life that ended in it.
`experiments/cafe-or-job-traced` tries it on an invented cafe that closes in 2021.

Step 2, the costliest mistake: the calculation is built (`choice_costs` in `runner.py`, `tests/test_choices.py`) and agrees
with exact answers on small models. There is no command or page for it, and no model with dated choices to use it on.

This project was copied on 2026-12-25 from another one, Regret Engine, at its commit `2076f6c`, and renamed. It does not
depend on it.

The plain 90% range now uses 2,000 people instead of 200 and is steady to about 1 point (2 for `japanese-n2-agent-sdk`).
Measured that way, `moscow-mortgage` and `japanese-n2-agent-sdk` sit right at the 60-point limit; see "How steady the
ranges are" in `docs/EVALUATION.md`. Saved experiments keep their own runner and results. Reports now warn when a verdict
is within 5 points of that limit; `crossroads report <folder>` adds the warning to a saved run.

## Next

**Milestone 10.** The person gives the path they lived and says what counts as failure. The engine looks backwards for the
first mistake, the costliest mistake and the point of no return, and separates bad decisions from bad luck. Method,
steps, limits and rejected alternatives: [docs/WHERE_IT_STARTED.md](docs/WHERE_IT_STARTED.md).

**The user corrected the direction**: the input is a life story in free text, not the cafe experiment, and the method is
backward reachability. All stages in "Direction corrected by the user" of that document are built and ran live on two
stories, one of them invented:

- `crossroads story FILE --out stories/NAME` reads a story into `story.json` and `timeline.md`.
- `crossroads lookback stories/NAME` researches its topics, has a step model written, checked and reviewed, solves it
  backwards and writes `lookback.md` with plots and `lifemap.html`. In gentle mode the last solve took 38 minutes for one real story.
  Add `--evidence OTHER_FOLDER` to reuse research after the story changed.

**Evaluated on 2026-12-26:** four invented stories, three fresh runs each; all pass marks met
([evaluations/PASS_MARKS.md](evaluations/PASS_MARKS.md), results and their limits in `docs/EVALUATION.md`). The easy stories gave
their answers away, and the point of no return was not steady. It is now stated by the average risk, with a turning point at 50%
beside it (`passed` in `backward.py`), and all saved pages are rebuilt. 

**Round 2, 2026-12-26:** a simulated coffee shop with a known answer, in two versions, three runs each. `coffee-a` passes; `coffee-b`
fails the main mark, because one run called "no real mistake" likelier than the renovation. Results and the reason are at the end of
`docs/EVALUATION.md`. Nothing is running. Do not change the marks.

`coffee-b-1` was finished on 2026-12-26 and passes both marks; the verdict on `coffee-b` stays, because `coffee-b-3` failed.

**Records, done in the night of 2026-12-26:** `crossroads lookback FOLDER --records FILE.csv` takes a table of dated figures that the person kept.
Simulated lives must follow it, found by a search in rounds. Rounds 3 and 4 of the evaluation pass: 12 of 12 runs name the true mistake, 8 of 12 from the story alone. Costs are still
too low where the truth is large. Figures and what went wrong: end of `docs/EVALUATION.md`. The runs are in `stories/evaluation/books-*` and `diary-*`, the hidden diary world in
`evaluations/diary/`. Score them again with `uv run --no-sync python evaluations/lookback_eval.py score 4` (or 3).

**Why costs come out too low, answered 2026-12-27:** mostly the diary does not hold more; over 16 invented runners the engine is right on average.
See "Why are the costs too low?" in `docs/EVALUATION.md`. Do not scale costs up.

**The report leads with the range of a cost, done 2026-12-27:** first the range that holds 90% of the versions, then the cost
where that decision was the costliest (`blamed` in the ledger of `backward.py`), last the average, which the tables need because it adds up. Tried on `loan-1` and `diary-b-1`: no other figure changed.
Reports made earlier keep their old text; the pages are only written at the end of a calculation.

**The life map around the costliest mistake, built and merged into `main` 2026-12-27**. Plan and review: [docs/LIFE_MAP_PLAN.md](docs/LIFE_MAP_PLAN.md);
how it works: "The life map" in `docs/ARCHITECTURE.md`. The solver saves two more zones; all other figures are identical. Saved stories keep their old page until
they are solved again, because the new zones are not in their results.

**Other candidates:** the answer with suggested options, which moved to another decision in four of six diary runs; or the person's own story with their own figures.

**Worktrees:** since 2026-12-27 every session works in a git worktree of its own, as the user asked. `stories/` and `.venv` are not in it: run `uv sync --all-extras` there and read `stories/` from the main folder.

**Solver speed, done 2026-12-26:** `lookback` now solves on the GPU when the package `wgpu` is there (`uv sync --all-extras`), and on
the processor otherwise or when a model cannot be a shader. A full job of 160 solves took 7.5 s instead of 69 s, in quiet mode 42 s. How it works:
"GPU" in `docs/ARCHITECTURE.md`; figures: `docs/EVALUATION.md`; Python, JAX, MLX and Rust compared: `benchmarks/languages/README.md`.
The rest runs on the processor and was made about three times faster with identical results. The fitting to the facts (`follow`) is not worth
moving to the GPU: recording every version costs more than running it.

**Multi-fidelity, tried and rejected on 2026-12-26.** The question was whether a cheap level could screen before an expensive one. No engine code changed.

- **Solver:** nothing to gain. The trial of 8 solves and the full 160 named the same winner in 21 of 21 saved models, but shares differ by 8 points on average and
  34 at most, so the full run stays. It takes seconds on the GPU.
- **Draft first, research later:** fails, four of six marks held, all six were needed. The marks were set beforehand; one draft per story, without research or review, $1.92.
  `harmless` got the right mistake with 61% instead of 80%. `coffee-b` said "no real mistake" with 83% although the renovation was the mistake, so it was wrong and nothing
  would have flagged it. Missing research, missing review and chance cannot be told apart. So research stays before the model.
- Research is 69% of the model cost, and 86 of 844 findings were cited in a model. That is still the place to save, by some other way.
- Not run: Haiku against Sonnet on narrow research questions. Not validated: two more models when the top answer is under 80%; it would not catch a confident wrong answer.
- Marks, drafts and results: `stories/draft-first/` (ignored by git).

**A fixed set of models with a router instead of generated code: looked at on 2026-12-27, not built, nothing agreed.** From 30 saved models of invented stories, no model calls.

- They share three shapes: an amount that crosses a limit, a few conditions with chances, a level pulled towards what the load causes. The third came only with the last
  story, so a closed set would have missed it. The three `coffee-b` models have one shape and still blame the renovation 78, 72 and 45%: what a choice does matters more than the formula.
- An average run costs $2.76: research 1.64, writing 0.41, repairs and revisions 0.38, review 0.30, story 0.03. Code is 22% of a first draft, so a router saves little.
- **Small fix, done 2026-12-27:** 26 of 43 rejected drafts failed only because the code never mentioned an option that changes nothing. `validate` in `lookback.py` demanded it, but
  `LIFE` in `prompts.py` never said so; now it does. Each such repair cost about 7 cents and 17 seconds. No model has been written with the new sentence yet.
- **Proposed after that:** a small kit of tested parts the writer may use (a choice that happens once, drift back to normal, pause and return, an event that really happened), with free code
  for the rest. Set marks first: fewer major complaints, smaller spread on `coffee-b` and `diary-b`, right mistake still found.

Rust is not used: it was only compared. A shader started from Python is as fast as one started from Rust, and models are generated in Python.

**Checked live:** a new model written for an invented story (`stories/gpu-live`) was solved on the GPU, and `coffee-b-1` was finished there.

To score the saved runs again:

```bash
uv run --no-sync python evaluations/lookback_eval.py score
```

**Next:** the person tries the map and answers the open questions at the end of `lookback.md`; read the story again with the answers, then run
`lookback` with `--evidence`. Never put the user's own story in the repository, in notes or in searches.

To repeat step 1, give a new `--out` folder or none:

```bash
uv run crossroads trace experiments/cafe-or-job-3 --path open_cafe_2019 --failure cafe_closes --fact personal_savings@2019.98=45000 --fact weekly_work_hours@2020.1=60 --fact personal_savings@2020.5=32000 --fact day_enjoyment@2020.75=4.5 --fact personal_savings@2021.25=24000 --fact cafe_closes=2021.75
```

Also useful: a live run on another kind of choice, such as countries or universities, by someone who
answers about their own life. It would also test the parts under "Not verified".

```bash
uv run crossroads run "What if ..." --provider claude-cli
```

## Publishing

- `main` is public at https://github.com/odedyohanan/crossroads-engine (remote `origin`, first pushed 2026-12-27).

- `experiments/` and `benchmarks/languages/results.json` are no longer tracked (2026-12-27); the files stay on this computer. The
  runs named in this file exist only there.
- `main` was started again on 2026-12-27 as one commit without history. The full history is in the local branch `history`.
- **Push only `main`.** `history` and the older branches and worktrees still hold the removed files. Never use `git push --all` or
  `--mirror`, and never merge those branches into `main`; copy a change across with `git cherry-pick`.
- MIT licence added (`LICENSE`).

## Not verified

- The setup steps in the README on another computer or account, and asking Claude Code to run a story by following AGENTS.md.
- Records with anything but invented tables: real exports have mess that these did not. Weekly and monthly rows ran live, daily and yearly ones only in tests.
- A finer grid on the processor, without a GPU.
- GPU solving on Linux or another Mac; heat and noise on this one. One live run used it, on an invented story. No test covers a GPU that fails halfway.
- `stories/invented-lookback` still holds pages in the old format; run `lookback` with `--evidence` to renew them.
- Whether the answer to a life story is right where it is not obvious. The costliest mistake was the same in three models of each of
  four invented stories. The turning point was too, and it held in a second round. In a simulated shop whose
  mistake could not be seen for sure from the story, one of three runs missed it.
- Gentle mode: time was measured, heat and noise were not, and never on Linux.
- Sonnet at low effort for research: three topics, once.
- A story with more than one failure on the life map in a browser.
- `question` of a parameter, the plain wording for the life map: no model has written one yet. Older models show the technical description.
- `story` with a person answering in the terminal: tests with scripted replies only.
- `choice_costs` on any real model: small test models only.
- `trace` on a real person's life, on any model but the cafe one, or with other matching margins.
- Answering the deciding questions in the terminal during a live run: tests only. `rerun --answer` was used on real data.
- Facts found by the interview and framing prompts in a live run, and the terminal questions about the real path: tests
  with scripted replies only. `--fact` was used on the real cafe model.
- The new prompt rule about shared luck: no model has been written under it yet.
- The `anthropic` and `openai` providers, and Brave search, have never made a real call.
- Live estimate of output tokens in Agent SDK sessions: unit test only.

## Ideas, not agreed

- The range for people who went like the real life still uses about 200 people when such lives are rare.
- Let an interrupted run resume.
- Limit the time of a research session.
- Rerun the mortgage experiment with the new evidence on how long loans last, which was a gap in the first run.

## Log

- 2026-12-24: Built the engine, ran both experiments, added the typical borrower and the Agent SDK researchers. Stopped
  the full live run partway. Added this file and AGENTS.md.
- 2026-12-25: Completed live runs with Agent SDK researchers. Fixed lost findings at the token limit and token
  undercounting; downloads now run three at a time.
- 2026-12-25: Reworked the engine around whole lives after the user said it was too narrow. Ran the cafe question live.
  Measured where time and tokens go.
- 2026-12-25: Built milestone 7 and reran the cafe question; found that unknown personal fit drives the range.
- 2026-12-25: Built milestone 8 and got the first conditional answer to the cafe question.
- 2026-12-25: Built milestone 9, checked it against exact answers, and tried it on the cafe model with invented facts.
- 2026-12-25: Made the plain 90% ranges steadier and found two saved verdicts sitting on the limit. Added a
  close-call warning.
- 2026-12-25: Copied the project out of Regret Engine as Crossroads and renamed it.
- 2026-12-25: Built step 1 of milestone 10, the risk over time, and tried it on an invented cafe life. It exposed four
  problems in the design of step 2. Then built the calculation of what each choice cost, and confirmed in the literature that
  both reachability methods rest on dynamic programming.
- 2026-12-25: The user corrected the direction to free-text life stories. Built the story reader and the backward solver.
- 2026-12-25: Built research, step model, review and report for life stories (`crossroads lookback`) and ran it live on two
  stories. Added a second answer without suggested options, and let the solver use every core.
- 2026-12-25, night: Added the life map, gentle mode, a better set of luck points and smaller models where they hold up;
  measured cost per model.
- 2026-12-26: Checked that `lookback` is generic: exact on the user's example table, live on two four-sentence stories. The
  life map now also fits lives where high values are the danger. The report names first mistake, costliest
  mistake and point of no return, and what happened in each stretch of luck.
- 2026-12-26: First evaluation of `lookback`, 12 runs with marks set beforehand: all met. The point of no return varied widely,
  so it is now taken from the average risk, and the page also names a turning point.
- 2026-12-26: Round 2 with a hidden, simulated coffee shop: the right mistake in one version, one miss in three runs of the other.
- 2026-12-26: Compared Python, JAX, MLX and Rust for the backward solver (`benchmarks/languages`). The GPU shader matters, not the language
  that starts it. Then replaced SciPy's interpolation in `Life.look` with NumPy, which halved the time of a whole job.
- 2026-12-26: Generated models are translated into shaders and solved on the GPU, with the sandbox unchanged. Numba was measured and dropped. A live run used it.
- 2026-12-26: Kept what `seen` reads and moved few lives in one call: the rest of a job takes about a third of the processor time, same results.
- 2026-12-26, night: Built milestone 11: search in rounds, records beside the story, a finer grid when needed. Checked against exact answers, then 13 live runs. Both rounds pass. Found and fixed a
  fault in the shader translator; no saved result was affected.
- 2026-12-26, night: Tried multi-fidelity on saved runs and with six drafts written without research. The drafts failed their marks, so the idea is dropped.
- 2026-12-27: Committed the solver speed and the records. Found why costs come out too low: missing information, not a fault; checked with the true model and 16 invented runners.
- 2026-12-27: Looked at a fixed set of models with a router in place of generated code: advised against, a kit of parts proposed. The six multi-fidelity drafts, solved again after the shader fix, are unchanged.
- 2026-12-27: Told the model writer to name every option, which half of all rejected drafts had failed on. Fixed GPU tests that crashed
  now and then: macOS may crash a fork once a GPU is open, so tests open it in a process of its own (`tests/conftest.py`).
- 2026-12-27: The report gives the range of a cost first, then the cost where that decision is to blame, then the average.
- 2026-12-27: The guide, README and these notes now name the look back with Hamilton-Jacobi reachability as the main part, and the guide quotes the
  user's first request. No code changed.
- 2026-12-27: Removed `lives.html`, the page of `run` from Regret Engine; the life map is now the only page. Shared drawing code is in `drawing.py`, and `report.py` is now `run_report.py`.
- 2026-12-27: Removed six old Regret Engine runs from `experiments/`. The original project keeps them.
- 2026-12-27: Added `demo/`, the result pages of the invented loan story, solved again for the current life map.
- 2026-12-27: Added a second demo, the invented coffee shop with its books (`demo/cafe`).
- 2026-12-27: Pushed `main` to the public repository.
- 2026-12-27: Prepared for pushing: untracked the saved runs, rewrote the README for someone who clones. Models unchanged.
- 2026-12-27: Usability review as a reader without statistics, then rebuilt the life map around the costliest mistake: answer first, real life, entry marked apart, played backwards.
