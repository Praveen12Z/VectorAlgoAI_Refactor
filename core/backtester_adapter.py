# core/backtester_adapter.py

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_CEILING
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd

from .session_rejection import BAR, rejection_features, session_index
from .strategy_config import StrategyConfig
from .execution_profile import allowed
from .ledger_audit import reconcile


@dataclass
class Position:
    signal_time: pd.Timestamp
    direction: str          # "long" or "short"
    entry_time: pd.Timestamp
    entry_price: float
    sl: float | None
    tp: float | None
    risk_per_unit: float | None  # distance to stop (for RR)
    size: float
    risk_amount: float
    point_value: float
    trading_cost_per_unit: float
    setup_level: float | None = None


@dataclass(frozen=True)
class ExecutionCostModel:
    """Explicit round-trip friction assumptions for one traded unit."""

    spread_points: float = 0.0
    slippage_points_per_side: float = 0.0
    commission_per_unit_round_turn: float = 0.0

    def __post_init__(self) -> None:
        values = (
            self.spread_points,
            self.slippage_points_per_side,
            self.commission_per_unit_round_turn,
        )
        if any(not np.isfinite(float(value)) or float(value) < 0 for value in values):
            raise ValueError("Execution-cost assumptions must be finite and non-negative.")

    @property
    def enabled(self) -> bool:
        return any(
            float(value) > 0
            for value in (
                self.spread_points,
                self.slippage_points_per_side,
                self.commission_per_unit_round_turn,
            )
        )

    def cash_per_unit(self, point_value: float) -> float:
        price_friction = self.spread_points + 2 * self.slippage_points_per_side
        return price_friction * point_value + self.commission_per_unit_round_turn

    def as_dict(self) -> Dict[str, float]:
        return {
            "spread_points": float(self.spread_points),
            "slippage_points_per_side": float(self.slippage_points_per_side),
            "commission_per_unit_round_turn": float(self.commission_per_unit_round_turn),
        }
    

def _get_val(row: pd.Series, token):
    if isinstance(token, (int, float)):
        return float(token)
    if isinstance(token, str):
        try:
            return float(token)
        except ValueError:
            return float(row[token])
    return float(token)


def _check_conditions(row: pd.Series, conds: List[Dict], previous_row: pd.Series | None = None) -> bool:
    if not conds:
        return False
    for c in conds:
        if c.get("type") == "cross_above":
            if previous_row is None:
                return False
            left_now = _get_val(row, c.get("left"))
            right_now = _get_val(row, c.get("right"))
            left_before = _get_val(previous_row, c.get("left"))
            right_before = _get_val(previous_row, c.get("right"))
            if not (
                np.isfinite(left_now)
                and np.isfinite(right_now)
                and np.isfinite(left_before)
                and np.isfinite(right_before)
                and left_before <= right_before
                and left_now > right_now
            ):
                return False
            continue
        left = _get_val(row, c.get("left"))
        right = _get_val(row, c.get("right"))
        op = c.get("op", "==")
        if op == ">":
            ok = left > right
        elif op == "<":
            ok = left < right
        elif op == ">=":
            ok = left >= right
        elif op == "<=":
            ok = left <= right
        elif op == "==":
            ok = left == right
        else:
            ok = False
        if not ok:
            return False
    return True


def _build_exits(row: pd.Series, cfg: StrategyConfig, side: str) -> Tuple[float | None, float | None, float | None]:
    """
    Return (sl, tp, risk_per_unit) for the given side based on ATR rules.
    """
    exit_rules = (cfg.raw.get("exit", {}) or {}).get(side, []) or []
    # Keep quoted decimal levels exact through both the stop and R target.
    # A global epsilon would turn genuine near misses into fills.
    entry = Decimal(str(row["close"]))
    direction = 1 if side == "long" else -1
    sl = tp = None
    for rule in exit_rules:
        kind = rule.get("type")
        if kind == "signal_price_sl":
            sl = Decimal(str(row[rule["column"]]))
        elif kind == "fill_rr_tp":
            if sl is None:
                raise ValueError("An R-multiple target requires a preceding stop rule.")
            tp = entry + Decimal(str(rule["multiple"])) * (entry - sl)
        elif kind in ("atr_sl", "signal_atr_sl", "atr_tp"):
            basis = Decimal(str(row[rule["atr_col"]]))
            distance = direction * Decimal(str(rule.get("multiple", 2))) * basis
            if kind == "atr_tp":
                tp = entry + distance
            else:
                anchor = Decimal(str(row["signal_close"])) if kind == "signal_atr_sl" else entry
                sl = anchor - distance

    risk = None if sl is None else float(direction * (entry - sl))
    return (None if sl is None else float(sl), None if tp is None else float(tp), risk)


