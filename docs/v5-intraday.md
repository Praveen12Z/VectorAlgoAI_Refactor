# V5 intraday replay • 14 December 2026

**No repair qualified for forward testing.** Eight originals had fewer than 30 development trades. Two searches found no eligible change. Two changes reached the holdout, both below the 30-trade minimum. All 12 original holdouts also fell below 30. The short histories limit conclusions about the strategies.

V5 evaluated 51 individual changes and 32 pairs across cases. As a control, multiplying all holdout OHLC by 1.05 left the development diagnosis, trials and selection identical in every replay. This checks one form of leakage, without ruling out others.

## Protocol

Engine f5f53758f3fc85490a0bdea32d951aefd673961d. Frozen hourly smoke-test rules from scripts/repair_intraday.py. NAS100 via Yahoo Finance ^NDX cash index, simulated fills only. No futures multiplier or broker feed. Account 25,000, risk 0.5%, stop 1.5 ATR14, target 2R, 1 point spread and 0.5 point slippage each side, zero commission. Standard zones, three trades per calendar week requested, paired search on. Independent 70/30 chronological splits. No retuning between windows. The two resolutions share underlying prices.

Yahoo chart snapshots from https://query2.finance.yahoo.com/v8/finance/chart/%5ENDX?interval=5m&range=60d and the same query with interval=15m. Rolling requests change over time. Raw snapshots excluded. To reproduce with archived responses run `python -m scripts.validate_v5 ndx5.json ndx15.json` from the repository root with API dependencies installed. Offline replay extends the request type for 5m and substitutes data loading and coverage metadata only. It does not enable 5m in production.

Regular hours in New York. First 30 complete sessions through October 30. Restarted after November 5 had 19 missing 5m candles. November 2–4 omitted to keep the first split on a session boundary. November 26 closed, November 27 ends at 13:00, December 14 incomplete. Removed the first two hours of November 6 for exact split alignment in the second window. No interpolation. Aggregated 5m OHLC matched native 15m exactly on both windows. Times below are UTC bar opens.

## Original results

| Start | Interval | Strategy | Development trades | Net | Holdout trades | Net | Holdout PF | Holdout drawdown |
|---|---|---|---:|---:|---:|---:|---:|---:|
| 2026-09-21 | 5m | zones | 4 | -0.63% | 3 | +1.32% | 3.60 | -0.50% |
| 2026-09-21 | 5m | momentum | 58 | +0.93% | 25 | -3.71% | 0.60 | -6.21% |
| 2026-09-21 | 5m | channel | 68 | +0.83% | 28 | -2.06% | 0.79 | -4.07% |
| 2026-09-21 | 15m | zones | 2 | +0.46% | 1 | -0.50% | 0.00 | -0.50% |
| 2026-09-21 | 15m | momentum | 18 | -3.68% | 7 | -1.14% | 0.63 | -2.92% |
| 2026-09-21 | 15m | channel | 24 | -1.52% | 11 | +1.88% | 1.62 | -1.12% |
| 2026-11-06 | 5m | zones | 5 | +1.90% | 1 | -0.50% | 0.00 | -0.57% |
| 2026-11-06 | 5m | momentum | 43 | -5.62% | 12 | +1.29% | 1.37 | -1.71% |
| 2026-11-06 | 5m | channel | 50 | -1.66% | 24 | -3.32% | 0.63 | -3.75% |
| 2026-11-06 | 15m | zones | 1 | -0.25% | 2 | +0.47% | 1.94 | -0.50% |
| 2026-11-06 | 15m | momentum | 19 | -3.23% | 5 | -1.02% | 0.49 | -1.95% |
| 2026-11-06 | 15m | channel | 20 | -2.45% | 7 | -1.87% | 0.51 | -2.44% |

## Development trials and frozen decisions

### Zones • 5m • 2026-09-21 13:30:00+00:00 to 2026-10-30 19:55:00+00:00

2340 candles. Holdout begins 2026-10-20 13:30:00+00:00. Data SHA-256 `b19701e0db0d0b084b5d4a2692079c6b6697f4837e686e7d9535f7d1863b28f5`.

Too few original trades for a reliable comparison. Development only. No repair chosen or tested on later data.

