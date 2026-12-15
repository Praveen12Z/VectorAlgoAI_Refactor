# MNQ 06 • VWAP and session highs

Historical simulation on the same 101 complete days as [Experiment 03](../zones/README.md). Previously inspected data. No independent confirmation or live deployment. One MNQ at a time, unlimited sequential trades. Fees and friction modeled at $3 round trip. A gap through a stop can exceed the planned $300 loss. No funding rules modeled.

| Selection | Entries | Net | Days at +$120 | Days at −$300 | Daily close drawdown |
|---|---:|---:|---:|---:|---:|
| Best fixed highs | 295 | $1,499 | 44 | 5 | $931 |
| Best combined highs | 503 | $1,020 | 46 | 11 | $600 |
| Most active | 1,007 | −$5,626 | 38 | 23 | $5,904.50 |
| Best confirmed running high | 308 | $586.50 | 45 | 6 | $1,490 |
| Same confirmed signal delayed another bar | 260 | $2,516.50 | 50 | 6 | $430.50 |

The last row was discovered during stress testing. It is an exploratory timing variation. With doubled costs its net was $2,129.50. Without that delay, doubling costs reduced the confirmed version to −$95.50. No reliable daily profit established.

## Definition

- VWAP resets at 02:00 New York, using cumulative five-minute typical price times volume divided by cumulative volume. This is a bar estimate for the study window. The two vendors' volume fields may differ.
- Fixed highs are the completed Tokyo, Frankfurt, London and New York ranges from [the first experiment](../README.md). Running highs use prior bars only, resetting at 02:00 and 09:30 Eastern. In combined mode check fixed levels first, then running. One signal at a time.
- Break buys a fresh close above a high and VWAP. Fade shorts a wick above a high that closes below the high but above VWAP. Reject shorts the same pattern below VWAP. Both short patterns require the prior close at or below the high. Trend includes break and reject. All includes all three.
- Test immediate next open or require one additional closed bar on the breakout or rejection side and enter at the following open. Stop a tick beyond the last signal or confirmation candle. Skip entries already through the stop. Stress delay waits another bar without moving that stop. Per-trade targets 20, 40 or 75 points. No new signal on exit bar. Flat at 16:00.
- Adjust stop and target distances at entry to the remaining net daily boundaries including round-trip costs. Stop first on ambiguous bars. Adverse gaps fill at open, positive gaps at target. Stop for the day once a boundary is reached.
- 90 configurations. Best and combined use fade without confirmation and 75 points. Active uses both level sources, all signals, no confirmation and 20 points. Confirmed uses running highs, fade and 75 points. Five_six counts exactly five or six trades. Lag counts extra bars after the selected confirmation policy.

Run `python -m scripts.mnq_vwap <September-minute-export> <December-chart-json> docs/mnq/vwap`. See screen.csv, stress.csv and the per-policy ledgers. Bar timestamps are Eastern start times. Trade prices exclude costs. Net includes costs.
