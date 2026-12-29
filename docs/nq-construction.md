# NQ outright construction and historical incident

The two-year NQ hourly attachment had 11,803 bars. Comparing the 4,288
matching UTC starts against the pinned historical export produced zero exact
OHLC matches before adjustment. Six additional timestamps in the primary
window were absent from the reference. The reference ends earlier for other
windows. These figures are specific to the pinned inputs.

The TGT Analytics continuous file has no delivery month. The independent
export also lacks per-row delivery labels. Neither can supply a verified
outright series. They remain diagnostic evidence. The API identifies the old
attachment as exploratory, retains its hash and bars, and refuses verification
for an NQ primary with no contract column. Rechecking a saved record does not
rewrite it. Never reuse the reference as the primary or derive NQ prices from
MNQ.

## Accounting for the 4,288 differences

Group by New York sessions opening at 18:00 the previous evening. Session
dates below are inclusive. Median close offsets are primary minus reference
in points. A parallel shift means all four prices differ by that exact median.

| 2025 sessions | Bars | Median offset | Parallel shifts | Other |
|---|---:|---:|---:|---:|
| Mar 21 – Jun 6 | 1,242 | 708.50 | 1,130 | 112 |
| Jun 9 – Jun 13 | 115 | Roll window | — | — |
| Jun 16 – Aug 29 | 1,254 | 494.00 | 1,159 | 95 |
| Sep 1 – Sep 12 | 226 | Roll window | — | — |
| Sep 15 – Dec 12 | 1,451 | 256.50 | 1,340 | 111 |

The comparison feed moved relative to MNQ earlier than the customary US
equity roll in June and September. This is consistent with different roll
rules. The exact delivery months cannot be proven from either continuous
series. Two of the 3,631 original equal-delta bars were not parallel shifts
at the stable-period median. The 3,629 figure uses the stricter definition.

Of the remaining 318 non-transition differences, 266 were at most one point
after centering and 52 exceeded one point. All 318 had volume differences.
In 243, an adjacent UTC hour in the same period had exactly the opposite volume
difference. This suggests different aggregation boundaries but does not prove
which feed is correct. The largest residual was 146.5 points on May 1 at
15:00 UTC. These retrospective offsets are never applied to fills, levels,
features or published archives.

## Build a new version

Supply independently sourced historical NQ outright one-minute trades aggregated
as closed, unadjusted bars, with all relevant overlapping expiries. Use columns
timestamp,open,high,low,close,volume,contract. Each timestamp must be the bar
open with an explicit UTC offset. Contract format is NQM25, NQU25, NQZ25,
NQH26, etc. Confirm vendor coverage, licensing and minute labels before use.
The reviewed calendar covers 2025 through 2027 only. Do not silently extend it.
The chosen policy switches on the CME customary US equity index roll trade
date, beginning the prior evening in New York. CME lists the dates at
https://www.cmegroup.com/trading/equity-index/rolldates.html.

Run from the repository root with a new output directory.

```sh
python -m core.nq_contracts /private/nq-minutes.csv 1h /private/new-version
```

Repeat for 5m, 15m and 4h. Supply the complete minute range including
bar boundaries. Aggregation keeps observed trades only. A 4h final bucket
may be shorter at the session close. Missing minutes still require audit.
The builder rejects absent whole selected sessions, invalid prices, spreads,
duplicate instrument timestamps and incomplete roll boundaries. The selected
contract uses its own prices and volume. No roll gap is booked as P&L.

Check the results with an independent, same-contract source per
futures-verification.md. Mount the directory read-only as VA_HISTORY_DIR
after review. Use the normal server history path, without selecting a legacy
file attachment. The new frozen dataset binds the ordered contract labels
to the candles. Indicators warm up separately in each contract. The simulator
closes an open position at the outgoing final bar's close, charging the
normal modeled round-trip costs. The incoming contract needs a new signal.
This is a flat-at-roll research policy. It does not simulate spread fills.

The raw NQ minute source was unavailable during the incident review.
The replacement history has not been built from exchange data. A successful
fixture test validates implementation behavior only.
