# MNQ 04 • Bollinger continuation through supply and demand

**Research only. Reject for automation.** The best combined configuration earned $1,933 across 101 previously inspected dates, but $1,876.50 came from the September contract. December contributed only $56.50. The worst day lost $519.50. Skipping trades whose estimated stop loss plus costs exceeded the remaining $120 loss budget changed the total to −$1,144.50. No day in this winning configuration combined 5–6 entries with a net $90–120 finish.

## Simulation

Same two contract sources, 02:00–16:00 New York window and 101 complete dates as [MNQ 03](../zones/README.md). One MNQ at $2 per point. $3 modeled round trip. Six trades maximum, one at a time, no new signal on exit bar. Stop initiating trades after closed P&L reaches +$105 or −$120. This can overshoot. Close at session end. All configurations compared on the same history.

- Reset daily. Twenty closes including current close, population standard deviation, 1.5 or 2 deviations. Each of two consecutive closes must exceed its respective upper band or fall below its lower band.
- Previous candle range up to 1.25 prior Wilder ATR14 forms a base when price closes at least 0.5 ATR beyond it. Downward departure creates supply, upward creates demand. Keep three per side for 50 bars. Retests allowed until a close breaks the far edge.
- Long on first close through supply high above upper band, followed by another close above both. Reverse for a short through demand. In same mode the first breakout must also start the band crossing. Outside mode allows price already outside. Bands control omits zones and requires a fresh band crossing.
- Enter at the following open. Stop one tick beyond the confirmation candle low for longs or high for shorts. Skip opens beyond the stop. Fixed stop or tighten after each completed candle for the following bar. Targets 10, 20, 35, 50 or 75 points. Stops take precedence on ambiguous bars. Stop gaps fill at open, positive target gaps capped. Reference prices before costs.
- The highest net setting per mode is replayed with doubled fees, one-bar delay, and an additional budget screen. The latter checks opening price risk against $120 less any current net daily loss. No extra allowance for prior gains. Actual gap losses can exceed this.

## Target comparison

Two deviations, outside mode, fixed confirmation stop, no pre-entry budget filter.

| Points | Trades | Net | Per day |
|---:|---:|---:|---:|
| 10 | 140 | −$1,104.50 | −$10.94 |
| 20 | 139 | −$241.50 | −$2.39 |
| 35 | 135 | $645 | $6.39 |
| 50 | 134 | $1,445 | $14.31 |
| 75 | 121 | $1,933 | $19.14 |

The 75-point case had 41 losing days, 19 idle, 4 within $90–120 and 29 above $120. Daily close drawdown $781.50. Doubled costs left $1,570. The strict same-bar crossing earned $1,756 before the risk screen and lost $1,068 with it.

Run `python -m scripts.mnq_band_zones <September-minute-export> <December-chart-json> docs/mnq/bands`. The 60-row screen includes 40 combined settings and 20 controls. Trade timestamps refer to bar opens. No fresh holdout or live execution.
