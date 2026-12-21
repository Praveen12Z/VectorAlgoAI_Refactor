"""Price context for closed trades. Never simulate a replacement trade."""

import pandas as pd

from api.price_action import EVENTS, ZONES
from core.backtester_adapter import _check_conditions, _get_val
from core.session_rejection import rejection_features


def explain(rule, row, before):
    left, right = rule["left"], rule["right"]

    def show(x):
        try:
            return f"{float(x):g}"
        except ValueError:
            return f"{str(x).replace('_', ' ').upper()} ({_get_val(row, x):,.8g})"

    if rule.get("type") == "cross_above":
        return f"{show(left)} crossed above {show(right)}. Previous bar: {_get_val(before, left):,.8g} ≤ {_get_val(before, right):,.8g}."
    op = {
        ">": "was above",
        "<": "was below",
        ">=": "was at least",
        "<=": "was at most",
        "==": "equaled",
    }[rule.get("op", "==")]
    return f"{show(left)} {op} {show(right)}."


def snapshot(df, cfg, fills):
    setup = cfg.raw.get("session_rejection")
    if setup:
        df = rejection_features(df, float(setup["buffer_points"]))
    bars = [
        [ts.isoformat(), *map(float, values)]
        for ts, values in zip(df.index, df[["open", "high", "low", "close"]].values)
    ]

    def match(t):
        try:
            s = int(df.index.get_loc(pd.Timestamp(t["signal_time"])))
            i = int(df.index.get_loc(pd.Timestamp(t["entry_time"])))
            exit_bar = pd.Timestamp(t["exit_time"])
            if t.get("exit_reason") == "session_close":
                exit_bar -= pd.Timedelta(minutes=15)
            j = int(df.index.get_loc(exit_bar))
            # Target gaps are capped at the limit for conservative accounting.
            capped = (t.get("exit_reason") == "TP" and t.get("initial_target") == t["exit_price"]
                      and (bars[j][1] > t["exit_price"] if t["direction"] == "long"
                           else bars[j][1] < t["exit_price"]))
            if (
                s + 1 != i
                or j < i
                or abs(bars[i][1] - t["entry_price"]) > 1e-7
                or (not capped and not bars[j][3] - 1e-7 <= t["exit_price"] <= bars[j][2] + 1e-7)
            ):
                return None
            rules = cfg.raw["entry"][t["direction"]]
            row, before = df.iloc[s], df.iloc[s - 1] if s else None
            if _check_conditions(row, rules, before):
                details = []
                bands = []
                if cfg.raw.get("flex_v1", {}).get("price_action_v1"):
                    details = ["Confirmed · " + e for e in EVENTS if row[e] == 1]
                    for z in ZONES:
                        if pd.notna(row[z+" low"]):
                            bands.append([z,float(row[z+" low"]),float(row[z+" high"])])
                            details.append(f"{z.title()} · {row[z+' low']:.8g} to {row[z+' high']:.8g}")
                return {
                    "capped_target_gap": capped,
                    "zones": bands,
                    "entry": i,
                    "exit": j,
                    "why": details + (
                        [r["statement"] for r in cfg.raw["strategy_contract"]["rules"]
                         if r["domain"] == "entry" and r["statement"].lower().startswith(t["direction"] + " ")]
                        if "flex_v1" in cfg.raw else [explain(r, row, before) for r in rules]
                    ),
                }
        except (KeyError, ValueError, TypeError, IndexError):
            return None

    return {"bars": bars, "trades": [match(t) for t in fills]}
