# NQ and MNQ price verification

The FastAPI research service checks the prepared primary frame on new runs.
The saved report is under full_metrics.data_coverage.futures_verification.
The existing source line shows a short summary. POST /futures-check accepts
the owner's record_hash, like /replay. It rechecks a versioned snapshot without
saving a new strategy, consuming a slot, rerunning execution or changing history.
The check does not change fills, stops or the primary dataset.

## Interpreting the results

Default reference data comes from the public historical TopstepX export at
https://github.com/axb0306/cme-futures-ohlc/tree/60abd3fb6369c6ce0b6a4a65b0f2562fc96b1264.
The files are pinned by SHA-256. Only summaries are returned. This is diagnostic
evidence, with unknown adjustment and contract continuity. It cannot certify
a strategy. Intraday checks use UTC opening timestamps, never nearest matches.
Four-hour checks require four complete hourly observations. Daily comparisons
use vendor date labels. The last public bar is omitted as potentially forming.
The hourly series starts in March 2025, the five and fifteen minute series in
January 2026. All public references end in April 2026.

- Matched means the opening time exists in both sources. Different means at
  least one OHLC price differs beyond floating point noise.
- Outside means the primary bar is outside the reference period. Reference
  missing counts holes within that period. Primary missing counts reference
  bars absent within the primary window. Neither detects bars absent from both.
- Trades are numbered from one. Exposure covers the inclusive signal to exit
  window. Missing coverage is separate. Neither measure proves a change to P&L,
  and earlier indicator history can affect later trades.
- A uniform price offset can suggest back adjustment or differing roll rules.
  No automatic correction is made. Do not treat disagreement as provider error.
- Failed verification suppresses a passing validation verdict and full-run A/B
  grades. Original statistical outcomes are retained in the report.

## Operator-managed references

To supply current licensed bars, mount a read-only directory and set
VA_FUTURES_REFERENCE_DIR on the API. No provider purchases or credentials are
needed by the app. A configured directory disables the public fallback.
Publish MNQ_5m.csv and MNQ_5m.json for MNQ five-minute history, and similarly
for NQ, 15m, 1h, 4h or 1d. Use an atomic update, with the manifest last.

CSV header is datetime,open,high,low,close,volume,contract,primary_contract.
Use unique increasing UTC bar starts, finite prices, closed bars and unadjusted
contract symbols such as MNQH26. Supply primary_contract from independently
reviewed primary contract mapping, never by copying the reference contract.
Leave that column out if the primary mapping is unknown.

JSON fields are market, timeframe, provider, sha256, independent, closed_only,
reviewed_dataset_id and same_session_and_rolls. Provider is one of Databento,
CME, IBKR or WealthCharts. Use the SHA-256 of exact CSV bytes. Set independent
and closed_only to true only after checking provenance. Bind the review to the
full candles-v1 ID. Only assert same_session_and_rolls after checking bar
conventions, session boundaries, adjustments and actual contract schedules.
These operator declarations are a trust boundary. Matching filenames or headers
alone cannot establish source authenticity.

A confirmed full window can produce a separate reference rerun using the
original strategy and cost model. A different contract, partial coverage or
off-tick data blocks the rerun. Different prices or performance block a pass.
Price verification alone is never a recommendation to trade.
