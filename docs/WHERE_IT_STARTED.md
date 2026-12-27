# Where it all started: tracing a life backwards

Design for milestone 10. Agreed as an idea on 2026-12-25. Step 1 and the calculation for step 2 are built.

## Direction corrected by the user (2026-12-25)

Built: all stages. 1 is `story.py`, 2, 3 and the report are `lookback.py` and `lookback_report.py`, 4 to 6 `backward.py`.

The input is a **life story in free text**, about anything, not a saved experiment such as the cafe. It looks back only; it
does not predict the future. The answer: at what point, with what probability, a mistake was made. Several points of
failure may be given. The user wants reachability itself, agents that write the prompts and searches of other agents, and
everything as generic as possible. They also asked for options beyond their own.

1. **Read the story** into a dated timeline: decisions with the options there really were, circumstances (never judged as
   mistakes), numbers, failure points, and the person's own suspicions, which become options to test. Ask for what is
   missing. The person confirms the timeline.
2. **Research** each topic with the existing agents and evidence checks. Searches must not contain the story.
3. **Write a step model**: 2 to 4 state variables, one step at a time, luck with known chances. Shocks are uncertain until
   they happen, which removes the hindsight of the present models.
4. **Solve backwards** for V on a grid. Engine code, not generated.
5. **Walk the real life** through V and Q to get the ledger of decision and luck.
6. **Repeat** over many draws of what is unknown. The share of draws in which a decision is the costliest is the probability
   asked for. Plot the lives that could have branched off at each decision.

Tried in a throwaway toy with invented numbers: 3 state variables, 40 quarters, 0.5 s per solve on a grid of 41 x 25 x 23.
V at the start was 4.8%, 4.5% on a finer grid, 4.3% when simulated forward. The ledger added up exactly.
**If every choice is open at every moment, the risk at the start is 0% and early mistakes look free**, because perfect later
play repairs them. Options must exist only at moments when the person really had them.

`trace` and `choice_costs` were built before this correction, for whole-life models. They can serve as a cross-check.

## The question

The person gives the path they lived, with its choices, and marks a point as failure. The engine answers: where did it
start? It must stay an agentic system built on simulation and control theory, not reinforcement or machine learning.

## Method

**The idea borrowed from Hamilton-Jacobi reachability.** Mark a failure region, then work backwards to every state from which
failure can no longer be avoided, whatever the person does. The moment a life enters that region is its point of no return.

**Risk.** V(t) is the lowest chance of failure still achievable at moment t, given the life so far and good choices from
then on. This is stochastic backward reachability. The classic Hamilton-Jacobi form assumes the worst
luck, which dooms almost every life, so luck gets probabilities here. A grid is practical up to about 4 state variables, so
the model must be kept that small.