def _resolve_bar_exit(position: Position, row: pd.Series) -> Tuple[str | None, float | None]:
    """Resolve protective exits from OHLC data using a conservative policy.

    Candle data does not reveal whether the high or low occurred first. When a
    stop and target are both touched inside the same candle, the stop is assumed
    to have occurred first. This avoids manufacturing optimistic backtests.
    """
    high = float(row["high"])
    low = float(row["low"])
    open_price = float(row["open"])

    if position.direction == "long":
        if position.sl is not None and open_price <= position.sl:
            return "SL", open_price
        if position.tp is not None and open_price >= position.tp:
            return "TP", float(position.tp)
        stop_hit = position.sl is not None and low <= position.sl
        target_hit = position.tp is not None and high >= position.tp
        if stop_hit:
            return "SL", min(open_price, float(position.sl))
        if target_hit:
            return "TP", float(position.tp)
    else:
        if position.sl is not None and open_price >= position.sl:
            return "SL", open_price
        if position.tp is not None and open_price <= position.tp:
            return "TP", float(position.tp)
        stop_hit = position.sl is not None and high >= position.sl
        target_hit = position.tp is not None and low <= position.tp
        if stop_hit:
            return "SL", max(open_price, float(position.sl))
        if target_hit:
            return "TP", float(position.tp)

    return None, None


def _open_position(
    row: pd.Series,
    cfg: StrategyConfig,
    side: str,
    ts: pd.Timestamp,
    equity: float,
    cost_model: ExecutionCostModel,
    signal_time: pd.Timestamp | None = None,
) -> Position:
    sl, tp, risk_per_unit = _build_exits(row, cfg, side)
    if risk_per_unit is None or not np.isfinite(risk_per_unit) or risk_per_unit <= 0:
        raise ValueError(
            "The strategy has no executable protective stop, so risk-based position "
            "sizing cannot be calculated. Add a valid stop-loss before backtesting."
        )

    risk_cfg = cfg.raw.get("risk", {}) or {}
    risk_pct = float(risk_cfg.get("risk_per_trade_pct", 0.0))
    point_value = float(risk_cfg.get("point_value", 1.0))
    if not 0 < risk_pct <= 100:
        raise ValueError("risk_per_trade_pct must be greater than 0 and no more than 100.")
    if not np.isfinite(point_value) or point_value <= 0:
        raise ValueError("risk.point_value must be a positive number.")

    policy = cfg.raw.get("execution_v2", {})
    if tp is not None:
        reward = (tp - float(row["close"])) * (1 if side == "long" else -1)
        if not np.isfinite(reward) or reward <= 0:
            raise ValueError("Invalid target price")
    if policy.get("model") == "contracts":
        tick = Decimal(str(policy["tick"]))
        point_value = policy["multiplier"]
        entry = Decimal(str(row["close"]))
        sign = 1 if side == "long" else -1

        def outward(distance):
            ticks = (distance / tick).to_integral_value(rounding=ROUND_CEILING)
            return max(1, ticks) * tick

        rounded = outward(Decimal(str(risk_per_unit)))
        risk_per_unit = float(rounded)
        sl = float(entry - sign * rounded)
        if tp is not None:
            tp = float(entry + sign * outward(abs(Decimal(str(tp)) - entry)))
    if policy.get("model") == "fx":
        if policy.get("inverse") and sl <= 0:
            raise ValueError("Invalid FX stop")
        point_value = 1/sl if policy.get("inverse") else float(row.get("quote_usd",1))
    risk_amount = equity * risk_pct / 100.0
    trading_cost_per_unit = cost_model.cash_per_unit(point_value)
    risk_cash_per_unit = risk_per_unit * point_value + trading_cost_per_unit
    size = risk_amount / risk_cash_per_unit
    if policy.get("model") == "contracts":
        size = int(size)
        risk_amount = size * risk_cash_per_unit
    return Position(
        signal_time=signal_time if signal_time is not None else ts,
        direction=side,
        entry_time=ts,
        entry_price=float(row["close"]),
        sl=sl,
        tp=tp,
        risk_per_unit=risk_per_unit,
        size=size,
        risk_amount=risk_amount,
        point_value=point_value,
        trading_cost_per_unit=trading_cost_per_unit,
        setup_level=float(row["setup_level"]) if pd.notna(row.get("setup_level")) else None,
    )


