# MNQ 02 • Opening range reversal and walk-forward comparison

**Exploratory only. No strategy met a $90 average day.** The same two contracts appear in [the earlier experiment](../README.md). That report documents data hashes, feed limitations, session definitions and exclusions. These observations have been inspected before. There is no fresh holdout here.

## Fixed candidate selected after looking at results

The best next-open mean on the 67 comparison days came from a US opening range reversal. Mark the 09:30–09:45 New York range. From 09:45, buy after a five-minute bar trades strictly below its low and closes above that low. Sell short on the symmetric high rejection. Skip conflicting signals. Take the first qualifying signal only, enter on the next open before noon, and exit by noon. One MNQ, 50-point stop, 75-point target. All fills use the previous simulator with $3 round-trip costs, gap-through stops and stop priority on ambiguous bars. No increase in size.

| Sample | Days | Trades | Net | Mean per day |
|---|---:|---:|---:|---:|
| September contract | 64 | 54 | −$376 | −$5.88 |
| December contract | 43 | 40 | $1,949 | $45.33 |
| Both | 107 | 94 | $1,573 | $14.70 |
| Both, delayed by one bar | 107 | 94 | $509 | $4.76 |

45 profitable, 49 losing, 13 idle. 42 days reached each threshold of $90, $100 and $110. Profit factor 1.33, closed-trade drawdown $919.50, worst day −$103. Doubling costs lowered the mean to $12.07. A five-day circular block bootstrap with 10,000 resamples (seed 42, previous stats function) gave a descriptive 95% interval of −$7.47 to $37.70 per day. This ignores model selection and connects dates across contract gaps. It cannot establish an edge. The first 40 days lost $268. The remaining 67 made $1,841 but fell to −$207 with a one-bar delay. These are overlapping summaries.

## Model comparison

First 40 eligible sessions for initial training. Retrain on all earlier days before each of six blocks, up to 12 dates each. One trade maximum per day for the new policies. Denominators include idle dates. Net target choices of $90, $100, $110 and $147 correspond to 46.5, 51.5, 56.5 and 75 points. Stop choices are 37.5 and 50 points. Six families use the first signal per day from 09:45. Overseas levels support sweeps, confirmed sweeps, close crossings and next-bar retests. US opening levels support crossings and reversals. Thus 48 fixed configurations, plus a separate one-bar delay scenario. Both timing policies are trained separately.

| Method over 67 comparison days | Mean | Trades | $90+ | $100+ | $110+ |
|---|---:|---:|---:|---:|---:|
| Prior strategy, partly in sample | $10.37 | 46 | 16 | 16 | 16 |
| Rolling rule selection | −$0.26 | 44 | 17 | 17 | 17 |
| Ridge regression | −$10.01 | 57 | 20 | 18 | 18 |
| Rolling rules, delayed | $10.40 | 53 | 25 | 25 | 25 |
| Ridge, delayed | $17.85 | 66 | 30 | 30 | 29 |

Rolling rules pick the largest prior doubled-cost sum with signals on at least 35% of earlier days. Ridge predicts net dollars separately per bracket using signal family, direction, time, opening range, normalized price moves and London midpoint distance. Features are standardized on the earlier dates. Ridge penalty 25, equal total fitting weight per date. Take the earliest forecast above $3 net and break same-time ties by forecast. The reversal of results under changed timing argues against automation. Freeze the opening reversal rule for fresh evaluation only.

## Reproduction

Run `python -m scripts.mnq_walk <September-minute-export> <December-chart-json> docs/mnq/walk` from the repository root with pandas, NumPy and scikit-learn (tested with 1.8.0). The screen contains all comparisons. Daily contains policy outcomes. Walk files contain policy trades and fade files contain the post-selection candidate. Suffix 0 means next open and 1 means one additional bar. Indices start at 09:30 ET in five-minute steps. Output prices are gross and net results include costs.
