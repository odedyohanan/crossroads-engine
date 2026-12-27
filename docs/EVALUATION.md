# Prototype evaluation

The saved runs behind these results are not part of this repository; see [experiments/README.md](../experiments/README.md).

Question: is model construction dynamic, or does the engine only handle one kind of problem?

Two hypotheses were run on live public data, as of 2026-12-24, with the same engine code paths and prompts for modelling.

| | Mortgage in Moscow | Passing JLPT N2 |
|---|---|---|
| Structure the model chose | Month-by-month loan balance, competing risks (full payoff, refinancing), income limit | Exam-by-exam attempts, study hours against hours needed, hazard of quitting |
| Fitted from data | Response of early repayment to deposit rates; Moscow-to-Russia rate and term gaps | Exam turnout rate |
| Observed history used as input | Monthly rates, terms, debt, early repayments, wages | Sittings held, including pandemic closures |
| Model versions | 3 (revise, revise, accept) | 2 (revise, accept) |
| Result, counterfactual vs actual | 67% vs 32% | 12% vs 3% |
| 90% range over everything unknown | 11% to 100% | 0% to 56% |
| Same, personal facts held at typical values | 43% to 100% | 0% to 17% |
| Verdict | Conditional | Conditional |
| Rerun with the same seed | Identical | Identical |

The programs share no structure beyond the `simulate()` interface, and a test asserts that the engine source contains no
terms from the first domain. So model construction is dynamic across these two. Two cases do not establish generality.

## A complete run on a local Claude login

The language question was run again on 2026-12-25 with `--provider claude-cli`, so every call was a separate, real model
call and each research question had its own Claude Agent SDK session.

| | Bridge run | Agent SDK run |
|---|---|---|
| Counterfactual vs actual | 12% vs 3% | 13% vs 5% |
| 90% range over everything unknown | 0% to 56% | 0% to 64% |
| Same, personal facts held at typical values | 0% to 17% | 0% to 51% |
| Verdict | Conditional | Conditional |
| Rerun with the same seed | Identical | Identical |

It used 760,000 tokens (cache reads not counted) and 35 minutes, 26 of them in one research session. The three sessions
recorded 81 verified items, including official N2 results for each sitting from December 2020 to December 2025.

- Similar averages from two separately built models are mildly reassuring, not proof: both rest on the same kinds of
  assumption, and the ranges differ a lot.
- 21 of the 42 parameters are assumptions. No source gives the chance of passing by hours studied.
- The reviewer had the model's persistence raised from what the course data implied (roughly 15-20% still studying after
  three years) to an assumed 50%. That is explained in the report, but it moved the model away from its evidence.

An earlier attempt the same day, with smaller token limits and before the fix below, gave 4% vs 1% from incomplete
evidence. It is not kept in `experiments/`.

## How the model was called in the first two runs

No API key or valid `claude` login was available, so both runs used the `bridge` provider with Claude subagents answering
the prompts. They were told to use only the prompt. This differs from stateless API calls:

- One agent answered all research threads of an experiment, so findings could leak between tasks.
- In the language run the same agent wrote and reviewed the model, so its "accept" is weak evidence. In the mortgage run
  the reviewer was a separate agent.
- The `anthropic` and `openai` providers have not completed a real call.

## What the runs exposed

Fixed, and covered by tests where practical:

- Verification rejected genuine spreadsheets because comma-separated cells were read as one number. The first mortgage run
  was stopped and restarted after this fix. The language run was not affected.
- Bing's RSS feed returned irrelevant pages and parallel agents hit Wikipedia's rate limit. Search now uses throttled
  Wikipedia and Crossref, plus Brave when `BRAVE_API_KEY` is set (that path is untested). The language run predates this.
- The sandbox allowed listing the names of files in the home folder.
- Agent SDK sessions stopped by the token limit lost all their single-number findings, which are reported only at the end.
  Near its limits an agent may now only finish. This worked in a live session with a tight limit.
- Session tokens were undercounted while running, because the SDK reports output length only at the end. The engine now
  estimates it from the text. Added after the run above and covered by a unit test, not yet by a live run. The step
  counts in that run's log are too high for a related reason.

