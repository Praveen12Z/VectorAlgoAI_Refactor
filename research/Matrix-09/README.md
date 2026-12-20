# Matrix 09 • five-minute cross-market research

This is a standardized entry comparison of 110 configurations drawn from the session, walk, zone, price action, band, VWAP, MNQ-07, Multi-08 and intraday repair research. It does not duplicate each original sizing grid, train the Ridge model, run every V5 repair permutation, or retrieve private dashboard drafts. Indicator studies by themselves are not complete strategies.

## Reading the results

Each source and configuration has its own independent account. Never sum the rows as a portfolio. Matrix includes 258 dashboard labels and the additional 6N currency future. The summaries deduplicate GC / XAUUSD, SI / XAGUSD and CL / WTI. GOLD also maps to GC. Empty metrics mean that the run was unavailable. No trades means the replay ran without an entry. Daily includes inactive eligible days. Daily DD uses closing equity and excludes intraday excursions. Mean day includes zero-trade days and excludes unavailable days.

Yahoo Finance five-minute bars, weekdays 12 October through 18 December 2026. Futures are research series that may roll. Cash indices and commodity proxies can differ from execution prices. FX uses the first non-USD currency's futures volume if mapped, aligned by timestamp. FX prices remain the pair's prices. For volume-dependent rules require finite, nonnegative volume with at least half the block positive. This retrospective filter, session completeness checks, varying data availability and gaps can introduce selection bias.

The general replay uses the first uninterrupted block of at least 25 bars per day. Futures, crypto and FX use 02:00–16:00 New York, North American equities and indices 09:30–16:00, others the exchange date. No filling gaps. Indicators restart each day. The VW high family uses blocks starting at 02:00 or at most 90 bars long. Running high resets after 90 bars. Fixed references use complete sessions that have already ended. NY rules use a complete 09:30–12:00 window. Session grid trades from 10:00 to noon after measuring the US opening range. Overseas requires Tokyo, Berlin and London windows. These US session tests are limited to North American feeds and the extended-hours universe.

## Execution

Normalize the first open to 10,000 and value each point at USD 2, about USD 20,000 synthetic exposure. NY and session tests normalize at 09:30. This changes sizing from prior studies. No broker lot, currency conversion, financing, contract rounding or symbol-specific execution model. Each run pays USD 3 per round trip, and the stress replay pays USD 6 with risk limits recalculated. Signals enter at a later open, one position at a time. Stop first for ambiguous bars, target capped, stop gaps filled at the open. Close by window end. Clip stops and targets to the remaining net daily budget of ±USD 100. Stop if the remaining downside cannot cover the fee. Adverse gaps can exceed the limit. No compounding.

- Zone, action, NY and VWBB use a gross USD 50 stop and USD 35 target. Zone edge uses a one-point buffer and 1.5R. Base suffixes specify displacement in ATR and permitted touches.
- ATR variants use 1.5 ATR and 2R. Channel uses the previous 20 bars and RSI 65/35. Momentum uses EMA20 and RSI 70/30.
- BB and filter use the confirmation candle stop and 35 normalized points of reward. VWBB combines EMA50, VWAP and Bollinger bands. VW high setups use a candle stop and 75 points. Suffix 1 waits one confirmation bar. 06D adds another bar of delay.
- Session grid uses 37.5/52.5 or 50/75 points before caps, up to two trades. Separate MNQ-contracts replay uses actual one-contract points at USD 2 per point for the all-session 37.5 sweep, September and December 2026 contracts. The latter overlaps the screen.

## Selection

First 35 weekdays through November 27, final 15 from November 30. Adequate requires 25 and 10 eligible days, 30 and 15 trades respectively. Screen requires adequate coverage and positive net in both windows at both costs. Shortlist uses later results and is exploratory. EarlyLeaders selects one rule per source by highest early stressed net with positive early returns at both costs and sufficient early sample. No later results enter that ranking. Thousands of related tests, overlapping dates from previous work and selection bias preclude a claim of independent validation.

## Reproduction

Run from the repository root with PYTHONPATH=. and OPENBLAS_NUM_THREADS=1. Use empty cache, main, sessions and output directories. download.py takes the cache path and fetches a rolling 60-day window. Exact reproduction requires the original cached snapshots matching Sources.csv. matrix.py takes cache and main paths. sessions.py takes cache and sessions paths. check.py takes cache and sessions paths. report.py takes main, sessions and output paths. mnq_check.py takes the September minute export, December Yahoo contract JSON and output file.

## Results for the cached window

22,148 eligible combinations, 21,720 with trades. 317 passed the basic screen and 276 also kept both replays above or at the loss floor (NoOverruns). An observed floor does not guarantee future execution. Of 215 early leaders, 45 passed the basic screen. The median later net of early leaders was negative USD 56.97. No strategy achieved the goal every day.
