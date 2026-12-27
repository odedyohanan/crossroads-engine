# Where it started

**Answer**

- All reliability rules passed.

**[Open the life map](lifemap.html)** to play your life back to that point, choose differently, and add what only you know.

## Savings reached zero (mid 2022)

### Among the options you named

**One choice stands out.** In 63% of the versions of this life that fit the facts, the costliest mistake was made in mid 2021: Did not cut costs. The best alternative was: Cut costs. How much it cost is uncertain: it raised the lowest risk still achievable by 0 to 61 points in 90% of the versions, and by about 28 where it was the costliest mistake. The average over all versions is 18. In 37% there was no mistake at all. At the start, even the best choices left a risk of 37%.

| Where it started | Answer | How clear |
|---|---|---|
| First mistake | mid 2021: Did not cut costs | in 63% of versions |
| Costliest mistake | mid 2021: Did not cut costs | in 63% of versions |
| Turning point: from here on failure was more likely than not, even with the best choices | late 2020: what happened, in a time with: Lost a client | risk 20% → 70% |
| Point of no return: even the best choices left a risk above 90% | none before the failure itself | after your last choice it could still be avoided in 12% |

If the risk moved only a few points at one of the last two, it was already near that level, and the exact moment says little.

![Risk over time along the real life](figures/risk_1.png)

Circles are your decisions, in order. The band holds 90% of the versions. The dashed line is the failure.

### Decision or luck

| When | What | Risk before → after | Decision | Luck | Costliest mistake | First mistake |
|---|---|---|---|---|---|---|
| mid 2019 | Took the loan (you named no alternative) | 37% → 37% | +0 |  | 0% | 0% |
| mid 2019 to mid 2021 | what happened, in a time with: Lost a client | 37% → 69% |  | +33 |  |  |
| mid 2021 | Did not cut costs | 69% → 88% | +18 (0 to 61) |  | 63% | 63% |
| mid 2021 to early 2023 | what happened | 88% → 100% |  | +12 |  |  |

The parts add up from the risk at the start to 100%. They are averages; in brackets is the range that holds 90% of the versions. The last two columns say in how many versions this was the costliest and the first choice that cost at least 5 points. Luck below zero means that things went better than could be expected at that time.

### What else was open

| When | Option | Risk if chosen, with the best choices afterwards |
|---|---|---|
| mid 2019 | **taken:** Took the loan | 37% |
| mid 2021 | **taken:** Did not cut costs | 88% |
| mid 2021 | Cut costs | 69% |

### If options you did not name count as well

**One choice stands out.** In 60% of the versions of this life that fit the facts, the costliest mistake was made in mid 2021: Did not cut costs. The best alternative was: Cut costs. How much it cost is uncertain: it raised the lowest risk still achievable by 0 to 61 points in 90% of the versions, and by about 29 where it was the costliest mistake. The average over all versions is 18. In 29% there was no mistake at all. At the start, even the best choices left a risk of 33%.

| Where it started | Answer | How clear |
|---|---|---|
| First mistake | mid 2021: Did not cut costs | in 48% of versions |
| Costliest mistake | mid 2021: Did not cut costs | in 60% of versions |
| Turning point: from here on failure was more likely than not, even with the best choices | late 2020: what happened, in a time with: Lost a client | risk 20% → 70% |
| Point of no return: even the best choices left a risk above 90% | none before the failure itself | after your last choice it could still be avoided in 12% |

If the risk moved only a few points at one of the last two, it was already near that level, and the exact moment says little.

| When | What | Risk before → after | Decision | Luck | Costliest mistake | First mistake |
|---|---|---|---|---|---|---|
| mid 2019 | Took the loan | 33% → 37% | +4 (0 to 17) |  | 11% | 23% |
| mid 2019 to mid 2021 | what happened, in a time with: Lost a client | 37% → 69% |  | +33 |  |  |
| mid 2021 | Did not cut costs | 69% → 88% | +18 (0 to 61) |  | 60% | 48% |
| mid 2021 to early 2023 | what happened | 88% → 100% |  | +12 |  |  |

