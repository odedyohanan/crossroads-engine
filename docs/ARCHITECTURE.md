# Crossroads: minimal architecture

## What the references contribute

| Reference | What was read | Pattern reused | Left out, and why |
|---|---|---|---|
| [BoxLM](https://arxiv.org/abs/2402.17879) | About half the paper verbatim, the rest summarised | The LLM only *proposes* programs. A library executes them. A separate critic returns natural-language criticism that drives the next proposal. | ELPD-LOO ranking of many candidates. A personal counterfactual has no dataset of repeated outcomes to score a likelihood on. |
| [ModelSMC](https://arxiv.org/abs/2602.18266) | About a sixth verbatim, the rest summarised | The model's ancestry is kept, and the critic returns a structured diagnosis (severity, location, fix). | Particle resampling. The weights need a marginal likelihood, which does not exist here (same reason). |
| [AgentBayes](https://alexfarhang.github.io/agentbayes) | Project page, and the preprint's method section | Data and samples stay in the sandbox. Agents exchange compact structured reports. Runtime failures go to a repair step. | A persistent multimodal REPL. |
| [AuditForecast](https://aclanthology.org/2026.findings-emnlp.1608/) | Abstract and the method up to Stage 2 | A committed quantitative model drives retrieval, and the path from evidence to number is explicit. | LLM-assigned odds multipliers. These are numbers from the LLM, which this project forbids. |
| [Sentence-to-Model](https://doi.org/10.1145/3722212.3725134) | **Not the paper** (ACM returned 403). Only a [third-party summary](https://rmarcus.info/dbscholar/papers/h1ea6a751ef483c4d). | Budgeted explore, prioritise, extract, model stages. | Everything else, since it could not be checked. |

## Pipeline

```
question
   │  interview   LLM ↔ user: what they picture, what "better" means, the facts that matter (optional)
   │  frame       LLM → Hypothesis (scenarios, timeline, tracks, events, measurable outcome, personal inputs)
   │  plan        LLM → ResearchPlan (questions generated for this hypothesis)
   │  research    one agent per question, in parallel: search / fetch / grep / links / extract / finish
   │              → EvidenceRegistry + data/*.csv, checked mechanically
   │  model       LLM → ModelSpec + model.py     ─┐
   │  validate    static checks, no LLM           │ repair / revise,
   │  simulate    sandboxed Monte Carlo           │ bounded rounds
   │  critique    LLM → Critique                 ─┘ (may ask for more research)
   │  verdict     fixed rules, no LLM: estimate / conditional_estimate / insufficient_evidence
   ▼  report
```

This is one Python process with plain functions. Every step except research is a single call to
`LLM.complete(system, prompt, schema)`.

## Lives, not end points

The framing step chooses, for each question, up to four *tracks* (sides of a life followed over time) and up to six
*events* (turning points). The generated program returns a path per track and a date, or never, per event, for every
simulated life. `runner.py` rejects missing or malformed paths and computes the quantiles, the share of lives with each
event by each date, and a 90% range for each event.

Life number *i* has the same traits and the same stream of random draws in every scenario. The report shows both side by
side. Which luck the paths share is the model's assumption, not something data can show. The model prompt asks for luck
that would find the person anywhere to be shared, and for the rest to have draws of its own.

The timeline may run past today. Then the later part is a projection, marked "now" in the plots.

## Research agents

There are two interchangeable kinds, sharing the same tools, evidence checks and output:

- `ResearchAgent` (`research.py`) is a loop around `LLM.complete`. It works with any provider.
- `SdkResearchAgent` (`sdk_research.py`) is a Claude Agent SDK session, which decides its own steps.

An SDK session gets only the built-in `WebSearch` and the engine's own tools (`fetch`, `grep`, `links`, `extract`,
`finish`), served from inside the engine process. It has no shell, no file access and none of your Claude Code settings.
Search results are leads only: the single way to record evidence is through the engine's tools, which check it against a
saved document. A failed claim is returned once for correction, then recorded as rejected.

Each session has its own token allowance, so one cannot starve another. Once 80% of it or all but three turns are used, a
hook refuses every tool except `finish`. The session is cut off at 125%. If that happens while it is correcting refused
claims, the claims that did pass are kept.

Sessions use Claude Sonnet 5.6 by default, because the engine catches false claims whichever model makes them. Everything
else uses Claude Opus 5.6, apart from routine calls (see "Which model does what").

Sessions also count against the total token budget. Tokens read from the prompt cache are not counted, so the figure is lower
than the total the model processed. Transcripts are saved in `llm_calls/`.

The SDK is used for research only. Framing, modelling and critique need one structured answer each, with no tools.

## How each principle is enforced

| Principle | Mechanism |
|---|---|
| The LLM is not a probability generator | No schema has a field for the answer. The probability is computed only in `runner.py`. |
| Not domain-specific | Engine code contains no domain terms (a test checks this). Domain content exists only in LLM output. |
| Traceable parameters | Each parameter is `definition`, `personal`, `evidence`, `estimated` or `assumption`. `evidence` must cite verified items whose value is consistent with the distribution. `estimated` must be computed from a cited dataset by generated code. |
| No hidden numbers | A static check rejects numeric literals in model code, apart from unit constants. |
| No fabricated statistics | A scalar finding needs a verbatim quote that is found in the saved document and contains the value. Datasets are produced by running extraction code on the saved document. Failures stay in the registry as rejected and cannot be cited. |
| History is observed, not simulated | Datasets reach the model as `data`. Rows dated after the as-of date are rejected. |
| Explicit dependencies | Dependency edges must form a DAG over declared names. Parameter correlations use a Gaussian copula. Structural dependence lives in the code. |
| Data stays out of the LLM context | Documents and CSVs live on disk. The LLM sees previews, grep hits and summary statistics. |
| Tested against a real life | Facts about the path really lived never reach a model prompt and are compared with the simulation. |
| It can decline | See below. |

## Two kinds of uncertainty

Each parameter is tagged `aleatory` (luck) or `epistemic` (we do not know). A nested simulation draws the epistemic
parameters in an outer loop, which gives a distribution over the *probability itself*. The verdict rules use its 90% width:

The outer loop draws 2,000 people with 100 lives each, and the spread that is only simulation noise is removed. For the
same work, many people with few lives place the ends of a range better than the reverse, but below about 100 lives each
the ends get distorted. If few lives meet the condition, each person gets more lives and there are fewer people.

- Not knowing the world: too wide with personal inputs held at their medians → `insufficient_evidence`, no headline number.
- Not knowing the person: unknown personal inputs move the answer a lot → `conditional_estimate`, shown by input value.

Some unknowns appear only once a model exists: a taste or a talent that no source can settle, yet decides the result. The
model may attach a question to such an assumption (`ask`), with answers that split its range. The rules then treat it as
not knowing the person. The runner reports the probability for each answer, taken from the same simulated lives, so the
answers add up to the overall figure. In a terminal the engine asks, cuts the range to the chosen part and simulates
again. No LLM turns an answer into a number. Limits on misuse: only assumptions qualify, at most four, every answer must
cover at least 3% of the range, and the critic checks that the question really is about the person. Where one answer ends
and the next begins remains the model's assumption.

## Checking against the real life

If the person lived one of the paths, what they say about it becomes `facts`: values of tracks and events in that scenario.

1. Facts are kept out of the planning, modelling and review prompts, so the model cannot be fitted to them. They are used
   only on the final model.
2. The runner shows where each fact falls among lives simulated without it.
3. It weights simulated lives by how closely their real path matches (Gaussian closeness: typically within 10% of the
   simulated 5-95% spread, or 2% of the stated number; half a year for dates), then redraws people by weight. Traits and
   shared luck implied by the facts carry over to the other paths.
4. The 90% range is computed again: for each matching person, the chance over new luck that also agrees with the facts.
   People who match rarely get more lives, because leaving them out would make the range too narrow, and the part of the
   spread that is only simulation noise is removed.

Fewer than 400 effective matches among up to 1.2 million lives gives `insufficient_evidence`. Matching narrows only what
the facts bear on; it does not show that the model's causes are right. If this step fails or takes too long, the run keeps
its uncalibrated result and says so.

## Looking backwards

**Story reader** (`story.py`). One prompt sorts free text into decisions with their options, circumstances, numbers,
failures, topics to research and questions. The engine then removes circumstances, numbers, failures and decisions whose
quote is not in the story, and numbers that do not stand in their quote; the page lists what was left out. An option without a quote is
marked as suggested. Topics that contain one of the person's own figures of 100 or more are dropped. The person answers and
corrects in free text, and the story is read again, at most four times.

**Backward solver** (`backward.py`). It takes a model of one step: `start`, `luck`, `step`, `failed`. Its states must hold
everything that matters for the future, at most about four of them.

1. Draw 2,000 versions of what is unknown. A particle filter gives each a weight: how well lives with the real choices match
   the facts and the date of the failure.
2. For about 60 of the versions that fit, solve V backwards on a grid by dynamic programming: at every moment the lowest
   chance of the failure over the options open then. Options exist only at the person's real decision moments.
3. Follow matching lives through V. A decision costs Q(real option) - V; the rest of every change is luck. The parts add up
   exactly to 1 minus the risk at the start.
4. Report for each decision how often it was the costliest, the first, or no mistake at all (less than 5 points). The point
   of no return is when V stays at 90% or more before the failure happens.
5. Simulate every option directly, followed by the best choices. If that differs from the solver by more than 5 points, the
   grid is not good enough and the result says so.

Fewer than 20 effective versions that fit, even after a search, gives no answer. Each version treats its unknowns as known to the person, so the
cost of not knowing oneself is not counted. Each failure is solved on its own, and decisions after it are left out.

**From story to answer** (`lookback.py`, page in `lookback_report.py`), started by `crossroads lookback`:

1. Research agents look up the story's topics with the usual evidence checks. They see only the questions, never the story.
2. One prompt writes a step model: spec (states, parameters, facts, decisions left out and why) and code. Fixed rules check
   it: sources for every parameter, numbers that agree with the story, no unexplained number in the code, every option
   mentioned. It is then run at a small size. Up to `model_repairs` corrections.
3. A critic reviews it. Author and critic see diagnostics, such as how many versions fit and how the facts compare, but
   not which choice looks bad, so the model cannot be steered towards a verdict.
4. The full run. If the story reader suggested options that the person did not name, the life is solved a second time
   without them, and that answer comes first. Fixed rules then decide between an estimate, one with reservations (open
   objections, or no number from evidence), and no reliable answer.

**The luck the solver looks at.** One normal source gets 25 equally likely points, two share a Fibonacci lattice of 55,
three get 5 each. The lattice is turned so that its two sources are exactly uncorrelated; without that they were not.

**The life map** (`lifemap.html`, filled by `life_map`). For every version of the unknowns and every combination of choices
the final run saves how many lives fail, a slice of V over the first state, and a few lives under the same luck. The browser
only weighs the versions anew, so answers and other choices take effect at once and nothing leaves the page. An answer keeps
one third of the versions; with fewer than 12 left the page refuses to answer. On this map the best choices still follow
after every point, while the count of failing lives keeps to the chosen route.

The page opens with the costliest mistake, or says that there was none, by the rules of `headline` and `passed`; the page repeats
them in its script because answers change the result. It marks two things apart: the costliest mistake, and the entry into the
danger zone (average risk above 50% for good), which is often luck. "Play it back" runs from the failure back over both and then
branches off with the better choice.

There are three zones, because V also depends on the states that the map does not show. `risk` is the zone around lives that
start over. `near` is the zone around the real life, which had luck that few of those share: drawn over `risk`, a life seemed to
enter the zone while still outside it. `beyond` is the zone around lives that branched off with another choice; it is
an average over all versions, so it does not follow answers, and the page says so.

**Which answer matters** (`matters` in `backward.py`). Each unknown splits the versions into a lower and an upper half. It
counts only if the verdict changes more between them than the largest change in 95% of random reassignments. With dozens of
unknowns some always seem to matter; this removes them. Often none is left, and the page says so.

**Which model does what.** `complete(routine=True)` sends a call to Sonnet: reading the story, and repairs that fixed rules
check afterwards. Writing, revising and reviewing a model stay with Opus, and so does the last repair attempt. Research
sessions use Sonnet at low effort, because the engine checks each finding against its source. Measurements are in
`docs/EVALUATION.md`. An explicit `--model` is used for everything except research.

**Gentle mode.** Long calculations start with `taskpolicy -b` on macOS, which keeps them on the efficiency cores at a low
clock, and with `nice` elsewhere, which only gives way to other programs. They get ten times the time limit. `--fast` or
`CROSSROADS_FAST=1` turns it off.

**GPU.** V for one grid point does not depend on its neighbours, so the GPU finds thousands at once. The model stays generated Python: `shader.py`
runs its `step` and `failed` on symbols, which record the arithmetic, and writes that as a shader. Numbers that differ between versions go into a
table, so one model needs only a few shaders. `backward.py` then runs twice in the sandbox: up to the solver, and from there on. In between,
`gpu.py` runs the shaders outside the sandbox, which has no access to the GPU. It never runs the model: it reads numbers and shader text, and
WebGPU keeps shaders away from files and foreign memory. A model that symbols cannot follow, such as one with `if` on a state, is solved on the
processor, and so is everything without the optional package `wgpu`. V is on disk for a moment, at most 8 GB. The GPU has 32-bit numbers only.

**Search in rounds** (`search` in `backward.py`). With many facts hardly any version drawn blindly fits. If fewer fit than there will be solves,
versions are drawn again near those that fitted best, first by a loose standard and then a stricter one, in up to 11 rounds. Each
version weighs its fit times its chance under the original ranges over its chance under all rounds together, so searching does not favour
what it finds. One in ten is always drawn from the whole range. This is population Monte Carlo: simulation, not machine learning. It runs twice from
different random starts. If the two disagree on the costliest mistake by more than 25 points, the answer gets a reservation. Its limit is several narrow,
separate groups of versions that fit: few versions count then, and below 20 there is no answer.

**Records** (`records.py`, `--records FILE.csv`). A table of dated figures becomes facts by code alone. The model writer sees the columns, the period and the usual size
of the figures, not how they moved, or it would build that into the parameters and the figures would count twice. It names the columns
that show a state, how to take them over a step, and how closely to match. Diagnostics say by how many tolerances the fitting lives miss the records, without
the figures. More than 2 gives the answer a reservation. A fact that the story and the records both give counts once. The final run
is done a second time without the records, so that the page can say what they changed.

**A finer grid.** If the solver and direct simulation differ by more than 5 points in the final run, it is repeated with the cells of the grid halved as far as
limits allow; on the GPU that may take four times the usual work. The limit of 5 points stays.

**No hindsight.** The engine cuts every dataset to the rows dated up to the moment being computed, so a model cannot look
ahead. An optional function `seen` tells which recorded luck really happened. It is applied only to the life as lived, so
the solver still treats that luck as uncertain beforehand.

## Risk over time

`crossroads trace` takes a path that ended in a failure (an event of the experiment) and reports the chance of that failure
at each moment. At moment t a simulated life counts by how closely it matches the facts dated up to t, with the same margins
as above. Whatever really came later must not have happened in it by t. A second curve uses no facts except that the
failure had not happened yet, which separates what the facts add from the effect of time passing. A moment with fewer than
400 effective matches gets no value. It uses the saved model unchanged and cannot separate decisions from luck.

## What a choice cost

`choice_costs` in `runner.py` runs when a job has `choices`; no command uses it yet. A decision has a date and alternatives,
each a change to the settings of the real scenario. Lives that match the facts known by then go on twice under the same
luck, once with each choice. The cost is the difference in the chance of failure. Later real choices stay in both versions.

A decision counts as costly from 5 points and 3 standard errors. Decisions whose costs cannot be told apart are named
together, and none may qualify. A decision with fewer than 400 effective matches is listed as unmeasured. The run stops if
a choice changes anything before its date, or changes nothing at all.

## Close calls

If the width that decides between an estimate and none is within 5 points of the limit, and nothing else blocks the
estimate, the report and the terminal say so. The status itself does not change.

## When it declines

Too many critical research questions left unanswered, or an unresolved fatal criticism, also gives `insufficient_evidence`.

The critic is not shown the headline probability, so refinement cannot steer towards a preferred answer.

## Budgets

Research may use 60% of the tokens: 70% of that in the first round, the rest for questions the critic adds, split evenly
between the sessions of a round. A revision is refused if less than 15% of all tokens would be left, so that a revised
model can still be reviewed. Without that, the last reviewed version stands. A model that fails its own plausibility checks
gets another round even if the critic accepts it.

`--reuse` starts a new experiment from the framing, evidence and models of an earlier one, and only improves the model.

A model has at most 60 parameters. Revisions and repairs are returned as edits to the code and spec, not as a new program.

Moving one parameter at a time was about 90% of the simulation work, so it uses 4,000 lives per point instead of 20,000.
This part and the nested simulation are spread over up to four processes; the number of processes does not affect results.

## Sandbox

Generated code passes an import allowlist and then runs in a separate process with no network, no view of the home
directory, writes limited to its own folder, and CPU and time limits. This uses `sandbox-exec` on macOS and `bwrap` on
Linux. If neither exists the engine refuses to run unless `--unsafe-no-sandbox` is passed.
