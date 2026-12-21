# Research integrity checks

Run from the repository root in an isolated Python environment.

```sh
python -m pip install -r api/requirements.txt pytest
python -m pytest -q tests/test_research_integrity.py tests/test_catalog_integrity.py tests/test_repair.py tests/test_validation_engine.py
```

The ledger check runs on full, development, holdout and repair simulations. It independently checks the next open, first protective fill, capped target gaps, stop priority, costs, risk, net P&L, R and aggregate returns. The test fixtures additionally check drawdowns. It does not reconstruct the original signal logic from raw user text, model exchange queue position or resolve intrabar order from ticks. The strategy engine uses completed bars and estimated costs.

## History

The loader requests the existing provider windows. A successful overlapping refresh can extend 5-minute and 15-minute history up to two years. No extrapolation or automatic substitution occurs. The default cache is local. Set VA_CACHE_DIR to a writable persistent mount to retain observations over redeployments. Refreshes happen on demand. A long interruption or changed adjustment basis may restart the series. A cache miss or expired file requires a successful download unless a curated archive is configured.

For older data, mount a read-only directory under VA_HISTORY_DIR and name files by instrument and resolution, e.g. MNQ_15m.csv. Use authorized data, one feed per file and ascending bar-open timestamps in ISO format with timezone offsets. Columns must include timestamp, open, high, low, close and volume. Use blanks for unknown volume. Do not mix futures roots, adjustment methods or spot and futures series. Maintain a separate import manifest with vendor, permissions, session convention and contract rollover policy. Verify against the exchange calendar before activation. Archive files are historical snapshots. They supersede the download for that instrument and timeframe. The date window ends at the last available completed bar. Never treat snapshots as live quotes. Replace files atomically, review the data source again and rerun. Remove the configured file to revert to downloads. The research endpoint limits input to 100,000 bars. Repair comparisons retain the existing 18,000-bar limit.

The saved data coverage includes a digest of normalized prices and any FX conversion column. The digest identifies changes but cannot recreate missing source files. Intervals longer than one bar include legitimate closures. Review calendar gaps separately.

## Interpreting results

Blocked signals are counted once. Sequential rule losses depend on rule order. Loss groups describe the historical ledger. They cannot establish causation. The fresh-window size estimate uses development frequency only. It is not a forecast or a replacement for obtaining observations.

An optional search evaluates development variants and verifies the selected candidate's feature prefix before scoring one later candidate. Reusing dates across separate runs can contaminate the holdout. The report states the within-run scope. Freeze the final candidate and independently collect new data before considering a paper test. No execution permission is granted by a result.