Open:

- **Search is the weakest part of the built-in loop.** Without a search key, its agents mostly reach sources they already
  know. Agent SDK sessions have real web search.
- **Research time is not limited**, only tokens and turns. One session took 26 minutes, mostly downloading.
- **Verification covers numbers, not meanings.** A real number with the wrong label passes. This happened: American Sign
  Language is labelled "Language" in the language run's enrolment data.
- **Calibration is not validation.** In the mortgage run a multiplier was added after the reviewer compared simulated with
  observed early repayment, so that check no longer tests the model independently.
- **The world-uncertainty limit (60 points) is a judgement.** The mortgage result, at 57 points, only just avoids
  "insufficient evidence".
- Parallel tasks do not share documents or findings.

## Cafe or office job (life paths)

An invented person in Krakow, two runs with the same answers, 2026-12-25. Both verdicts: insufficient evidence.

| | `cafe-or-job` | `cafe-or-job-2` |
|---|---|---|
| Limits | 1.1M tokens, shared | 2M tokens, separate allowances |
| Tokens, time | 1.22M, 41 min with the interview | 1.76M, 34 min without an interview |
| Research | 1 of 3 critical questions in the first round found nothing; follow-ups had no budget | all 8 questions partly answered |
| Verified evidence | 132 after the first round | 171 |
| Model versions, reviews | 2, 1 | 3, 3 (accepted) |
| Parameters | 139, version 2 | 60 |
| One simulation | about 2 minutes | 5 to 8 seconds |
| Range for one fixed person | 12% to 91% | 13% to 95% |

- The second run reproduces exactly; another seed moves the probability from 54.2% to 53.8%.
- It fails one of its own checks narrowly: 44.2% of cafes open after two years, against at least 45%.
- Two assumptions about how well cafe life suits this person move the probability by 39 and 32 points. No public data can
  settle them. As an experiment outside the engine, counting them as differences between lives instead of ignorance
  narrows the 90% range over all unknowns from 8-96% to 27-78%.
- Revisions by edits still took 290 and 368 seconds, so they saved less time than expected.
- "Stayed employed" shows 0% because the outcome compares the cafe life with that same life.

### With questions about the person: `cafe-or-job-3`

Continues the model of `cafe-or-job-2` on the same evidence: 10 minutes, 743k tokens, no new research. Verdict:
conditional estimate. All checks pass with every earlier range unchanged; a wrong demand formula was the cause of the
early closures.

- Overall 54%, 6% to 96% over everything unknown. Another seed gives 53.7%.
- By how whole days of serving people felt: 29%, 43%, 66%, 83%. By how free the person felt with fixed hours: 26% to 79%.
- With the lowest, second, third and highest answer to both: 20%, 39%, 70%, 84%.
- **It passes narrowly.** With personal unknowns held at typical values the range is 29% to 88%, 59 points wide; the limit
  is 60.
- The questions are sensible proxies, but the link from an answer to a range of the parameter is assumed.
- "Better" counts any difference. In about a third of lives the two paths differ by less than a quarter of a point.

### Checked against a real life: `cafe-or-job-real-life`

The model of `cafe-or-job-3`, with five **invented** facts for the invented person: 250,000 PLN saved today, freedom 5
today, day enjoyment 4 in 2022, no burnout, a new office job in 2021. No model calls, 1 minute 40 seconds.

- The model can produce this life: about 2,572 effective matches among 1.2 million. The enjoyment figure is the unusual
  one; 6% of simulated lives lie below it.
- People like this: 60% (7% to 99%), against 54% (6% to 96%) for everyone. **The facts hardly narrow the range**, because an
  office life says little about how cafe life would suit someone. The questions about the person matter far more: 20% to
  94% by the answer about serving people.
- With personal unknowns held, the range is 36% to 96%, just inside the 60-point limit. Its ends carry sampling error of
  up to about 5 points, so this verdict could go either way with another seed.
- Savings of 900,000 PLN, far outside the simulated 202,000 to 352,000, are refused as a life the model does not produce.

Other seeds give 60% and 61%, but widths of 63 and 58 points with personal unknowns held, so the verdict really is a toss-up.