def _grade_strategy(total_ret: float, pf: float, win_rate: float, num_trades: int) -> str:
    if num_trades < 10:
        return "D"
    if pf > 1.6 and total_ret > 15 and win_rate > 50:
        return "A"
    if pf > 1.3 and total_ret > 5:
        return "B"
    if pf > 1.05:
        return "C"
    return "D"


def run_backtest_v2(
    df: pd.DataFrame,
    cfg: StrategyConfig,
    cost_model: ExecutionCostModel | None = None,
    *, marks=None,
):
    """
    Very simple bar-by-bar backtester using YAML conditions.
    - Only supports one open position at a time.
    - Signals use the preceding completed bar; entries use this bar's open.
    - ATR distances use signal-bar values, anchored to the actual entry open.
    - Protective exits are active on the entry bar.
    - Assumes the stop was hit first when stop and target occur in one candle.
    """
    raw = cfg.raw or {}
    cost_model = cost_model or ExecutionCostModel()
    entry_block = raw.get("entry", {}) or {}

    long_conds = entry_block.get("long", []) or []
    short_conds = entry_block.get("short", []) or []

    risk_cfg = raw.get("risk", {}) or {}
    capital = float(risk_cfg.get("capital", 10000.0))
    if not np.isfinite(capital) or capital <= 0:
        raise ValueError("risk.capital must be a positive number.")

    position: Position | None = None
    trades: List[Dict] = []
    current_equity = capital
    marked_equity = [capital]

    if not isinstance(df.index, pd.DatetimeIndex) or not df.index.is_monotonic_increasing or df.index.has_duplicates:
        raise ValueError("Backtest requires unique chronological timestamps.")
    prices = df[["open", "high", "low", "close"]].to_numpy(dtype=float)
    if not np.isfinite(prices).all() or (prices <= 0).any():
        raise ValueError("OHLC prices must be finite and positive.")
    if ((df['high'] < df[['open', 'close', 'low']].max(axis=1)) |
            (df['low'] > df[['open', 'close', 'high']].min(axis=1))).any():
        raise ValueError("Invalid OHLC bar range.")

    session_setup = raw.get("session_rejection")
    if session_setup:
        if cfg.timeframe != "15m":
            raise ValueError("The prior-session rejection setup requires 15-minute bars.")
        df = rejection_features(df, float(session_setup["buffer_points"]))
        session_dates = session_index(df.index).date
        last_entry_date = None

    # Count completed signal bars, not unique setups. Repeated qualifying bars
    # are reported explicitly; rule order is contract order, not causal importance.
    diagnostics = {
        "bars_loaded": len(df), "signal_bars_with_next_open": max(0, len(df) - 1),
        "qualifying_signal_bars": 0, "blocked_open_position": 0,
        "blocked_nonpositive_equity": 0, "blocked_invalid_entry_stop": 0, "entries_executed": 0,
        "final_bar_signal_without_next_open": 0,
        "rules": [{"side": side, "rule_number": i + 1, "rule": dict(rule),
                   "passed_alone": 0, "passed_cumulatively": 0}
                  for side, rules in (("long", long_conds), ("short", short_conds))
                  for i, rule in enumerate(rules)],
    }

    if session_setup:
        diagnostics["blocked_daily_trade_limit"] = 0

    diagnostics["blocked_conflicting_signals"] = 0
    next_open_exits = {
        side: rule for side in ("long", "short")
        for rule in (raw.get("exit", {}) or {}).get(side, [])
        if rule.get("type") == "next_open_exit"
    }
    entry_index = 0
    signal_stop_sides = {
        side for side in ("long", "short")
        if any(rule.get("type") in {"signal_atr_sl", "signal_price_sl"}
               for rule in (raw.get("exit", {}) or {}).get(side, []))
    }

    def audit_signal(row, before):
        outcomes = {}
        offset = 0
        for side, rules in (("long", long_conds), ("short", short_conds)):
            cumulative = bool(rules)
            for i, rule in enumerate(rules):
                passed = _check_conditions(row, [rule], before)
                cumulative = cumulative and passed
                counter = diagnostics["rules"][offset + i]
                counter["passed_alone"] += int(passed)
                counter["passed_cumulatively"] += int(cumulative)
            offset += len(rules)
            outcomes[side] = cumulative
        if row.get("entry_conflict", False) or (outcomes["long"] and outcomes["short"]):
            return "conflict"
        return "long" if outcomes["long"] else ("short" if outcomes["short"] else None)

    policy = raw.get("execution_v2", {})
    can_enter = allowed(df.index,policy.get("session","Any"))
    blocked_through = -1
    diagnostics.update(blocked_cooldown=0, blocked_session=0, blocked_size=0)
    # Keep only closed bars in the history. Advance even on a skipped order.
    roll_end = np.zeros(len(df),dtype=bool)
    if "contract" in df:
        roll_end[:-1] = df.contract.to_numpy()[:-1] != df.contract.to_numpy()[1:]
        diagnostics["contract_rolls"] = int(roll_end.sum())
        diagnostics["signal_bars_with_next_open"] -= int(roll_end.sum())
    previous_row = row = None
    columns = tuple(df.columns)
    for row_index, values in enumerate(df.itertuples(index=False, name=None)):
        ts = df.index[row_index]
        if row_index and roll_end[row_index-1]:
            if position is not None:
                raise ValueError("Open position across NQ expiry")
            previous_row = row = None
        before_signal, previous_row, row = previous_row, row, dict(zip(columns, values))
        # Evaluate the signal at the preceding close, never using this bar's
        # close/high/low/indicators to decide or size the entry at its open.
        side = None
        missing_bar = session_setup and row_index > 0 and ts - df.index[row_index - 1] != BAR
        if missing_bar and position is not None:
            raise ValueError("Missing 15-minute candle during an open session trade.")
        if previous_row is not None:
            side = audit_signal(previous_row, before_signal)
            if side:
                diagnostics["qualifying_signal_bars"] += 1
                if side == "conflict":
                    diagnostics["blocked_conflicting_signals"] += 1
                    side = None
                elif position is not None:
                    diagnostics["blocked_open_position"] += 1
                elif current_equity <= 0:
                    diagnostics["blocked_nonpositive_equity"] += 1
                elif row_index <= blocked_through:
                    diagnostics["blocked_cooldown"] += 1
                    side = None
                elif missing_bar or not can_enter[row_index]:
                    diagnostics["blocked_session"] += 1
                    side = None
                elif session_setup and session_dates[row_index] == last_entry_date:
                    diagnostics["blocked_daily_trade_limit"] += 1
                    side = None
        if position is None and previous_row is not None and current_equity > 0:
            if side:
                entry_inputs = previous_row.copy()
                entry_inputs["signal_close"] = float(previous_row["close"])
                entry_inputs["close"] = float(row["open"])
                valid_stop = True
                if side in signal_stop_sides:
                    _, _, distance = _build_exits(entry_inputs, cfg, side)
                    valid_stop = distance is not None and np.isfinite(distance) and distance > 0
                if valid_stop:
                    position = _open_position(entry_inputs, cfg, side, ts, current_equity,
                                              cost_model, signal_time=df.index[row_index - 1])
                    if position.size < 1 and policy.get("model") == "contracts":
                        diagnostics["blocked_size"] += 1
                        position = None
                        marked_equity.append(current_equity)
                        continue
                    entry_index = row_index
                    if session_setup:
                        last_entry_date = session_dates[row_index]
                    diagnostics["entries_executed"] += 1
                else:
                    diagnostics["blocked_invalid_entry_stop"] += 1
        # close existing position?
        if position is not None:
            scheduled = next_open_exits.get(position.direction)
            exit_reason = exit_price = None
            if scheduled and row_index > entry_index:
                open_price = float(row["open"])
                due_to_sma = _check_conditions(previous_row, [scheduled["condition"]])
                due_to_time = row_index - entry_index >= scheduled["max_holding_bars"]
                if due_to_sma or due_to_time:
                    opening_bar = pd.Series({"open": open_price, "low": open_price, "high": open_price})
                    exit_reason, exit_price = _resolve_bar_exit(position, opening_bar)
                    if exit_reason is None:
                        exit_reason = "indicator_exit" if due_to_sma else "holding_limit"
                        exit_price = open_price
            if exit_reason is None:
                exit_reason, exit_price = _resolve_bar_exit(position, row)

            exit_time = ts
            if session_setup and exit_reason is None and row["session_close"]:
                exit_reason, exit_price = "session_close", float(row["close"])
                exit_time = ts + BAR

            if roll_end[row_index] and exit_reason is None:
                exit_reason, exit_price = "contract_roll", float(row["close"])
            # simple time-based fail-safe: close at last bar
            is_last_bar = ts == df.index[-1]

            if exit_reason is not None or is_last_bar:
                if exit_price is None:
                    exit_price = float(row["close"])
                if position.direction == "long":
                    pnl_per_unit = exit_price - position.entry_price
                else:
                    pnl_per_unit = position.entry_price - exit_price

                if exit_reason == "SL":
                    blocked_through = row_index + policy.get("cooldown",0)
                exit_value = (1/exit_price if policy.get("inverse") else
                              float(previous_row["quote_usd"]) if policy.get("pair") else position.point_value)
                gross_pnl = pnl_per_unit * position.size * exit_value
                trading_cost = position.size * position.trading_cost_per_unit
                pnl = gross_pnl - trading_cost
                rr = pnl / position.risk_amount
                current_equity += pnl

                trades.append(
                    {
                        **({"contract": row["contract"]} if "contract" in row else {}),
                        "signal_time": position.signal_time,
                        "entry_time": position.entry_time,
                        "exit_time": exit_time,
                        "direction": position.direction,
                        "entry_price": position.entry_price,
                        "exit_price": exit_price,
                        "size": position.size,
                        "risk_amount": position.risk_amount,
                        **({"setup_level": position.setup_level} if position.setup_level is not None else {}),
                        "initial_stop": position.sl,
                        "initial_target": position.tp,
                        "stop_distance": position.risk_per_unit,
                        "point_value": position.point_value,
                        "exit_point_value": exit_value,
                        "gross_pnl": gross_pnl,
                        "trading_cost": trading_cost,
                        "pnl": pnl,
                        "rr": rr,
                        "exit_reason": exit_reason or "time_exit",
                    }
                )
                position = None
                marked_equity.append(current_equity)

                # after closing, continue to next loop iteration to allow re-entry
                continue

        mark = current_equity
        if position is not None:
            direction = 1 if position.direction == "long" else -1
            mark_value = (1/float(row["close"]) if policy.get("inverse") else
                          float(row["quote_usd"]) if policy.get("pair") else position.point_value)
            mark += (direction * (float(row['close']) - position.entry_price) * mark_value
                     - position.trading_cost_per_unit) * position.size
        marked_equity.append(mark)

    if len(df):
        before_final = df.iloc[-2] if len(df) > 1 else None
        diagnostics["final_bar_signal_without_next_open"] = int(
            _check_conditions(df.iloc[-1], long_conds, before_final)
            or _check_conditions(df.iloc[-1], short_conds, before_final))
    blocked = sum(v for k,v in diagnostics.items() if k.startswith("blocked_"))
    if diagnostics["qualifying_signal_bars"] != blocked + len(trades):
        raise ValueError("Unreconciled signal counts")
    if marks is not None:
        marks.extend(marked_equity[1:])
    trades_df = pd.DataFrame(trades)
    if trades_df.empty:
        metrics = {
            "total_return_pct": 0.0,
            "profit_factor": 0.0,
            "win_rate_pct": 0.0,
            "max_drawdown_pct": 0.0,
            "num_trades": 0,
            "signal_diagnostics": diagnostics,
            "grade": "D",
            "execution_model": "next_open_signal_atr_stop_first_v1",
            "drawdown_basis": "bar_close_equity_including_estimated_exit_costs",
            "position_size_model": "whole_contracts_no_margin" if policy.get("model")=="contracts" else "fractional_units_no_margin_or_lot_constraints",
            "risk_sizing_applied": False,
            "costs_included": cost_model.enabled,
            "cost_model": cost_model.as_dict(),
            "total_trading_cost": 0.0,
            "oos_passed": False,
        }
        metrics["ledger_audit"] = reconcile(df, trades_df, cost_model, metrics, capital)
        weaknesses = ["No executed trades. Inspect signal diagnostics before changing the strategy."]
        suggestions = ["Check data coverage, rule pass counts and execution blockers."]
        return metrics, weaknesses, suggestions, trades_df

    # equity & metrics
    pnl = trades_df["pnl"].values
    equity = capital + np.cumsum(pnl)
    marked_equity = np.asarray(marked_equity)
    peak = np.maximum.accumulate(marked_equity)
    dd = (marked_equity - peak) / peak
    max_dd_pct = float(dd.min() * 100.0)

    gross_profit = trades_df.loc[trades_df["pnl"] > 0, "pnl"].sum()
    gross_loss = -trades_df.loc[trades_df["pnl"] < 0, "pnl"].sum()
    if gross_loss <= 0:
        pf = float("inf") if gross_profit > 0 else 0.0
    else:
        pf = float(gross_profit / gross_loss)

    total_return_pct = float((equity[-1] - capital) / capital * 100.0)
    num_trades = len(trades_df)
    win_rate_pct = float((trades_df["pnl"] > 0).mean() * 100.0)

    grade = _grade_strategy(total_return_pct, pf, win_rate_pct, num_trades)

    metrics = {
        "total_return_pct": total_return_pct,
        "profit_factor": pf,
        "win_rate_pct": win_rate_pct,
        "max_drawdown_pct": max_dd_pct,
        "num_trades": num_trades,
        "signal_diagnostics": diagnostics,
        "grade": grade,
        "execution_model": "next_open_signal_atr_stop_first_v1",
        "drawdown_basis": "bar_close_equity_including_estimated_exit_costs",
        "position_size_model": "whole_contracts_no_margin" if policy.get("model")=="contracts" else "fractional_units_no_margin_or_lot_constraints",
        "risk_sizing_applied": True,
        "costs_included": cost_model.enabled,
        "cost_model": cost_model.as_dict(),
        "total_trading_cost": float(trades_df["trading_cost"].sum()),
        "oos_passed": False,
    }

    metrics["ledger_audit"] = reconcile(df, trades_df, cost_model, metrics, capital)
    weaknesses: List[str] = []
    suggestions: List[str] = []

    if num_trades < 20:
        weaknesses.append("Too few trades to determine stability (sample < 20).")
        suggestions.append("Test on more history or trade more frequently.")
    if pf < 1.10:
        weaknesses.append("No demonstrated baseline edge (profit factor < 1.10 under selected costs).")
        suggestions.append("Test one entry or exit hypothesis at a time on development data; preserve unseen validation data.")
    if win_rate_pct < 45 and pf < 1.10:
        weaknesses.append("Low win rate is not being offset by sufficient winner size.")
        suggestions.append("Test entry selectivity separately from stop and target changes.")
    if max_dd_pct < -20:
        weaknesses.append("Max drawdown deeper than -20%.")
        suggestions.append("Reduce risk per trade or add volatility filters.")

    return metrics, weaknesses, suggestions, trades_df
