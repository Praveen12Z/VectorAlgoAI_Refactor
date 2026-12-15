# MNQ-VWAP-06D v1 • Delayed high rejection

Frozen research candidate from VectorAlgoAI Experiment 06, commit ca3db952b05dcafa3358ccfb73171f1a6f28765d. Preserve this version unchanged. The delay was identified during historical stress testing on previously inspected data. No independent validation or live deployment.

## Historical simulation

One MNQ, 101 eligible dates, 260 shorts. Net $2,516.50 after $3 per round trip. Mean $24.92 per eligible day. Profit factor 1.32. Daily closing drawdown $430.50. 50 days reached +$120 and 6 reached −$300. September contract net $1,565.50 and December contract net $951. Removing the extra five-minute delay reduced net to $586.50. Doubled costs with delay returned $2,129.50 and without delay lost $95.50.

## Frozen rules

1. Use five-minute bars from 02:00 to 16:00 New York time. VWAP accumulates typical price (high + low + close)/3 weighted by bar volume from 02:00. Reset the running high at 02:00 and 09:30. Only include earlier bars in the high.
2. Require the previous close at or below that high. The signal bar must trade above it and close below it while closing above VWAP. Short only.
3. Require the following bar to close below the original high. Wait one additional complete bar, with no further price test. Enter at the next open. A 10:00 signal bar means a 10:15 entry.
4. Stop one tick above the confirmation high. Skip if entry is at or above the stop. Target 75 points. Clip both distances to remaining daily limits using $2 per point and round-trip costs. Stop trading at net +$120 or −$300. One position at a time, no trade count cap, no new signal on exit bar. Flat by 16:00.
5. On ambiguous bars stop first. Gap stops fill at open, target fills capped. Real losses can exceed modeled limits.

## Reproduction

The saved files contain the daily results, trade ledger, four stress scenarios and standalone Python verifier. Lag 1 and fee 3 is the frozen case. Timestamps denote bar opens in New York. Reference prices exclude costs. The verifier uses the frozen date list and requires NumPy, pandas and the original source files, which are excluded from this archive.

Run `python verify.py "MNQ 09-26.Last_min.txt" MNQZ26.CME` with the original UTC minute-end export and Yahoo Finance 5-minute JSON snapshot. SHA-256 inputs follow.

- September 19e4cced2f5da3d648c3703554e2a1e92532dcb6062344a58400186c58363715
- December 989ce3f5f35e60ff4db23b832b09b6489d93640d8af0371ea4908730c88caa7c