The method itself was checked on small models with a known exact answer. Average probabilities agree within 1 point and
the ends of the ranges within 5. That check exposed an error in the first version: it dropped people who rarely match, so
the low end came out as 60% instead of 46%.

### Risk over time: `cafe-or-job-traced`

The model of `cafe-or-job-3`, with six **invented** facts, fixed before seeing any result, about a cafe that closes in
2021.75. No model calls, about 20 seconds. Chance of closing by the end of 2026:

| Moment | Knowing the facts so far | Knowing only that it is still open |
|---|---|---|
| Start, 2019.5 | 78% | 78% |
| Mid-2020, before the savings figure | 78% | 72% |
| Mid-2020, savings 32,000 | 94% | 72% |
| 2021.2, savings 24,000 | 82% | 60% |
| 2021.7, just before closing | 67% | 50% |

- One fact, savings in mid-2020, moves the curve by 16 points. The other four before the closure move it by 1 or 2 each.
- **The risk passes 90% and then falls to 67%**, because the cafe lived on. Passing a set level is not a point of no return.
- The risk is high from the start, partly because every simulated life already contains the pandemic.
- Over eight seeds the shape is the same; the last point before closing ranges from 67% to 70%, the savings jump about
  1 point. The stated error covers most of this but not all.
- How the curve depends on the matching margins has not been tested.
- On small models with a known exact answer the curve agrees within 2 points.

## How steady the ranges are

The saved experiments drew each 90% range from 200 people. New runs use 2,000 and remove simulation noise. Typical error
of the ends of a range over 8 to 12 seeds, in points, against a reference of 12,000 people:

| Model | Personal unknowns | Before (low, high) | Now (low, high) |
|---|---|---|---|
| `cafe-or-job-3` | drawn | 2.1, 0.7 | 0.9, 0.3 |
| `cafe-or-job-3` | held | 2.3, 1.2 | 0.6, 0.3 |
| `moscow-mortgage` | drawn | 1.8, 0.1 | 0.5, 0.0 |
| `moscow-mortgage` | held | 2.7, 2.9 | 0.8, 0.8 |
| `japanese-n2-agent-sdk` | drawn | 0.1, 4.8 | 0.0, 2.1 |
| `japanese-n2-agent-sdk` | held | 0.1, 4.8 | 0.0, 1.8 |

What this changes for the saved results, which are kept as they ran (width with personal unknowns held; the limit is 60):

- `moscow-mortgage`: 57 points as saved, 59 to 61 now. **It sits on the limit**, so its conditional estimate could as well
  have been "insufficient evidence".
- `japanese-n2-agent-sdk`: 51 as saved, 57 to 61 now. The same holds.
- `cafe-or-job-3`: 59 as saved, 57 to 59 now. It passes, still narrowly.
- `cafe-or-job-2` and `japanese-n2`: same side of the limit as before.

The reports of `moscow-mortgage`, `cafe-or-job-3` and `cafe-or-job-real-life` now carry a "Close call" warning. The report
of `japanese-n2-agent-sdk` does not, because its saved width of 51 is not near the limit; a new run would be flagged.

Ranges for people who went like a real life still use as few as 200 people when such lives are rare, and stay rougher.

## Cost, time and model choice for `lookback`

Measured on 2026-12-25, mostly on an invented story. Dollars are what the Claude CLI reports as the API price. Every row is
one try, so small differences mean nothing.

| Task | Haiku 5.5 | Sonnet 5.6 | Opus 5.6 | Chosen |
|---|---|---|---|---|
| Read a story | missed the failure and a decision, $0.004 | complete, $0.05 | complete, $0.11 | Sonnet |
| Repair a broken rule | broke another rule, $0.03 | correct, $0.42 | correct, $0.92 | Sonnet, last try Opus |
| Review a model with two known flaws | false alarms, $0.02 | found one, $0.46 | found both | Opus |
| Write a model | broke one rule, $0.01 | unreadable in two fields, $0.14 | not compared | Opus |
| Revise a model | not tried | broke two rules, $0.62 | accepted by the reviewer | Opus |
| Research three topics, medium effort | 5 verified findings, two topics failed, $0.28 | 38 findings, $1.55 | not tried | |
| Research three topics, other effort | high: 11 findings, two topics failed, $0.28 | low: 42 findings, $1.25 | not tried | Sonnet, low |

