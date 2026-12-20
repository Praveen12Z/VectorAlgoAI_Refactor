"""Diagnostic summaries for research. Never used to rank variants."""
import numpy as np
import pandas as pd


def attribution(ledger):
    if ledger is None or ledger.empty:
        return {}
    pnl = ledger.pnl.astype(float)
    def summarize(labels):
        return {str(k): dict(trades=len(group), losses=int((group < 0).sum()),
                            net=round(float(group.sum()), 2))
                for k, group in pnl.groupby(labels)}
    out = {k: summarize(ledger[k]) for k in ("exit_reason", "direction") if k in ledger}
    if "entry_time" in ledger:
        ts = pd.to_datetime(ledger.entry_time)
        if ts.dt.tz is not None:
            out["hour_utc"] = summarize(ts.dt.tz_convert("UTC").dt.strftime("%H"))
    return out


def drawdown_shuffle(pnl, runs=10000, seed=610):
    """Permutation drawdowns in account units, including the initial zero peak."""
    values = np.asarray(pnl, dtype=float)
    if values.ndim != 1 or not len(values) or not np.isfinite(values).all():
        raise ValueError("Expected finite closed trade P&L")
    rng = np.random.default_rng(seed)
    losses = np.empty(runs)
    batch = max(1, min(256, 200000 // len(values)))
    for i in range(0, runs, batch):
        size = min(batch, runs-i)
        curves = rng.permuted(np.broadcast_to(values, (size, len(values))), axis=1)
        np.cumsum(curves, axis=1, out=curves)
        peaks = np.maximum.accumulate(curves, axis=1)
        np.maximum(peaks, 0, out=peaks)
        losses[i:i+size] = (peaks-curves).max(axis=1)
    return dict(runs=runs, seed=seed, trades=len(values), units="account units",
                method="fixed closed P&L shuffled without replacement",
                p50=round(float(np.median(losses)), 2),
                p95=round(float(np.quantile(losses, .95)), 2))


def research_check(report, prices, dev, hold, ledger):
    count = dev["num_trades"] + hold["num_trades"]
    gaps = []
    if count < 500:
        gaps.append(f"{count} of 500 closed trades")
    if min(dev["profit_factor"], hold["profit_factor"]) <= 1.30:
        gaps.append("profit factor must exceed 1.30 in both periods")
    if not isinstance(prices.index, pd.DatetimeIndex) or prices.index[-1] < prices.index[0]+pd.DateOffset(years=2):
        gaps.append("less than two years of dated history")
    if ledger is None or len(ledger) != hold["num_trades"]:
        gaps.append("missing holdout ledger")
    else:
        report["holdout_shuffle"] = drawdown_shuffle(ledger.pnl)
    report["research_gaps"] = gaps
    report["research_status"] = "more_evidence" if gaps else "forward_test_only"
    if gaps:
        return "Historical screen passed. More evidence needed before forward testing — " + ", ".join(gaps) + "."
    return "Historical screen passed. Freeze the rules for paper testing. Live execution remains disabled."