| When | Option | Risk if chosen, with the best choices afterwards |
|---|---|---|
| mid 2019 | **taken:** Took the loan | 37% |
| mid 2019 | (suggested here) Not take the loan and manage with the money already available | 35% |
| mid 2021 | **taken:** Did not cut costs | 88% |
| mid 2021 | Cut costs | 69% |

### The lives that could have been

From the decision that mattered most. Grey is the life as lived until then; each coloured line is one possible life after it.

![Lives that could have branched off](figures/branches_1.png)

## How it was worked out

The model follows savings and the monthly balance between income and ordinary spending, in quarter-year steps, starting at the loan decision in the middle of 2019. Money is counted in months of the person's own ordinary spending, because the story gives no amounts. Losing a client and price rises are luck that nobody could foresee; the real life meets the client loss in the middle of 2020 and the price rises recorded in the dataset. The loan brings cash, pays for some purpose that may or may not earn money, and must be repaid in full from savings and income. Without it, part of that purpose is paid from savings and the rest is given up. Cutting costs saves money each month but has a one-off cost that grows with the size of the cut, may hurt income and may fade. Ordinary spending adjusts only slightly by itself. Two yes/no states remember whether the loan was taken and whether costs were cut.

Of 6,000 versions of what is unknown, about 497 fit the real life. The solver and direct simulation differ by at most 0.7 points. A choice is judged by what could be known then.

### Every number in the model

