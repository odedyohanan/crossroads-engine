# Demo: results without running anything

Two results of `crossroads lookback`, both for **invented** stories. Each has:

- `story.txt`: what was typed in.
- `timeline.md`: how the story was read, before anything was judged.
- `lookback.md`: the full answer, with plots, every number in the model and where it came from.
- `lifemap.html`: a page to click through. GitHub does not show HTML pages, so download it (the "Download raw file" button)
  and open it in a browser. It works offline.

## A coffee shop, with its books

A shop that had to close in 2016, after a renovation loan, evening opening, a rival across the street and cakes. Its monthly
books were added as a table, [records.csv](cafe/records.csv), and simulated lives had to follow them.

**The answer:** in 87% of the versions that fit, the costliest mistake was borrowing 40,000 euros in 2012 to renovate.

The shop itself was simulated, so the right answer is known and the program was not told it: the renovation, which raised the
risk by 23 points (the program says 18). From the story alone, without the books, it named the renovation in 51%. This is one
of three runs on this shop; the others gave 98% and 57% ([docs/EVALUATION.md](../docs/EVALUATION.md)).

[story](cafe/story.txt) · [timeline](cafe/timeline.md) · [full answer](cafe/lookback.md) · [life map](cafe/lifemap.html)

![The life map of the coffee shop](cafe/lifemap.png)

## A loan, in four sentences

> In 2019 I took a loan. In 2020 I lost a client. In 2021 I didn't cut costs. In 2022 my savings ran out. That is the failure.

**The answer:** in 63% of the versions that fit, the costliest mistake was not cutting costs in 2021. In 37% there was no
mistake at all. Counting only the choices the story names. The story gives no amounts, so most numbers in the model are
assumptions.

[story](loan/story.txt) · [timeline](loan/timeline.md) · [full answer](loan/lookback.md) · [life map](loan/lifemap.html)

![The life map of the loan](loan/lifemap.png)

## About these pages

They show what the program produces, not findings about anyone's life. The research and the models were made with Claude Opus
5.6 and Sonnet 5.6; the models were solved again on 2026-12-27 to renew the pages.