| Change | Trades | Net | Drawdown | Decision |
|---|---:|---:|---:|---|
| Early zones · breakout 1 → 0.5 ATR | 15 | -5.91% | -7.24% | More trades, still below the sample or frequency floor |
| Change target from 2R to 1.5R | 4 | -0.86% | -1.12% | No additional closed trades |
| Change target from 2R to 2.5R | 4 | -0.41% | -1.12% | No additional closed trades |
| Early zones · breakout 1 → 0.5 ATR + Change target from 2R to 1.5R | 15 | -5.66% | -6.99% | More trades, still below the sample or frequency floor |
| Early zones · breakout 1 → 0.5 ATR + Change target from 2R to 2.5R | 15 | -6.24% | -6.59% | More trades, still below the sample or frequency floor |

### Momentum • 5m • 2026-09-21 13:30:00+00:00 to 2026-10-30 19:55:00+00:00

2340 candles. Holdout begins 2026-10-20 13:30:00+00:00. Data SHA-256 `b19701e0db0d0b084b5d4a2692079c6b6697f4837e686e7d9535f7d1863b28f5`.

Selected **Short · RSI14 < 30 → 35**. Later sample returned -6.51% over 29 trades with PF 0.45 and drawdown -9.40%.

Hold-out produced only 29 trades, so the result is not conclusive. However PF 0.45 and return -6.51% are materially adverse and prohibit deployment. No second candidate was tried on this period.

| Change | Trades | Net | Drawdown | Decision |
|---|---:|---:|---:|---|
| Wait 1 bar(s) after a stop | 56 | -0.91% | -7.29% | Failed evidence thresholds |
| Wait 3 bar(s) after a stop | 53 | -4.46% | -10.51% | Failed evidence thresholds |
| Short · RSI14 < 30 → 35 | 71 | +5.99% | -4.86% | Eligible |
| Entry opens in London | 39 | +3.67% | -4.34% | Positive improvement in fewer than two windows |
| Long · RSI14 > 70 → 65 | 65 | +0.99% | -6.49% | Failed evidence thresholds |
| Wait 1 bar(s) after a stop + Short · RSI14 < 30 → 35 | 68 | +3.06% | -5.33% | Pair did not beat both individual changes within their drawdowns |
| Wait 1 bar(s) after a stop + Entry opens in London | 38 | +2.69% | -4.09% | Pair did not beat both individual changes within their drawdowns |
| Wait 1 bar(s) after a stop + Long · RSI14 > 70 → 65 | 63 | -0.94% | -7.37% | Failed evidence thresholds |

### Channel • 5m • 2026-09-21 13:30:00+00:00 to 2026-10-30 19:55:00+00:00

2340 candles. Holdout begins 2026-10-20 13:30:00+00:00. Data SHA-256 `b19701e0db0d0b084b5d4a2692079c6b6697f4837e686e7d9535f7d1863b28f5`.

Selected **Entry opens in London**. Later sample returned +1.17% over 18 trades with PF 1.21 and drawdown -2.89%.

Development produced 38 trades and hold-out produced 18; each segment requires at least 30. No second candidate was tried on this period.

| Change | Trades | Net | Drawdown | Decision |
|---|---:|---:|---:|---|
| Wait 1 bar(s) after a stop | 67 | +1.34% | -6.69% | Failed evidence thresholds |
| Wait 3 bar(s) after a stop | 66 | +0.89% | -7.09% | Failed evidence thresholds |
| Entry opens in London | 38 | +5.52% | -3.12% | Eligible |
| Long · RSI14 > 65 → 60 | 74 | -1.76% | -9.24% | Failed evidence thresholds |
| Short · RSI14 < 35 → 40 | 74 | -3.48% | -10.67% | Failed evidence thresholds |
| Wait 1 bar(s) after a stop + Entry opens in London | 38 | +5.52% | -3.12% | Pair did not beat both individual changes within their drawdowns |
| Wait 1 bar(s) after a stop + Long · RSI14 > 65 → 60 | 73 | -2.67% | -10.53% | Failed evidence thresholds |
| Wait 1 bar(s) after a stop + Short · RSI14 < 35 → 40 | 73 | -2.99% | -10.67% | Failed evidence thresholds |