**Dynamic programming** is how both are computed. Hamilton-Jacobi reachability already looks backwards: its equation comes
from the principle of dynamic programming and is solved from the final time ([Bansal et al. 2017](https://arxiv.org/abs/1709.07523)).
For discrete time with luck, [Abate et al. 2008](https://www.cs.ox.ac.uk/people/Alessandro.Abate/publications/APLS08.pdf)
prove a backward recursion for the lowest chance of entering a bad region over all policies (section 4, theorem 2). That is
V(t). It needs what our saved models lack: a model of one step at a time, and a state that holds everything relevant for
the future. Here that state is large and partly hidden, because the person's traits are unknown.

**Accounting**, as backgammon software separates bad moves from bad dice. Q(t, a) is the chance of failure after choosing
`a` at t and choosing well afterwards, so V(t) is the lowest Q(t, a) over the options available then.

- Decision: Q(t, chosen) - V(t). Never negative.
- Luck: V(t+1) - Q(t, chosen). Zero on average.
- All parts add up to 1 - V(start) if the failure happened.

An invented example, not a result:

| Moment | Risk before and after | Decision | Luck |
|---|---|---|---|
| 2019: took the loan | 15% to 27% | +12 | 0 |
| 2020: lost a client | 27% to 45% | 0 | +18 |
| 2021: did not cut costs | 45% to 80% | +35 | 0 |
| 2022: savings ran out | 80% to 100% | 0 | +20 |

**Answers.** The first mistake (2019 here), the costliest mistake (2021), the turning point, where V passes 50% for good (2021),
and the point of no return, where it passes a set level such as 90% (2022). "No wrong move, just bad luck" must be a possible answer.

## What it needs

- Models that move step by step. Today a model simulates one choice over a whole life.
- Several decision points, with the options the person really had at each.
- Matching to the facts known up to each moment. `calibrate` in `runner.py` already matches a whole life.

## Steps

1. **Done.** Risk over time: `crossroads trace`, tried in `experiments/cafe-or-job-traced`. It uses an invented cafe life that
   ends in closure, because the facts of `cafe-or-job-real-life` describe an office life in which nothing failed. The curve
   does say something, but cannot separate decisions from luck. Results: [EVALUATION.md](EVALUATION.md).
2. **The costliest mistake.** Calculation built (`choice_costs` in `runner.py`) and checked on small models only. No model
   accepts dated choices yet, so it has not been tried on a life. See below.

The user chose the costliest mistake as the answer that matters most (2026-12-25).

## Step 2: the costliest mistake

At each real decision, take the simulated lives that match the facts known by then. Continue each one twice, with the choice
really made and with each alternative, giving both the same later luck. The cost of the choice is the difference in the
chance of failure. The costliest mistake is the largest cost, if it is clearly larger than the simulation error and at least
5 points (a suggested minimum). If none is, the answer is "no costly mistake found".

- **No step-by-step models needed.** A model must accept dated choices as scenario settings, such as "from 2020.5, no
  helper". A choice may change nothing before its date. The runner can test that: lives must be identical up to then.
- **One change at a time.** Later choices follow the model's usual rules, not the best possible play. This is simpler than
  V and Q above, but the costs do not add up to the whole and there is no share for luck.
- **Towards best play, not agreed.** With two or three decisions of a few options each, every combination of later choices
  can be simulated and the best plan kept. That is still a plan fixed in advance. Full dynamic programming also lets later
  choices react to what happens, and needs step-by-step models.
- **The failure must not be a choice itself.** Closing a cafe is partly a decision, and closing early would count as
  failing. For the cafe, use `savings_fall_below_floor`.
- **Hindsight remains** until models treat shocks such as the pandemic as unknown beforehand. Until then the result must say
  that it judges how the choice turned out in the history that really happened, not whether it was sensible then.
- **Order of work:** the calculation, checked on small models with known answers; then a cafe model that accepts dated
  choices, which needs model calls; then an invented life with two or three decisions.

## Problems to solve before step 2

- **Hindsight is built in.** Models read history as data, so every simulated life contains the real pandemic and prices.
  The start then carries blame for shocks nobody could foresee. Such shocks must be uncertain until they happen.
- **"Luck" mixes two things.** The risk also moves when a fact reveals what was always true, such as a poor fit for the
  work. That is learning, not luck, and needs its own column.
- **Passing a set level is not a point of no return.** In step 1 the risk passed 90% and later fell to 67%. It has to mean
  that no available choice would still have helped enough.
- **"First mistake" is fragile.** Nearly every choice looks slightly worse than the best one, partly from simulation noise.
  It needs a minimum size.

## Other methods considered

| Method | Verdict |
|---|---|
| Adaptive sampling | Strong. Follows one life step by step; could also fix matching, where about 1 in 500 lives fit. |
| Optimal experimental design | Later. Chooses the question about the past that would clarify most. |
| Quasi-Monte Carlo | Minor. Somewhat steadier numbers, nothing backwards. |
| Multi-fidelity modelling | Not now. Needs a cheap and an expensive model; there is only a cheap one. |

## Limits

- It finds the wrong move according to the model. Weak evidence about causes means weak blame.
- A choice must be judged by what was known then, otherwise it is hindsight.
- The person defines failure, not the engine.
