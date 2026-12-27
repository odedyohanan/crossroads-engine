# Plan: the life map around the costliest mistake

Written 2026-12-27 after a usability review, and built the same day.

## Words

- **Danger zone**: the states from which failure is likely even with the best choices afterwards. A region of the map.
- **Entry**: the moment a life crosses into it. A decision or bad luck can cause it. The border is a level we choose: 50% for the turning
  point, 90% for the point of no return.
- **Costliest mistake**: the decision that raised the lowest achievable risk most. This is the answer readers get first. It may come before
  or after the entry, and there may be none.

In the invented story `loan-1` they differ: the entry is a lost client in late 2020 (luck), the costliest mistake is not cutting costs in mid 2021.

## Seen in the review (reader without statistics, on the invented `loan-1` and `coffee-b-1`)

- Works: choosing differently moves the lives and one big number at once. The user likes the orange zone: keep it.
- Missing: the person's own life is not drawn, and neither the entry nor the costliest mistake is marked. Only `lookback.md` names them.
- Too technical: questions such as "Time until half of a disturbance in the balance is made good", answers such as "-0.0149 to 0.0622".
- Cold: "your failure"; the line that a choice also gave something good is at the very bottom.
- `lookback.md` is long, and its tables come before the story.

## Built

1. The page leads with the costliest mistake in one sentence, or says as clearly that there was none, and shows the reservations of the verdict.
2. The real life is drawn over the zone: the band holds 90% of the versions. The decision and how far it raised the risk are marked.
3. The entry is marked separately, and the text says whether a choice or luck led there.
4. It plays backwards from the failure to the costliest mistake and the entry, then branches off with the better choice.
5. Answers are "low", "in between" and "high", and shares are percentages. New models also give each unknown a plain question.

Found on the way: the old zone was that of lives that start over, so the real life seemed to enter it while still outside. See "The life map" in
[ARCHITECTURE.md](ARCHITECTURE.md).

## Left

- `lookback.md` is still long, with tables before the story.
- The questions of older models stay technical until a model is written again.
- The whole review once more, with fresh eyes, on a new run.