### Zones • 15m • 2026-09-21 13:30:00+00:00 to 2026-10-30 19:45:00+00:00

780 candles. Holdout begins 2026-10-20 13:30:00+00:00. Data SHA-256 `8d3373fea2747c73ad33e244e39eba4a167aefbdf11a9ed2a63ede9d786d5233`.

Too few original trades for a reliable comparison. Development only. No repair chosen or tested on later data.

| Change | Trades | Net | Drawdown | Decision |
|---|---:|---:|---:|---|
| Early zones · breakout 1 → 0.5 ATR | 5 | +0.40% | -1.90% | More trades, still below the sample or frequency floor |
| Change target from 2R to 1.5R | 3 | -0.28% | -0.62% | More trades, still below the sample or frequency floor |
| Change target from 2R to 2.5R | 2 | +0.71% | -0.50% | No additional closed trades |
| Early zones · breakout 1 → 0.5 ATR + Change target from 2R to 1.5R | 6 | -0.58% | -1.90% | More trades, still below the sample or frequency floor |
| Early zones · breakout 1 → 0.5 ATR + Change target from 2R to 2.5R | 5 | -2.75% | -3.36% | More trades, still below the sample or frequency floor |

### Momentum • 15m • 2026-09-21 13:30:00+00:00 to 2026-10-30 19:45:00+00:00

780 candles. Holdout begins 2026-10-20 13:30:00+00:00. Data SHA-256 `8d3373fea2747c73ad33e244e39eba4a167aefbdf11a9ed2a63ede9d786d5233`.

Too few original trades for a reliable comparison. Development only. No repair chosen or tested on later data.

| Change | Trades | Net | Drawdown | Decision |
|---|---:|---:|---:|---|
| Short · RSI14 < 30 → 35 | 25 | -1.78% | -7.33% | More trades, still below the sample or frequency floor |
| Long · RSI14 > 70 → 65 | 20 | -3.23% | -6.08% | More trades, still below the sample or frequency floor |
| Wait 1 bar(s) after a stop | 18 | -3.68% | -6.98% | No additional closed trades |
| Wait 3 bar(s) after a stop | 18 | -2.33% | -5.68% | No additional closed trades |
| Change target from 2R to 1.5R | 23 | -2.80% | -6.25% | More trades, still below the sample or frequency floor |
| Short · RSI14 < 30 → 35 + Long · RSI14 > 70 → 65 | 27 | -1.33% | -6.44% | More trades, still below the sample or frequency floor |
| Short · RSI14 < 30 → 35 + Wait 1 bar(s) after a stop | 23 | -0.79% | -6.40% | More trades, still below the sample or frequency floor |
| Short · RSI14 < 30 → 35 + Wait 3 bar(s) after a stop | 23 | +0.60% | -5.09% | More trades, still below the sample or frequency floor |

### Channel • 15m • 2026-09-21 13:30:00+00:00 to 2026-10-30 19:45:00+00:00

780 candles. Holdout begins 2026-10-20 13:30:00+00:00. Data SHA-256 `8d3373fea2747c73ad33e244e39eba4a167aefbdf11a9ed2a63ede9d786d5233`.

Too few original trades for a reliable comparison. Development only. No repair chosen or tested on later data.

| Change | Trades | Net | Drawdown | Decision |
|---|---:|---:|---:|---|
| Short · RSI14 < 35 → 40 | 24 | +0.57% | -5.20% | No additional closed trades |
| Long · highest lookback 20 → 15 | 25 | -2.02% | -6.73% | More trades, still below the sample or frequency floor |
| Long · RSI14 > 65 → 60 | 24 | -1.36% | -5.82% | No additional closed trades |
| Wait 1 bar(s) after a stop | 23 | -1.03% | -5.35% | No additional closed trades |
| Wait 3 bar(s) after a stop | 22 | -1.97% | -5.20% | No additional closed trades |
| Short · RSI14 < 35 → 40 + Long · highest lookback 20 → 15 | 25 | +0.07% | -6.11% | More trades, still below the sample or frequency floor |
| Short · RSI14 < 35 → 40 + Long · RSI14 > 65 → 60 | 24 | +0.74% | -5.20% | No additional closed trades |
| Short · RSI14 < 35 → 40 + Wait 1 bar(s) after a stop | 22 | +1.59% | -4.24% | No additional closed trades |

