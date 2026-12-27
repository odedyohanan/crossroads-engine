# Records beside the story

Milestone 11, planned and **built on 2026-12-26**, all five steps. Results: "Do records beside the story help?" in [EVALUATION.md](EVALUATION.md); how it works:
"Search in rounds" and "Records" in [ARCHITECTURE.md](ARCHITECTURE.md). What follows is the plan as it was, with the differences listed here:

- The search uses the versions of all rounds, not only the last. Learning from one round fell apart with 19 unknowns and tight facts.
- "Set margin" for two starts: 25 points. Typical miss of the records that brings a reservation: 2 tolerances.
- A final run whose grid is too coarse is repeated on a finer one. The first live run needed it.
- The hidden world is the runner's diary, in two versions. The five steps cost $38, not $27.

## Why

A story gives a few round figures. In `coffee-b` they could not tell whether the renovation raised sales, so one of three runs named the wrong
answer and all three found about half of the true cost. The shop's monthly books show it: sales rose by 1% in the month of the renovation.

`lookback` would take a table of dated figures beside the story. Not only books: a training diary, bank balances, weights or marks work the same
way. So the engine says "records", never "books".

## Tried first, without model calls

The saved models of `coffee-b` were given sales and cash for every quarter from the books: 36 facts in place of 6. The true cost is 23 points.

| `coffee-b-3` | Versions that fit | Rise in sales (true: 1%) | No real mistake | Renovation costliest | Cost |
|---|---|---|---|---|---|
| Story only, as now | 260 of 6,000 | 5.8% | 54% | 45% | +9 |
| 36 facts, matched as now | 5 of 6,000: no answer, 20 are needed | | | | |
| 36 facts, search in rounds, loose | 1,307 and 959 of 4,400 | 4.3%, 4.2% | 35%, 40% | 65%, 60% | +12, +12 |
| 36 facts, search in rounds, tight | 63 and 321 of 4,400 | 2.9%, 2.6% | 30%, 26% | 70%, 74% | +16, +15 |

Two figures: two random starts. Loose is 3% of sales and 1,500 euros, tight is half of that. A search took 6 to 10 seconds at full speed.

- **Records help only with a better search.** The matching of today breaks down.
- **The cost is still too low.** Records narrow what is unknown but do not repair a model that gives the renovation other benefits.
- **How tight is a real choice**, and the number of fitting versions still swings between starts when it is tight.
- This was tried on the case that prompted it, so it shows that the method runs, not that it is right elsewhere.

## Design

1. **Input.** `crossroads lookback stories/NAME --records FILE.csv`, copied into the story folder, which git ignores. One row per date and one column per
   figure. Code finds the dates and the numbers and refuses what it cannot read.
2. **What the model writer sees:** the columns, the period, typical size, and gaps. Not how a figure moved around a decision: it would build that into
   the parameters, and the same records would then count twice. Records never go into web searches.
3. **Which column is which state.** The writer says, for each state it can, which columns to add or subtract, whether to take the sum, mean or last value
   of a step, and how closely to match. Code makes the facts from that, so no figure passes through an LLM. The reviewer checks the match.
4. **Search in rounds** (`prepare` in `backward.py`), used only when too few versions fit at first. Draw versions, see which fit loosely, draw new ones near
   those, and tighten. Each version of the last round is weighed by its fit times how likely the draw was before over how likely it was now, so
   the search does not bias the answer. One in ten is always drawn from the whole range. This is population Monte Carlo: simulation, not machine learning.
5. **Two starts.** If they disagree on the costliest mistake by more than a set margin, the report says the answer is not steady.
6. **Report:** what the records narrowed, and the answer with and without them.

## Steps

| | Step | Done when | Model calls |
|---|---|---|---|
| 1 | Search in rounds | On small models with an exact answer it gives that answer; saved models that fit well today keep theirs within noise | none |
| 2 | Read records, turn them into facts | Tests with gaps, odd dates, other units | none |
| 3 | Prompts, reviewer, report | One live run on `coffee-b` | about $1 |
| 4 | `coffee-a` and `coffee-b` with records, three runs each, earlier research reused | Both pass the main mark; costs are closer to the truth than without | about $6 |
| 5 | **A new hidden world of another kind**, with marks written first | It passes; this is the only real test, as the coffee shops shaped the design | about $20 |

Costs are taken from the runs so far: $1.00 for one with reused research, $3.5 on average for one from scratch. Stop after step 1 if the exact answers are missed.

## Risks

- **False certainty.** Many facts make a wrong model look sure. The report must show whether the best versions really follow the records.
- **Facts that hang together.** Cash at the end of each quarter carries the error of the last one. Lives follow luck step by step, which covers part of this.
- **Several separate groups of versions that fit.** A search can miss one; the second start is there to notice.
- **Unsteady when tight**, as seen above. More lives per version help, and cost time.
- **Privacy.** Records are more revealing than a story. The writer sees only the summary, but that does go to the model provider.

## Left out

- Finding dates of decisions in the records, or judging them. The story does that.
- Reading PDFs, bank exports in odd formats, or several files.
- Filling gaps: a missing month is just no fact.

## To decide (settled: the diary, and the cost)

1. What the new hidden world is about. Proposed: a runner's training diary with weekly distance and pain, where one decision led to the injury. It is far
   from money, and shows whether records are as generic as they should be.
2. Whether about $27 of model use is fine.
