"""Reconcile completed orders independently of the position and exit helpers."""
import numpy as np


def reconcile(frame, ledger, costs, metrics, capital):
    n = len(ledger)
    if n != metrics["num_trades"]:
        raise ValueError("Ledger count mismatch")
    if not n:
        return {"trades": 0, "status": "no_fills"}
    entries = frame.index.get_indexer(ledger.entry_time)
    signals = frame.index.get_indexer(ledger.signal_time)
    if (signals < 0).any() or (entries != signals + 1).any():
        raise ValueError("Entry did not follow its signal")
    if (ledger.exit_time < ledger.entry_time).any() or (
        ledger.entry_time.iloc[1:].to_numpy() < ledger.exit_time.iloc[:-1].to_numpy()
    ).any():
        raise ValueError("Out-of-order fills")
    if not ledger.direction.isin(["long","short"]).all() or (ledger["size"] <= 0).any():
        raise ValueError("Invalid direction or quantity")

    def verify(actual, expected, label):
        if not np.isfinite(actual).all() or not np.isfinite(expected).all() or not np.allclose(
            actual, expected, rtol=1e-9, atol=1e-8
        ):
            raise ValueError("Ledger mismatch in " + label)

    qty = ledger["size"]
    sign = np.where(ledger.direction == "long", 1, -1)
    verify(ledger.entry_price, frame.open.to_numpy()[entries], "open")
    verify_exits(frame, ledger, entries)
    gross = sign * qty * (ledger.exit_price - ledger.entry_price) * ledger.exit_point_value
    fees = qty * (costs.commission_per_unit_round_turn + ledger.point_value *
                  (costs.spread_points + 2 * costs.slippage_points_per_side))
    risk = sign * qty * (ledger.entry_price - ledger.initial_stop) * ledger.point_value + fees
    net = gross - fees
    verify(ledger.gross_pnl, gross, "gross")
    verify(ledger.trading_cost, fees, "fees")
    verify(ledger.risk_amount, risk, "risk")
    verify(ledger.pnl, net, "net")
    verify(ledger.rr, net / risk, "R")
    verify(metrics["total_return_pct"], 100 * net.sum() / capital, "return")
    verify(metrics["win_rate_pct"], 100 * (ledger.pnl > 0).mean(), "win rate")
    losses = -ledger.pnl.clip(upper=0).sum()
    if losses:
        verify(metrics["profit_factor"], ledger.pnl.clip(lower=0).sum() / losses, "profit factor")
    elif metrics["profit_factor"] != (np.inf if ledger.pnl.max() > 0 else 0):
        raise ValueError("Ledger mismatch in profit factor")
    return {"trades": n, "status": "reconciled", "net": float(net.sum()), "fees": float(fees.sum())}


def verify_exits(frame, ledger, entries):
    """Check first protective touches independently using a single price array."""
    candles = frame[["open","high","low","close"]].to_numpy(dtype=float)
    exits = frame.index.get_indexer(ledger.exit_time)
    for i, j, trade in zip(entries, exits, ledger.itertuples(index=False)):
        # Session liquidation is timestamped at the end of its 15-minute candle.
        if trade.exit_reason == "session_close":
            import pandas as pd
            j = frame.index.get_loc(trade.exit_time - pd.Timedelta(minutes=15))
        if j < i:
            raise ValueError("Missing or reversed exit candle")
        if "contract" in frame:
            if i < 1 or not frame.contract.iloc[i-1:j+1].eq(trade.contract).all():
                raise ValueError("Fill crosses a contract boundary")
        sign = 1 if trade.direction == "long" else -1
        stop = sign * trade.initial_stop
        target = np.inf if trade.initial_target is None or np.isnan(trade.initial_target) else sign * trade.initial_target
        expected = None
        for k in range(i,j+1):
            o,h,l,c = candles[k]
            opening = sign * o
            if opening <= stop:
                expected = ("SL",o)
            elif opening >= target:
                expected = ("TP",sign*target)
            elif k == j and trade.exit_reason in ("indicator_exit","holding_limit"):
                expected = (trade.exit_reason,o)
            elif min(sign*h,sign*l) <= stop:
                expected = ("SL",sign*stop)
            elif max(sign*h,sign*l) >= target:
                expected = ("TP",sign*target)
            elif ("contract" in frame and k+1 < len(frame) and
                  frame.contract.iat[k] != frame.contract.iat[k+1]):
                expected = ("contract_roll",c)
            elif k == j and (trade.exit_reason == "session_close" or
                             (trade.exit_reason == "time_exit" and k == len(frame)-1)):
                expected = (trade.exit_reason,c)
            if expected is not None:
                break
        if (expected is None or k != j or expected[0] != trade.exit_reason or
                not np.isclose(expected[1],trade.exit_price,rtol=1e-10,atol=1e-10)):
            raise ValueError("Exit does not reconcile with candle path")