### Zones • 5m • 2026-11-06 16:30:00+00:00 to 2026-12-11 20:55:00+00:00

1890 candles. Holdout begins 2026-12-02 19:15:00+00:00. Data SHA-256 `b7621d389c5ee071fdfc89a1dd1d2e79ca6eea239324890b400a61b4eda6a0e7`.

Too few original trades for a reliable comparison. Development only. No repair chosen or tested on later data.

| Change | Trades | Net | Drawdown | Decision |
|---|---:|---:|---:|---|
| Early zones · breakout 1 → 0.5 ATR | 11 | +6.37% | -0.97% | More trades, still below the sample or frequency floor |
| Change target from 2R to 1.5R | 5 | +1.17% | -1.45% | No additional closed trades |
| Change target from 2R to 2.5R | 5 | +2.65% | -1.45% | No additional closed trades |
| Early zones · breakout 1 → 0.5 ATR + Change target from 2R to 1.5R | 12 | +5.07% | -0.88% | More trades, still below the sample or frequency floor |
| Early zones · breakout 1 → 0.5 ATR + Change target from 2R to 2.5R | 11 | +6.60% | -1.46% | More trades, still below the sample or frequency floor |

### Momentum • 5m • 2026-11-06 16:30:00+00:00 to 2026-12-11 20:55:00+00:00

1890 candles. Holdout begins 2026-12-02 19:15:00+00:00. Data SHA-256 `b7621d389c5ee071fdfc89a1dd1d2e79ca6eea239324890b400a61b4eda6a0e7`.

No change passed all development checks. Keep the original unchanged.

| Change | Trades | Net | Drawdown | Decision |
|---|---:|---:|---:|---|
| Wait 1 bar(s) after a stop | 42 | -5.15% | -7.62% | Failed evidence thresholds |
| Wait 3 bar(s) after a stop | 38 | -2.82% | -5.35% | Failed evidence thresholds |
| Long · RSI14 > 70 → 65 | 52 | -4.36% | -8.96% | Failed evidence thresholds |
| Short · RSI14 < 30 → 35 | 54 | -2.46% | -7.50% | Failed evidence thresholds |
| Entry opens in London | 34 | -2.71% | -5.01% | Failed evidence thresholds |
| Wait 1 bar(s) after a stop + Long · RSI14 > 70 → 65 | 50 | -3.40% | -8.50% | Failed evidence thresholds |
| Wait 1 bar(s) after a stop + Short · RSI14 < 30 → 35 | 53 | -1.97% | -7.03% | Failed evidence thresholds |
| Wait 1 bar(s) after a stop + Entry opens in London | 33 | -2.22% | -4.53% | Failed evidence thresholds |

### Channel • 5m • 2026-11-06 16:30:00+00:00 to 2026-12-11 20:55:00+00:00

1890 candles. Holdout begins 2026-12-02 19:15:00+00:00. Data SHA-256 `b7621d389c5ee071fdfc89a1dd1d2e79ca6eea239324890b400a61b4eda6a0e7`.

No change passed all development checks. Keep the original unchanged.

| Change | Trades | Net | Drawdown | Decision |
|---|---:|---:|---:|---|
| Wait 1 bar(s) after a stop | 49 | -1.17% | -3.63% | Failed evidence thresholds |
| Wait 3 bar(s) after a stop | 46 | +0.33% | -3.14% | Failed evidence thresholds |
| Entry opens in London | 32 | -2.78% | -5.23% | Failed evidence thresholds |
| Long · RSI14 > 65 → 60 | 52 | -4.30% | -6.73% | Failed evidence thresholds |
| Short · RSI14 < 35 → 40 | 56 | -3.52% | -4.07% | Failed evidence thresholds |
| Wait 1 bar(s) after a stop + Entry opens in London | 31 | -2.30% | -4.76% | Failed evidence thresholds |
| Wait 1 bar(s) after a stop + Long · RSI14 > 65 → 60 | 50 | -3.33% | -5.79% | Failed evidence thresholds |
| Wait 1 bar(s) after a stop + Short · RSI14 < 35 → 40 | 55 | -3.03% | -3.70% | Failed evidence thresholds |

