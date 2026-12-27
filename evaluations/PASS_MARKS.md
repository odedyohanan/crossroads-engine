# Is the answer of `lookback` steady, and right where the answer is obvious?

This is round 1. Round 2 is at the end.

Written on 2026-12-26, before any of these runs. Do not change the marks after seeing a result; add a new round instead.
The stories are invented. Each is read, researched, modelled and solved from scratch three times: 12 runs.

| Story | What it is | Passes if, in each of the three runs |
|---|---|---|
| `loan` | The example the idea was explained with; no obvious answer | the same decision is most often the costliest |
| `luck` | Pure bad luck | "no real mistake" is more common than any decision being the costliest |
| `glaring` | One glaring mistake, 2018 | the 2018 decision is most often the costliest, and more common than "no real mistake" |
| `harmless` | A journey in 2016 that looks reckless but did no harm; the mistake is in 2019 | the 2019 decision is most often the costliest, and more common than "no real mistake" |

- `loan`, `glaring` and `harmless` must pass both with only the options that the story names and with suggested options too.
  In `loan` the story names no alternative to the loan, so only the second answer really tests it.
- `luck` must pass with the options the story names. The other answer is reported but not marked: a suggested precaution
  may truly lower the risk.
- Decisions are matched by year, because every run names them anew.
- A run that ends without an answer ("insufficient evidence") does not pass.
- A run stopped by something outside the engine, such as a usage limit or the network, is repeated and noted.

Three runs show big problems. They do not give an error rate. Not covered: the same story in other words, and stories
where the truth is known but not obvious.

# Round 2: a hidden world with a known answer

Written on 2026-12-26, before any of these runs. An invented coffee shop is simulated month by month (`coffee/world.py`), in two
versions with the same events and other figures, so that another decision is the real mistake in each. `lookback` gets only
the story that `coffee/shop.py` writes from the books. The story names no mistake; what the choices cost has to follow from its figures.
The truth was calculated by the solver from the true figures and confirmed within 1 point by simulation without it:

| | `coffee-a` | `coffee-b` |
|---|---|---|
| Renovation on credit, 2012 | 0 | **+23** |
| Open in the evenings, 2013 | **+21** | 0 |
| Counter for cakes, 2015 | 0 | 0 |
| Turning point (50%) | mid 2014, after the chain opened | early 2015, after the chain opened |
| Point of no return (90%) | none | late 2015 |

Three runs each from scratch. With only the options that the story names:

1. **Main mark.** In each of the three runs the decision in bold is most often the costliest, and more common than "no real mistake".
2. **Turning point.** In each of the three runs it comes from luck, not from a decision, and lies within one year of the true one.
   This mark is separate: it tests the level of 50% that was chosen after round 1.

Reported, not marked: the answer with suggested options too, how close the costs are to the true ones, the first mistake and the
point of no return. The rules of round 1 for failed and interrupted runs hold. The shops were adjusted until one decision in each was clearly
the mistake; this was done with the true answers only, before `lookback` saw any story.

# Round 3: the coffee shops again, with their books

Written on 2026-12-26, before any of these runs. The shops, stories and research of round 2 are used again: run n takes the sorted story and the
evidence of run n of round 2, and gets the monthly books as records. Only the model, its review and the calculation are new.
The shops shaped the design of the records, so passing here shows that it works where it was meant to, not elsewhere.

1. **Main mark.** As in round 2, for both shops.
2. **Closer to the truth.** For each shop, the mean over its three runs of the distance between the cost of the true mistake and its true cost
   is smaller with the records than for the story alone, both taken from the same model.

Turning points are reported against the true ones, not marked again.

# Round 4: another hidden world, the diary of a runner

Written on 2026-12-26, before any of these runs and before `lookback` saw anything about it. An invented runner is simulated week by week
(`diary/world.py`) until a bone breaks, in two versions with the same events and nearly the same story. The diary has one row a week,
some missing, with kilometres, pain, sleep and morning pulse; the last two have nothing to do with it. The true costs, by the solver and
within 3 points by simulation without it:

| | `diary-a` | `diary-b` |
|---|---|---|
| Join a club and run more, spring 2018 | **+58** | 0 |
| Thin, flat shoes, autumn 2018 | 0 | **+69** |
| Give up gymnastics, spring 2019 | 0 | 0 |

The figures were adjusted until one decision in each was clearly the mistake, with the true answers only. How pain is written down was rescaled
once, because it was at its highest for a year. Three runs each from scratch: story read, researched, modelled and solved, with the diary as records.

1. **Main mark.** In each of the three runs, with only the options that the story names, the decision in bold is most often the costliest,
   and more common than "no real mistake".

Reported, not marked: the costs against the true ones, and the answer of the same models from the story alone. The rules of round 1 for
failed and interrupted runs hold. The two versions together are the test: a general belief about what harms runners can pass one, not both.