- One Haiku session at high effort and one earlier Sonnet attempt failed to start while the computer was fully loaded.
- Turning off prompt caching for single calls halves the price of their input, because nothing ever read the cache.
- Numba was rejected: it cannot compile generated models, and interpolation is about a third of the time. **Measured again on 2026-12-26:**
  interpolation is 55 to 87% of a solve in three models, so that call now uses NumPy instead of SciPy, which halved the time of a whole job ([benchmarks/languages](../benchmarks/languages/README.md)).
- **Fewer points of luck, better answers.** Against a 35 by 35 grid, over the last eight steps of one model with three
  versions of its unknowns: 9 by 9 points are off by 0.07 points on average and 5.4 at worst; the lattice of 55 by 0.03 and 3.2.

| Same job, 22 versions, on an M3 Pro | Time | Processor time |
|---|---|---|
| Full speed, all 11 cores | 25 s | 214 s |
| `taskpolicy -c utility` | 27 s | 220 s |
| `taskpolicy -b` (gentle, the default) | 208 s | 925 s |

The `utility` class saves nothing. Heat and noise were not measured, only the time.

**On the GPU, 2026-12-26.** The same generated models, translated into shaders. For 21 saved invented models with two versions each, V differs
from the 64-bit solver by at most 0.015 percentage points at any grid point and moment (`benchmarks/languages/translate_check.py`). Whole jobs in the
sandbox, each run once (`sandboxed_job.py`), the processor already with the faster lookup:

| Job | Solves | Processor | GPU |
|---|---|---|---|
| `loan-1`, full speed | 160 | 69 s | 13 s |
| `coffee-b-2`, full speed | 40 | 91 s | 11 s |
| `coffee-b-2`, full speed | 160 | not run | 17 s |
| `loan-1`, gentle | 22 | 156 s | 49 s |
| `loan-1`, gentle | 160 | not run | 84 s |

**Live**, an invented story with its earlier research, quiet mode: 5 and a half minutes in all, $1.00, the full solve with its report 41 s. The new model was
solved on the GPU, matched the processor to 0.0001 points in three versions, and its solver gap was 0.6 points.

**What was left on the processor, later that day.** Processor seconds of one full job, estimated on one core from a few versions:

| Part | `loan-1` before, after | `coffee-b-1` before, after |
|---|---|---|
| Fitting 6,000 versions to the facts | 19, 5 | 12, 12 |
| Lives that branch off at each decision | 6, 1 | 52, 10 |
| Ledger of the real life | 6, 1 | 17, 3 |

Two changes: what `seen` reads from history is kept for all versions alike in what it looked at, and a model moves a few lives under all combinations
of luck in one call. Results of nine saved models were identical to the last digit. Whole jobs of 160 solves on the GPU, once each: `loan-1` 7.5 s
(13 s before) and 42 s in gentle mode (84 s before); `coffee-b-2` 15 s (17 s before); `coffee-b-1` 14 s, gentle 103 s. The fitting stays on the processor: a
shader needs every version recorded first, about 30 s of processor time for `loan-1`, more than the fitting itself took.

The ledgers agreed to 0.001 points in the three comparisons. With the NumPy lookup in place Numba made whole jobs only 8 and 17% faster, for
142 MB of packages, so it was dropped.

## Is `lookback` generic?

Checked on 2026-12-26 with the example the idea was explained with: a loan, a lost client, costs not cut, savings gone.

- **Exact:** an abstract model with two choices, one blow and one end gives the risks 15, 27, 45, 80 and 100% and the parts
  +12, +18, +35, +20 exactly (`test_the_table_the_idea_was_explained_with`).
- **Live, from four sentences without any number**, and from a second invented story of the same shape about a runner's foot.
  Each took about half an hour, most of it the gentle final solve, about 430,000 tokens and $3. Suggested options included:

| | Loan and costs | Runner |
|---|---|---|
| Risk before the first choice | 32% | 1% |
| First choice | loan +6 | doubled the distance +17 |
| Luck | +14 | -16 |
| Second choice | did not cut costs +18 | ran the marathon injured +74 |
| Luck until the failure | +30 | +24 |
| Most often the first mistake | costs, 48% of versions | distance, 55% |
| Most often the costliest | costs, 59% | marathon, 95% |
| Point of no return | 52%, late 2021 | 74%, late 2017 |

- With so little said, most numbers are assumptions, so these answers are typical of such stories, not findings about a person.
- The status "Answer" means that the reliability rules passed. It does not say that the story contained enough detail.

## Is `lookback` steady, and right where the answer is obvious?

Run on 2026-12-26: four invented stories, three runs each from scratch, with marks written before the first run
([evaluations/PASS_MARKS.md](../evaluations/PASS_MARKS.md)). About two hours, $24. No run was repeated or left out.
**All four stories pass.** Suggested options included:

| Story | Should be | Share of versions in which that was so | Cost of the decision |
|---|---|---|---|
| `luck` | no real mistake | 100%, 100%, 100% | 0 |
| `glaring` | not copying the disk, 2018 | 99%, 100%, 99% | +45, +50, +46 |
| `harmless` | skipping the course, 2019 | 100%, 99%, 98% | +48, +43, +66 |
| `loan` | the same each time: costs, 2021 | 60%, 66%, 56% | +18, +24, +13 |

What this does not show, and what went less well:

- **The easy stories gave their answers away.** They say "equally good", "the same disk", "came back healthy". The models then
  had little left to decide: in `glaring-1` the colour and the sorting change nothing in the code, and `glaring-3` leaves both
  decisions out. So `lookback` did not invent guilt, but this does not show that it finds a mistake the story does not point at.
- **The point of no return is not steady.** `loan`: reached in 96%, 57% and 45% of versions. `harmless`: 1%, 1% and 86%. It is a
  threshold at 90%, so a small difference between models flips it. There was no mark for this, so it did not count.
- `loan` with only the named options is no test: the story names no alternative to the loan, so only one decision can be blamed.
- `harmless-3` ended as a conditional answer, because no number in it came from verified evidence.
- One set of models, one seed for the solver, one wording for each story. Three runs do not give an error rate.

### A steadier point of no return

It used to be the share of versions whose risk rose above 90% for good. Many versions lie close to that line, so the share
jumped. Now it is the moment when the **average** risk passes 90% for good, with what caused it; without one, the page says how
often the failure could still be avoided after the last choice. New beside it is the **turning point**, the same at 50%.
From the saved results of the 12 runs, no new models:

| Story | Before: share above 90% | Turning point now | Still avoidable after the last choice |
|---|---|---|---|
| `loan` | 96%, 57%, 45% | late 2020, the lost client, in all three | 12%, 20%, 31% |
| `harmless` | 1%, 1%, 86% | 2019, skipping the course, in all three | 49%, 44%, 11% |
| `glaring` | 1%, 1%, 1% | 2018, not copying, in all three | 39%, 36%, 37% |
| `luck` | 0%, 0%, 0% | none, in all three | 100%, 98%, 95% |

- The level of 50% was chosen after seeing these runs, so they do not prove it steady. That needs new runs with a mark set first.
- Any level has an edge. In `harmless-3` the risk goes from 89% to 91%, which now counts as a point of no return; its model
  differs from the other two (91% against 55% and 58% soon after the choice), and no definition can hide that.
- Solving the first loan model (`stories/table`) again with fewer versions moved its turning point from the lost client to the costs, because its
  risk lay at 48 to 53% in between. The page says that a small step at that point means little.

## Does `lookback` find a hidden mistake?

Round 2, run on 2026-12-26: an invented coffee shop, simulated month by month in two versions with the same events and other figures.
`lookback` gets only the owner's story. World, truth and marks: `evaluations/coffee/` and the end of `evaluations/PASS_MARKS.md`.
**`coffee-a` passes. `coffee-b` fails the main mark**, which needs all three runs. With the options that the story names:

| Run | The mistake, true cost | Costliest in | No real mistake | Cost found | Main mark | Turning point, true date | Mark |
|---|---|---|---|---|---|---|---|
| a-1 | evenings, +21 | 86% | 6% | +21 | pass | 2014.5, 2014.5 | pass |
| a-2 | evenings, +21 | 91% | 4% | +18 | pass | 2014.5, 2014.5 | pass |
| a-3 | evenings, +21 | 89% | 7% | +17 | pass | 2014.5, 2014.5 | pass |
| b-1 | renovation, +23 | 78% | 22% | +12 | pass | 2014.5, 2015.0 | pass |
| b-2 | renovation, +23 | 72% | 28% | +11 | pass | 2014.4, 2015.0 | pass |
| b-3 | renovation, +23 | 45% | 54% | +9 | **fail** | 2014.5, 2015.0 | pass |

- No run called a harmless decision the costliest most often, and the two shops got different answers from the same events. So the
  figures were read, not guessed from what usually goes wrong.
- **Why `b-3` failed.** The renovation pays if it lifts sales by about 7%. The story gives sales before and after (17,000 and 17,500), but
  not what they would have been without it. `b-3` took 0 to 12% from studies of shop renovations and ended at about 5.5%; the truth is
  1%. `b-2` ended at 4.4%, with part of it fading, and found half of the true cost. The story leaves this open, so part of
  the doubt is right. Monthly books would show whether sales jumped in the month of the renovation.
- The turning point passed in all six runs, with its level of 50% fixed beforehand this time. The mark was wide: one year.
- `b-1` was stopped in its last calculation to free the computer. That was finished later the same day, by then on the GPU: 3 minutes in quiet mode.
  The verdict on the main mark stays, because `b-3` failed it.
- Four runs took 10 to 19 minutes each at full speed, two at a time. In quiet mode `a-1` took 28 minutes, and the last calculation of `b-1` was not done after an hour.
  `taskpolicy -B` on a running calculation did not make it faster.
- The five runs finished first cost $17.4 in all. The shops were adjusted until each had one clear mistake, so this is not a hard case.

## Do records beside the story help?

Run in the night of 2026-12-26, marks written beforehand (rounds 3 and 4 in `evaluations/PASS_MARKS.md`), quiet mode, two runs at a time. **Both rounds pass:
12 of 12 runs name the true mistake.** "Alone" is the same model without the records, so both columns share everything else.

| Run | True mistake, true cost | Costliest in, with records | Alone | Cost found, with records | Alone |
|---|---|---|---|---|---|
| books-a 1, 2, 3 | evenings, +21 | 98%, 94%, 91% | 81%, 41%, 65% | +26, +22, +19 | +19, +13, +23 |
| books-b 1, 2, 3 | renovation, +23 | 87%, 98%, 57% | 51%, 89%, 35% | +18, +22, +12 | +10, +18, +6 |
| diary-a 1, 2, 3 | join a club, +58 | 68%, 64%, 98% | 15%, 24%, 53% | +41, +40, +43 | +10, +13, +24 |
| diary-b 1, 2, 3 | thin shoes, +69 | 69%, 63%, 54% | 38%, 48%, 43% | +50, +24, +34 | +27, +20, +28 |

- **The diary is the real test**, because the shops shaped the design. The two stories differ in one digit, and the true mistake is another one. With the diary
  every run found it. From the story alone the models blamed the shoes most often in b, but also in one run of a, and in another tied them with the gymnastics.
- From the story alone 8 of these 12 models put the true mistake first and above "no real mistake"; with records 12.
- Average distance to the true cost, with records and alone: books-a 3 and 4 points, books-b 6 and 12, diary-a 17 and 42, diary-b 33 and 44.

What went less well:

- **Costs are still too low** in the harder cases. In diary-b about half of the true cost is found. The right decision is named, its size is not to be trusted. The reason is below.
- **Harmless decisions keep some blame.** Giving up gymnastics changes nothing in the hidden world but is the costliest in 2 to 23% of versions.
- **Two passes are narrow:** books-b 3 with 57% against 43% for no mistake, diary-b 3 with 54%.
- **With suggested options the diary answers change**, in four of six runs to another decision with 81 to 98%. The story reader suggests things such as running less when it hurt, which
  the hidden world does not have, so there is no true answer to compare with. It was reported, not marked.