### Zones • 15m • 2026-11-06 16:30:00+00:00 to 2026-12-11 20:45:00+00:00

630 candles. Holdout begins 2026-12-02 19:15:00+00:00. Data SHA-256 `bbaf96ff673c58323962feea9f7cc6601a8fd9ee18a13ef9f0da1b91670d8909`.

Too few original trades for a reliable comparison. Development only. No repair chosen or tested on later data.

| Change | Trades | Net | Drawdown | Decision |
|---|---:|---:|---:|---|
| Early zones · breakout 1 → 0.5 ATR | 4 | -1.36% | -1.81% | More trades, still below the sample or frequency floor |
| Change target from 2R to 1.5R | 1 | -0.25% | -0.92% | No additional closed trades |
| Change target from 2R to 2.5R | 1 | -0.25% | -0.92% | No additional closed trades |
| Early zones · breakout 1 → 0.5 ATR + Change target from 2R to 1.5R | 4 | -1.61% | -2.05% | More trades, still below the sample or frequency floor |
| Early zones · breakout 1 → 0.5 ATR + Change target from 2R to 2.5R | 4 | -1.12% | -1.57% | More trades, still below the sample or frequency floor |

### Momentum • 15m • 2026-11-06 16:30:00+00:00 to 2026-12-11 20:45:00+00:00

630 candles. Holdout begins 2026-12-02 19:15:00+00:00. Data SHA-256 `bbaf96ff673c58323962feea9f7cc6601a8fd9ee18a13ef9f0da1b91670d8909`.

Too few original trades for a reliable comparison. Development only. No repair chosen or tested on later data.

| Change | Trades | Net | Drawdown | Decision |
|---|---:|---:|---:|---|
| Long · RSI14 > 70 → 65 | 19 | -3.01% | -5.39% | No additional closed trades |
| Short · RSI14 < 30 → 35 | 24 | -3.50% | -6.11% | More trades, still below the sample or frequency floor |
| Change target from 2R to 1.5R | 21 | +0.02% | -2.17% | More trades, still below the sample or frequency floor |
| Change target from 2R to 2.5R | 15 | -2.58% | -5.62% | No additional closed trades |
| Long · RSI14 > 70 → 65 + Short · RSI14 < 30 → 35 | 24 | -3.28% | -6.10% | More trades, still below the sample or frequency floor |
| Long · RSI14 > 70 → 65 + Change target from 2R to 1.5R | 21 | +1.49% | -2.17% | More trades, still below the sample or frequency floor |
| Long · RSI14 > 70 → 65 + Change target from 2R to 2.5R | 16 | -2.62% | -5.61% | No additional closed trades |

### Channel • 15m • 2026-11-06 16:30:00+00:00 to 2026-12-11 20:45:00+00:00

630 candles. Holdout begins 2026-12-02 19:15:00+00:00. Data SHA-256 `bbaf96ff673c58323962feea9f7cc6601a8fd9ee18a13ef9f0da1b91670d8909`.

Too few original trades for a reliable comparison. Development only. No repair chosen or tested on later data.

| Change | Trades | Net | Drawdown | Decision |
|---|---:|---:|---:|---|
| Short · RSI14 < 35 → 40 | 25 | -1.99% | -4.50% | More trades, still below the sample or frequency floor |
| Long · highest lookback 20 → 15 | 21 | -2.18% | -5.39% | More trades, still below the sample or frequency floor |
| Wait 1 bar(s) after a stop | 20 | -2.77% | -5.71% | No additional closed trades |
| Wait 3 bar(s) after a stop | 20 | -2.77% | -5.71% | No additional closed trades |
| Change target from 2R to 1.5R | 22 | -2.44% | -5.53% | More trades, still below the sample or frequency floor |
| Short · RSI14 < 35 → 40 + Long · highest lookback 20 → 15 | 26 | -1.73% | -4.50% | More trades, still below the sample or frequency floor |
| Short · RSI14 < 35 → 40 + Wait 1 bar(s) after a stop | 24 | -1.83% | -4.81% | More trades, still below the sample or frequency floor |
| Short · RSI14 < 35 → 40 + Wait 3 bar(s) after a stop | 23 | -1.34% | -4.81% | More trades, still below the sample or frequency floor |
