"""Compile the reviewed interpretation without replacing extracted parameters."""

from decimal import Decimal

import yaml

from core.strategy_contract import attach_strategy_contract, build_strategy_contract


def _component(components: list[dict], name: str) -> dict | None:
    return next((item for item in components if item.get("component") == name), None)


def compile_schema_to_yaml(schema: dict, market="XAUUSD", timeframe="1h") -> str:
    market = schema.get("market", market)
    timeframe = schema.get("timeframe", timeframe)
    components = schema.get("components", [])
    contract = build_strategy_contract(schema, market, timeframe)
    executable_components = {
        rule["component"]
        for rule in contract["rules"]
        if rule["status"] == "executable"
    }
    indicators: list[dict] = []
    entry_long: list[dict] = []
    exit_long: list[dict] = []

    for name in ("channel_breakout", "bollinger_squeeze"):
        if name in executable_components:
            params = _component(components, name)["params"]
            indicators.append({"name": name, "type": name, "period": params["period"]})
            entry_long.append({"left": name, "op": "==", "right": 1})

    for name in ("resistance_retest", "demand_zone_retest"):
        if name in executable_components:
            indicators.extend([
                {"name": "wilder_atr", "type": "wilder_atr", "period": 14},
                {"name": name, "type": name, "period": 14},
            ])
            entry_long.append({"left": name, "op": "==", "right": 1})
    if "structural_stop" in executable_components:
        params = _component(components, "structural_stop")["params"]
        exit_long.extend([
            {"type": "signal_price_sl", "column": "structural_stop"},
            {"type": "fill_rr_tp", "multiple": params["target_r"]},
        ])

    if "rsi_pullback" in executable_components:
        params = _component(components, "rsi_pullback")["params"]
        indicators.extend([
            {"name": "trend_sma", "type": "sma", "period": params["trend_sma"]},
            {"name": "pullback_rsi", "type": "wilder_rsi", "period": params["rsi_period"]},
        ])
        entry_long.extend([
            {"left": "close", "op": ">", "right": "trend_sma"},
            {"left": "pullback_rsi", "op": "<", "right": params["threshold"]},
        ])
    if "next_open_exit" in executable_components:
        params = _component(components, "next_open_exit")["params"]
        indicators.append({"name": "exit_sma", "type": "sma", "period": params["exit_sma"]})
        exit_long.append({"type": "next_open_exit", "max_holding_bars": params["max_holding_bars"],
                          "condition": {"left": "close", "op": ">", "right": "exit_sma"}})

    ema = _component(components, "ema_trend")
    ema_periods: list[int] = []
    if ema and "ema_trend" in executable_components:
        ema_periods = sorted({int(p) for p in ema.get("params", {}).get("periods", [])})
        for period in ema_periods:
            indicators.append({"name": f"ema{period}", "type": "ema", "period": period, "source": "close"})
        for fast, slow in zip(ema_periods, ema_periods[1:]):
            entry_long.append({"left": f"ema{fast}", "op": ema["params"].get("op", ">"), "right": f"ema{slow}"})

    cross = _component(components, "ema_cross_entry")
    if cross and "ema_cross_entry" in executable_components:
        fast = int(cross["params"]["fast"])
        slow = int(cross["params"]["slow"])
        for period in (fast, slow):
            if not any(item["name"] == f"ema{period}" for item in indicators):
                indicators.append({"name": f"ema{period}", "type": "ema", "period": period, "source": "close"})
        entry_long.append({"type": "cross_above", "left": f"ema{fast}", "right": f"ema{slow}"})

    if "pullback_entry" in executable_components and ema_periods:
        entry_long.append({"left": "close", "op": "<", "right": f"ema{ema_periods[0]}"})

    reclaim = _component(components, "ema_reclaim_entry")
    if reclaim and "ema_reclaim_entry" in executable_components:
        period = int(reclaim.get("params", {})["period"])
        ema_name = f"ema{period}"
        if not any(item["name"] == ema_name for item in indicators):
            indicators.append({"name": ema_name, "type": "ema", "period": period, "source": "close"})
        entry_long.append({"type": "cross_above", "left": "close", "right": ema_name})

    rsi = _component(components, "rsi_filter")
    if rsi and "rsi_filter" in executable_components:
        params = rsi.get("params", {})
        period = int(params["period"])
        name = f"rsi{period}"
        indicators.append({"name": name, "type": "rsi", "period": period, "source": "close"})
        entry_long.append({"left": name, "op": params["op"], "right": params["threshold"]})

    atr_sources = [c for c in components if c.get("component") in {"atr_filter", "atr_relative_filter", "atr_stop"}]
    if atr_sources:
        period = int(atr_sources[0].get("params", {}).get("period", 14))
        indicators.append({"name": f"atr{period}", "type": "atr", "period": period})

    relative_atr = _component(components, "atr_relative_filter")
    if relative_atr and "atr_relative_filter" in executable_components:
        params = relative_atr.get("params", {})
        period = int(params["period"])
        average_period = int(params["average_period"])
        atr_name = f"atr{period}"
        average_name = f"{atr_name}_ma{average_period}"
        if not any(item["name"] == atr_name for item in indicators):
            indicators.append({"name": atr_name, "type": "atr", "period": period})
        indicators.append({"name": average_name, "type": "sma", "period": average_period, "source": atr_name})
        entry_long.append({"left": atr_name, "op": params["op"], "right": average_name})

    stop = _component(components, "atr_stop")
    target = _component(components, "rr_target")
    atr_target = _component(components, "atr_target")
    if stop and "atr_stop" in executable_components:
        params = stop.get("params", {})
        period = int(params["period"])
        multiple = float(params["multiple"])
        atr_name = f"atr{period}"
        if not any(item["name"] == atr_name for item in indicators):
            indicators.append({"name": atr_name, "type": "atr", "period": period})
        if params.get("anchor") == "signal_close":
            indicators.append({"name": "wilder_atr", "type": "wilder_atr", "period": period})
            exit_long.append({"type": "signal_atr_sl", "atr_col": "wilder_atr", "multiple": multiple})
        else:
            exit_long.append({"type": "atr_sl", "atr_col": atr_name, "multiple": multiple})
        if atr_target and "atr_target" in executable_components:
            target_params = atr_target["params"]
            target_atr = f"atr{int(target_params['period'])}"
            if not any(item["name"] == target_atr for item in indicators):
                indicators.append({"name": target_atr, "type": "atr", "period": int(target_params["period"])})
            exit_long.append({"type": "atr_tp", "atr_col": target_atr, "multiple": float(target_params["multiple"])})
        elif target and "rr_target" in executable_components:
            rr = float(target.get("params", {})["rr"])
            if params.get("anchor") == "signal_close":
                exit_long.append({"type": "fill_rr_tp", "multiple": rr})
            else:
                exit_long.append({"type": "atr_tp", "atr_col": atr_name, "multiple": float(Decimal(str(multiple)) * Decimal(str(rr)))})

    risk = schema.get("risk", {})
    strategy = {
        "name": "AI Generated Universal Strategy",
        "market": market,
        "timeframe": timeframe,
        "indicators": indicators,
        "entry": {"long": entry_long, "short": []},
        "exit": {"long": exit_long, "short": []},
        "risk": {
            "capital": float(risk.get("capital", 10000)),
            "risk_per_trade_pct": float(risk.get("risk_per_trade_pct", 1.0)),
        },
        "interpretation": {
            "assumptions": schema.get("assumptions", []),
            "source_text": schema.get("source_text", ""),
        },
    }
    if schema.get("direction") == "short":
        strategy["indicators"] = []
        strategy["entry"]["long"] = []
        strategy["exit"]["long"] = []
        if {"prior_session_high_rejection", "signal_high_stop", "rr_target", "session_close_exit"} <= executable_components:
            buffer_points = _component(components, "signal_high_stop")["params"]["buffer_points"]
            rr = _component(components, "rr_target")["params"]["rr"]
            strategy["session_rejection"] = {"buffer_points": buffer_points}
            strategy["entry"]["short"] = [{"left": "prior_session_rejection", "op": "==", "right": 1}]
            strategy["exit"]["short"] = [
                {"type": "signal_price_sl", "column": "rejection_stop"},
                {"type": "fill_rr_tp", "multiple": rr},
                {"type": "session_close"},
            ]
    strategy = attach_strategy_contract(strategy, schema, market, timeframe)
    return yaml.safe_dump(strategy, sort_keys=False)