| Number | Value or range | Basis |
|---|---|---|
| Moment of the loan decision | 2019.5 decimal year | from the question. The story says 2019; the middle of the year is used. |
| Moment the client was lost | 2020.5 decimal year | from the question. The story says 2020; the middle of the year is used. Only seen() reads it, so no earlier moment knows of it. |
| Moment of the decision about cutting costs | 2021.5 decimal year | from the question. The middle of 2021, as in the sorted story. |
| End of the last year the story tells about | 2023 decimal year | from the question. The story covers the years up to 2022 and names one lost client. After that, client losses are left to luck. Only seen() reads it. |
| Savings at the start, just before the loan decision | lognormal median 5, sigma 0.9, low 0.5, high 20 months of ordinary spending | about you. The person did not say how much they had. The wide range runs from two weeks to well over a year of spending. |
| Income minus ordinary spending in normal times, before loan payments | triangular low -0.2, mode 0.03, high 0.3 share of ordinary monthly spending | about you. Not said by the person. The wide range allows for someone already living beyond their means in 2019 as well as someone saving well. |
| Amount borrowed | lognormal median 4, sigma 0.8, low 0.5, high 12 months of ordinary spending | about you. Not said by the person. The wide range runs from a small personal loan to a year of spending. |
| Yearly interest rate on the loan | lognormal median 8, sigma 0.8, low 1, high 40 percent per year | evidence: [https://sdmx.oecd.org/public/rest/data/OECD.CFE.SM](https://sdmx.oecd.org/public/rest/data/OECD.CFE.SMEE,DSD_SMEE_FINANCING@DF_SMEE_SCOREBOARD,/all?startPeriod=2019&endPeriod=2019&format=csvfile), [https://sdmx.oecd.org/public/rest/data/OECD.CFE.SM](https://sdmx.oecd.org/public/rest/data/OECD.CFE.SMEE,DSD_SMEE_FINANCING@DF_SMEE_SCOREBOARD,/all?startPeriod=2019&endPeriod=2019&format=csvfile), [https://data-api.ecb.europa.eu/service/data/MIR/M.](https://data-api.ecb.europa.eu/service/data/MIR/M..B.A2B.A.R.A.2250.EUR.N?startPeriod=2019-01&endPeriod=2019-12&format=csvdata), [The Fed - Consumer Credit - G.19](https://www.federalreserve.gov/releases/g19/20200207/), [Borrowing to squash your debts? This move could he](https://www.cnbc.com/2019/10/16/borrowing-to-squash-your-debts-this-move-could-help-you-save.html), [https://sdmx.oecd.org/public/rest/data/OECD.CFE.SM](https://sdmx.oecd.org/public/rest/data/OECD.CFE.SMEE,DSD_SMEE_FINANCING@DF_SMEE_SCOREBOARD,/all?startPeriod=2019&endPeriod=2019&format=csvfile). Country, borrower and loan type are unknown. The range spans 2019 rates from cheap company loans to costly personal loans. Payday loans are left out as very small and short. |
| Time over which the loan is repaid in equal monthly payments | uniform low 1.5, high 8 years | **assumption**. No comparable data on repayment terms was found. Personal loans are reported to run three to five years, and small business loans can run longer. |
| One-off cost of arranging the loan | uniform low 0, high 5 percent of the loan | **assumption**. No source was collected; the range covers free loans and those with a notable arrangement fee. |
| Share of the loan spent at once on its purpose; the rest is kept as savings | uniform low 0.2, high 1 share | **assumption**. The story does not say what the loan was for, so anything from a mostly unspent cushion to a full purchase is possible. |
| Share of the loan's purpose that would have been paid from savings without the loan | uniform low 0, high 1 share | **assumption**. Unknown whether the purpose was a necessity or could be given up, so the whole range is allowed. |
| Largest share of starting savings the person would put into that purpose without a loan | uniform low 0.2, high 0.8 share | **assumption**. People rarely empty their savings by choice. How far this person would go is unknown. |
| Lasting yearly gain in income, or added cost if negative, from what the money was spent on | triangular low -10, mode 5, high 40 percent of the amount spent, per year | **assumption**. A useful investment could pay back within a few years, while a purchase such as a car could add costs. The same return applies to money taken from savings. |
| How often a client that matters is lost, as could be expected beforehand | lognormal median 0.2, sigma 0.7, low 0.03, high 1 losses per year | **assumption**. No measured frequency was found. About once in five years, with a wide range. It is not raised for the pandemic, which nobody could foresee in 2019. |
| Share of income lost with the client | triangular low 5, mode 30, high 80 percent of income | evidence: [Losing Clients Before and During the Pandemic](https://web.archive.org/web/2023id_/https://www.skynova.com/blog/survive-losing-your-biggest-client), [Losing Clients Before and During the Pandemic](https://web.archive.org/web/2023id_/https://www.skynova.com/blog/survive-losing-your-biggest-client), [SME Dependency on Major Clients Fuels Insolvency F](https://www.scotpac.com.au/media-releases/one-shock-from-collapse-sme-dependency-on-major-clients-fuels-insolvency-fears/). Surveys give 22 to 48 percent for a biggest or key client. The story does not say it was the biggest one, so smaller losses are allowed too. |
| Time until half of a disturbance in the balance is made good, by new clients or adjusted prices | uniform low 0.25, high 3 years | **assumption**. No study of the time needed to replace a client was found, so the range is wide. |
| Ordinary ups and downs of the balance over a year | uniform low 0.04, high 0.2 share of ordinary monthly spending, per square root of a year | **assumption**. Ordinary fluctuation apart from losing a client. It is unknown for this person and larger for the self-employed than for employees. |
| Yearly price rise that could be expected and that income ordinarily keeps up with | triangular low 1, mode 2.3, high 5 percent per year | evidence: [https://api.worldbank.org/v2/country/WLD/indicator](https://api.worldbank.org/v2/country/WLD/indicator/FP.CPI.TOTL.ZG?format=json&date=2019:2022). World consumer price inflation in 2019 was about 2.2 percent. The range allows for other countries. |
| Typical departure of a full year's price rise from the expected rate | triangular low 0.5, mode 1.5, high 4 percent per year | **assumption**. Judged from the calm price behaviour common before 2020, not from the later surge. It describes a whole year; the code widens the quarterly draws so that their yearly average has this spread. |
| How strongly an unexpected price rise in the typical country worsens this person's balance | triangular low 0, mode 0.7, high 2 share of spending per unit of extra price rise | **assumption**. Combines how far income lags behind prices with how the person's unknown country and costs differ from the typical case. Zero means income keeps up fully. |
| Share of the ordinary surplus or shortfall that ordinary spending absorbs without a deliberate decision | uniform low 0, high 0.3 share | **assumption**. Covers only small unplanned adjustments, spending a little more in good times and a little less in bad times. It is kept low because the person says they did not cut costs. Loan payments, returns on the loan's purpose and deliberate cuts are not absorbed. |
| Monthly spending saved at first by deliberately cutting costs | triangular low 1, mode 8, high 30 percent of ordinary spending | evidence: [https://jfqa.org/wp-content/uploads/2025/10/24988_](https://jfqa.org/wp-content/uploads/2025/10/24988_Personal_Financial_Info.pdf), [https://humcap.uchicago.edu/RePEc/hka/wpaper/Ganon](https://humcap.uchicago.edu/RePEc/hka/wpaper/Ganong_Noel_2019_consumer-spending-unemployment.pdf), [https://humcap.uchicago.edu/RePEc/hka/wpaper/Ganon](https://humcap.uchicago.edu/RePEc/hka/wpaper/Ganong_Noel_2019_consumer-spending-unemployment.pdf). Measured reductions run from 4.5 percent for voluntary changes to 6 percent and a further 12 percent under pressure. A determined person or business might do more. |
| Speed at which the saving from cutting costs fades | uniform low 0, high 0.8 per year | **assumption**. In one experiment the saving faded once the prompts stopped, while cancelled contracts stay cancelled. |
| Share of the saving lost again because cutting costs reduces income | uniform low 0, high 0.5 share | **assumption**. If the costs belonged to a business, less marketing or help could mean less work. For a household this would be near zero. |
| One-off cost of cutting, such as cancellation fees or moving, relative to the size of the cut | triangular low 0, mode 0.5, high 4 months of the initial monthly saving | **assumption**. No source was found. Tied to the size of the cut, so small cuts are nearly free, while large ones, such as ending a lease or letting someone go, can cost several months of what they save. |

### What the reviewer still objects to

- minor: A share estimated from about 106 equally weighted draws has a standard error of up to about 5 percentage points, and more if the weights are uneven. A modest gap in blame between the loan and not cutting costs could be sampling noise. The limitations say so, but the number of fitting draws has not improved since version 1.
- minor: The 0.5 correlation between size and term makes extreme payments rarer but does not rule them out. A loan of 10 to 12 months of spending over 2 to 3 years still needs roughly 30 to 50 percent of monthly spending, even for someone with a negative margin. Few lenders would grant this, and such draws overstate the harm of the loan.
- minor: Savings are floored at -1 month, so any deeper shortfall is erased. If failure is judged from savings at a later moment and not from the first time they reach zero, a life that ran out early could recover too easily. That would distort the comparison between choices.
- minor: The dataset mixes countries with regional and income-group aggregates, so some countries are counted more than once in the median. The effect is probably small next to the wide price_bite range, but the figure is described as that of the typical country.

## Limits

- The story contains no amounts at all. Savings, income, loan size and loan terms are wide guesses, so the result shows what is plausible for such a story, not what is known about this person.
- Only a small part of the tried versions of the unknowns fits the real life. A small difference in blame between the two choices may therefore be chance in the sampling and should not be read as a ranking.
- The purpose of the loan is unknown. Whether it earned money, met a necessity or was kept as a cushion can reverse its effect.
- Larger loans tend to have longer terms in the model, but some versions still have loan payments that a careful lender might have refused.
- Only years were given. Placing every event in the middle of its year may be off by up to half a year, which matters for how long savings lasted.
- The lost client is treated as bad luck that would have come whatever was chosen. If the loan or the way of working helped to cause it, the model cannot see that.
- It is taken that only one client that mattered was lost up to the end of 2022, because the story names only one.
- The country is unknown. The recorded price rises are those of the typical country in the dataset, using calendar-year averages, and the wider effects of the pandemic, including public support, are not modelled.
- Interest on savings, taxes, loss of the savings' buying power and the easing of fixed loan payments through inflation are left out.
- Further borrowing, help from family, late loan payments, selling belongings and emergency cuts just before the money ran out are not modelled.
- The size, one-off cost, fading and side effects of cutting costs are uncertain, and the evidence comes mostly from households, not from small businesses.
- Stress, health, relationships, the reasons for not cutting costs and what those costs meant to the person or to others matter in a life but have no number here.
- The answer is only as good as the model: it finds the costly choice inside the model, not in life itself.
- What has no number here was not weighed.

## What would sharpen it

- Which country did you live in during these years, and in which currency?
- Was the loan and the client part of a business or freelance work of yours, and in what field?
- How large was the loan, and what were the monthly repayments?
- How much did your monthly income fall when you lost the client?
- What were your monthly costs in 2021?
- How much did you have in savings around the start of 2020?
