# MNQ 07 • VWAP, Bollinger Bands and EMA

Reject for automation. On 98 previously studied sessions the breakout reached +$120 on 43 days and −$300 on 15. Those days netted +$660 together. The other 40 days lost $3,063, leaving −$2,403. Daily closing drawdown was $3,676.

One MNQ, five-minute bars from 02:00–16:00 New York, flat at session end. Reset indicators and daily net each session. After 50 bars, use volume-weighted typical price since 02:00, Bollinger Bands with 20 closes and two population standard deviations, and EMA50. For trend trades require close on the trade side of both VWAP and EMA with EMA rising for longs or falling for shorts versus three bars earlier.

- Breakout enters after the first close beyond the trend-side band.
- Pullback crosses the middle band in trend direction while still inside the outer band.
- Reentry returns inside the bands from beyond the opposite band with the trend checks satisfied.
- Fade reverses a return from beyond an outer band while price remains on the breakout side of VWAP and EMA. No EMA slope requirement.

Next open, one position at a time, no trade count cap. No signal on the exit bar. Stop 20, 37.5 or 50 points and target 35 or 75 points. Clip distances to the remaining −$300 and +$120 daily boundaries including the $3 round-trip charge. Stop immediately for the session after either boundary. Stops take precedence on ambiguous bars. Adverse gaps can exceed the loss threshold.

Ranked 24 September-contract configurations by net at doubled costs with at least 30 trades. Even the leader lost at doubled costs. Replayed that breakout (50 stop, 35 target) on December for diagnosis. Separately examined a low-frequency 50/75 reentry after seeing the primary outcome. Its $619 September gain was erased by a $672.50 December loss. Lag 1 is an additional bar of delay. Neither period is independent validation.

Run `python study.py <September-minute-export> <December-chart-json>` with the frozen sibling MNQ-VWAP-06D-v1 present. Run `python -m unittest test_limits` in this directory. Uses the earlier eligible dates except October 7–9 before the refreshed MNQZ26.CME snapshot. Source SHA256 values follow.

- September 19e4cced2f5da3d648c3703554e2a1e92532dcb6062344a58400186c58363715
- December e7d7e16ea1d0d32e343d408bff355e75e90d285b1a66ae0e9ba355e4d616275f