- Turning points passed in the shops, 0.0 to 0.5 years off. In the diary there is no true one, and four of six runs name one.
- Both worlds are invented by the same author as the engine, with one clear mistake each. Three runs do not give an error rate.

What happened during the runs:

- `diary-b-1` was stopped by hand during its last calculation. Its model could not be turned into a shader, and the processor would have needed about 7 hours. The cause was
  a fault in `shader.py`: after `np.ones_like` a comparison gave Python's `True`, whose `~` is -2. In another place that could have given a wrong shader without a message. It was
  fixed, and the shaders of all 33 saved models were made with the old and the new version: only those of this model changed. The run was then finished with `finish`. The last four
  diary runs used the fixed translator. Nothing else in the engine changed during the two rounds.
- The scoring script first took the cost of the wrong decision for the shops, because mid 2012 and mid 2013 are equally far from "2013". Fixed after the first run. The marks did not change.
- Cost: $7.4 for round 3, $29.8 for round 4, $1.2 for the live run before them. The plan said about $27 in all. A diary run cost about $5 instead of $3.5, over half of it for research.
- Time in quiet mode: 10 to 29 minutes for a run with reused research, 36 to 51 minutes from scratch.

### Why are the costs too low?

Looked into on 2026-12-27, without model calls. **Mostly because the diary does not say more, not because the calculation is wrong.** The engine got the hidden world's own
equations and the same diary, so nothing a model writer does could be at fault. Cost of the true mistake, in points:

| What is known | diary-a | diary-b |
|---|---|---|
| Everything, also the runner's hidden condition each week (the "true cost" above) | +58 | +69 |
| Every figure of the world, but the condition only through the diary | +53 | +59 |
| The equations only; all nine figures uncertain | +52 | +42 |
| What the generated models found, average of three | +41 | +36 |

- **The true cost is out of reach.** It uses a state that no diary shows. The third row is what a perfect model writer could hope for, given the ranges assumed here for the figures.
- **Doubt pulls a large cost down.** The reported cost is an average over all versions that fit, also those in which another decision did the damage. Counting only versions that blame
  the true mistake, the six runs give 52, 57, 44 (a) and 68, 32, 50 (b).
- **On average the engine is not too low.** Sixteen runners with effects drawn from the assumed ranges, true equations, 48 decisions: true cost 17.9 on average, found 18.2, difference per
  runner 0.3 with a standard error of 2.3. Costs above 30 points were found too low (52 as 41), costs below 5 too high (1 as 6), as any careful estimate from thin facts must. The 90% range held the
  true cost in 94%, with 2 points of slack. The true mistake was named in 13 of 16. The diary test picked runners with one large mistake, so it could only show the low side.
- **What is left for the generated models** is about 11 points in a and 6 in b. `diary-b-2` (+24, range 3 to 61) is the only one of the 12 runs with records whose 90% range misses the truth.
- So the size must not be scaled up. The range is the honest answer, and the average alone misleads.

Weak points: the sixteen runners test uncertain effects only, with everything else known. In 9 of the 22 calculations the solver differed from simulation by
5 to 6 points, just over the engine's own limit, almost always towards a higher risk. The assumed ranges are mine. Scripts and results: `stories/evaluation/diary/costs/` (ignored by git).

### The search in rounds

| Check | Result |
|---|---|
| Straight-line motion with a random walk, 24 tight facts, exact answer known, two cases | means within 0.04 standard deviations and spreads within 4%, for each of the two searches |
| Same with correlated unknowns | in the tests, within 0.12 standard deviations |
| Six saved models that fit well, search forced | shares within 7 points of the saved ones, costs within 1.5; 1,800 to 5,900 versions fit in place of 210 to 3,850 |
| Four saved models, not forced | same answers as before |
| `coffee-b-3` with 36 tight facts | 4,500 of 38,000 versions fit; with the first design 32, and with today's blind drawing 4 |

The first design learned from the last round only. With 19 unknowns that fell apart when the facts were tight; now every round counts. Very narrow, separate groups of fitting versions
still leave few that count, which the program says.
