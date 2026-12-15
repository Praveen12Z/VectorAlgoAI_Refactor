# MNQ session sweep 01 • rejected for automation

15 December 2026. Historical research only. The objective was $100 net per trading day. The held-out simulation earned $108 total in 43 eligible days, including 20 without entries. It failed both the daily and average objectives. Do not use this sample again to select parameters.

## Results for one fixed contract

| Metric | Development | Later contract |
|---|---:|---:|
| Eligible weekdays | 64 | 43 |
| Trades | 42 | 27 |
| Net | $1,001 | $108 |
| Mean daily net | $15.64 | $2.51 |
| Median daily net | $0 | $0 |
| Days at least $100 | 17 | 9 |
| Positive / negative / idle days | 20 / 17 / 27 | 12 / 11 / 20 |
| Worst day | −$206 | −$206 |
| Closed trade drawdown | $646 | $618 |
| Profit factor | 1.60 | 1.07 |
| Mean with costs doubled | $13.67 | $0.63 |
| Mean with entry delayed one bar | $13.51 | −$6.22 |
| Total without best day | $854 | −$39 |
| Bootstrap 95% interval for mean daily net | −$10.13 to $40.59 | −$30.14 to $31.09 |
| Bootstrap 95th percentile daily-close drawdown | $1,097 | $1,381 |

Bootstrap uses 10,000 circular five-day block resamples, seed 42. These are sample-based diagnostics. They ignore selection bias and cannot capture unseen market regimes. Monthly holdout totals were −$97 in October, +$676 in November and −$471 in December, all partial samples. With unchanged contract size the $108 corresponds to 0.432% of $25k or 0.216% of $50k. No broker margin, intratrade equity, trailing drawdown or funding rules modeled.

## How the strategy was selected

The standalone simulator tested 12 baselines. It combined sweeps or candle-body breakouts, three level sets and two bracket sizes. None earned money at double costs. The original all-session sweep with a 37.5 point stop and 52.5 point target lost $13.26 per day. After examining development results we added 16 single-filter variants for sweeps with all or overseas levels. Changes tested were directional candle body, alignment with the US opening midpoint, next-bar confirmation or one attempt. Selection required at least 30 trades, positive doubled-cost net and positive doubled-cost net in two of three chronological blocks. Highest doubled-cost daily average won. Only that candidate was scored on the later contract. This is a separate offline experiment outside the production V5 parser.

## Frozen rules

- From completed five-minute candles mark Tokyo 09:00–12:45, Frankfurt 08:00–09:00 and London 08:00–12:00 highs and lows in their local time zones. These are study windows. The Tokyo cutoff avoids a repeated missing feed bar. New York 09:30–10:00 was also measured and tested. The selected variant uses only overseas levels for entries.
- Between 10:00 and noon New York time look for a low strictly below a level low and a close above it. The next candle must close above the sweep candle high. Buy at the following open. Reverse for a high sweep and short. Ignore ambiguous bars with both directions. Multiple same-side hits count once, tagged by first session in the list.
- One MNQ, 50 point stop and 75 point target. Close by noon, no entry at noon. One position at a time. Stop after a gross win or two entries. After a stop skip three complete bars before scanning again.
- $2 per point and $0.50 per tick per [CME contract specs](https://www.cmegroup.com/markets/equities/nasdaq/micro-e-mini-nasdaq-100/specs). Assume $2 round-trip fees and one tick of friction each side, $3 total. Reference prices in logs precede that deduction. Gaps through stops execute at open. Targets are capped and assumed filled on touch. Stop first when both touched after an inside open. Five-minute bars cannot establish actual queue or intrabar order.

## Data and reproduction

Run `python scripts/mnq_sessions.py <September-minute-export> <December-chart-json> <output-directory>` with pandas and NumPy. Files in this folder contain the research output. Source candles excluded.

- Development used the supplied MNQ 09-26.Last_min.txt, assumed UTC minute-end timestamps based on the opening boundary. June 15–September 11. September 2 excluded. SHA256 19e4cced2f5da3d648c3703554e2a1e92532dcb6062344a58400186c58363715.
- Holdout used Yahoo Finance MNQZ26.CME 5m chart JSON, 60d snapshot, October 6–December 11. October 6 and 15, November 9, 23, 26 and 27 excluded. SHA256 989ce3f5f35e60ff4db23b832b09b6489d93640d8af0371ea4908730c88caa7c.
- Required complete bars in all reference windows and the execution window. Missing days omitted from the denominator. No interpolation or splicing. Holiday sessions with complete windows included. Different feeds and volatility regimes can affect comparisons. The holdout has fewer than 30 trades. Future validation needs fresh contract-specific history and actual costs.
