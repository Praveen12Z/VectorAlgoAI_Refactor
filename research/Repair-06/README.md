# Strategy Repair V6 • offline verification

This branch retains the repair_v1 JSON key with version 6. Review again before running a repair. An offered patch remains an editable research proposal. Check research_status and research_gaps before presenting it. No status authorizes automation. Reports describe historical simulations only.

Five-minute requests use the 60-day Yahoo window. The repair ceiling is 18,000 input bars. In paired mode, explicit ATR stops can move to 75% or 125% of their original multiplier. The account and percentage risk remain fixed. Smaller stops can change size. No second choice is tested after seeing the holdout. The research gate checks 500 combined split trades, profit factor above 1.30 on both segments and a two-year date span. The span does not measure continuous coverage. Short intraday downloads alone cannot clear this gate.

For passing historical screens, the 10,000 seeded shuffles measure maximum closed-equity drawdown under different orders of fixed holdout P&Ls. They exclude intratrade risk, serial dependence and resizing. They cannot establish future profitability. Development hour diagnostics use UTC and require 10 trades per cited hour.

## Checks

From the repository root set PYTHONPATH=. and run these commands with local Yahoo five-minute chart JSON snapshots named CL=F and MCL=F.

- python -m unittest discover -s tests -p 'test_repair*.py'
- python research/Repair-06/smoke.py /path/CL=F
- python research/Repair-06/oil.py /path/CL=F /path/MCL=F

CL snapshot SHA256 fcd098792ae827b9daf41ffe9eb5aa13769f0a31e8d6a55e958f1d00cfd541a0
MCL snapshot SHA256 107360fa675e29338c5fca5062f498090cbf42564ba681e97c8cf32652bbef9a

## Results

The API smoke test used 13,342 CL bars. Generic price-action sweep rules failed with eight changes screened. The zone original had five development trades and seven later trades. The search treated the changes as exploratory. Neither received a patch. These examples use 0.5% risk on USD 50,000 and do not enforce daily limits.

Separate Matrix-09 all-session sweep replication from October 12 through December 18, 2026 used one contract, prior session levels, entries after 10 am New York, flat at noon. Two attempts maximum, stop after the first gross winner. Convert 37.5 and 52.5 basis points to integer ticks. Clip risk to the remaining USD 100 daily budget including modeled fees, round the profit threshold up to the nearest tick and stop at either threshold. Stop gaps can exceed the limit. The USD 100 objective is a threshold, never guaranteed. The original research setup can finish sooner than the target.

| Contract | Days | Trades | Modeled round trip | Net | Double cost net |
|---|---:|---:|---:|---:|---:|
| CL | 45 | 40 | $35 | −$2,000 | −$2,400 |
| MCL | 44 | 48 | $6 | +$187 | −$101 |

Costs assume a one-tick spread, one tick of slippage per side, plus illustrative commission of USD 5 or USD 3. Yahoo futures series can include contract changes. These samples overlap the initial screen. The study is a sizing sensitivity check, not independent forward validation. Neither candidate is ready for automation.
