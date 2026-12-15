# MNQ 03 • Supply and demand on five-minute candles

Exploratory simulation on previously reviewed contracts. No version met both goals consistently. All 18 versions averaging five or more trades lost money. No production changes or EA.

| Selection | Trades | Days with 5–6 | Days $90–120 | Both same day | Net after costs | Net/day |
|---|---:|---:|---:|---:|---:|---:|
| Most days meeting both | 417 | 57 | 15 | 15 | −$1,726 | −$17.09 |
| Highest net among 5+ trades/day | 508 | 65 | 0 | 0 | −$1,844 | −$18.26 |
| Most days with 5–6 trades | 542 | 86 | 0 | 0 | −$3,306 | −$32.73 |
| Highest net overall | 46 | 0 | 18 | 0 | $526 | $5.21 |

The highest net used early zones, a stop one point outside the zone and 2R capped to the remaining $105 objective. It sat out 60 days and lost $492.50 with one extra bar of entry delay. The most frequent $90–120 finish was 50 days, with a $1,312 overall loss. Hitting a target often can conceal large losing days. The $90–120 band includes both endpoints. Higher finishes are separate in screen.csv. Ties in the day counts use net profit.

## Method

Use the [previous data and cost model](../README.md) with one MNQ and $3 total round-trip cost. Of the original 107 eligible days, 101 had complete 02:00–16:00 New York data. Excluded June 19, July 3, August 20, September 7, October 30 and November 5. Reset zones daily. Include idle days. No overnight positions. The September and December contract breakdowns are descriptive and both samples informed the search.

The standard and early rules use the existing price-action analyzer. The four additional rules take a one-candle base up to 1.25 prior ATR14 wide followed by a close at least 0.25 or 0.5 ATR outside. Track up to three zones per side for 50 bars. Allow one or two touches, requiring price to leave completely before rearming. Trade a later touch closing above demand or below supply, skip conflicts, enter next open, one position at a time. No signal on the exit bar.

First pass tested four fixed stop and target pairs in points (15/22.5, 20/30, 25/37.5 and 20/20) and three daily goals ($90, $105, $120). The follow-up tested zone stops one point beyond the outer boundary, entry risk 5–40 points, targets 1R, 1.5R or 2R rounded up to a tick and capped to remaining daily goal after fee. These simulations assume a fill at the opening reference when its distance qualifies. Stops win ambiguous bars. Stop taking new trades after six fills, reaching the daily goal or closing at or below −$120. Thresholds checked after exits can overshoot. No trailing account or margin simulation.

Run `python -m scripts.mnq_zones <September-minute-export> <December-chart-json> docs/mnq/zones`. In screen.csv the target is points for fixed stops and R for zone stops. Stress scenarios replay with double costs or one extra bar of delay. Drawdown uses daily closes. Trade logs use Eastern bar start times and gross prices. All comparisons are retrospective.
