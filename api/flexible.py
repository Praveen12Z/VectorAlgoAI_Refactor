"""Bounded rule language. No dynamic evaluation or external calls."""

import re
import operator
import pandas as pd
import numpy as np
from api.price_action import TERMS, EVENTS, analyze
from core.indicators import wilder_atr, wilder_rsi
from core.strategy_contract import attach_strategy_contract, rules_fingerprint

OPS = {
    ">": operator.gt,
    "<": operator.lt,
    ">=": operator.ge,
    "<=": operator.le,
    "==": operator.eq,
}
ALIASES = {"above": ">", "below": "<", "crosses above": "up", "crosses below": "down"}
NUMBER = r"[+-]?(?:\d{1,10}(?:\.\d{1,8})?|\.\d{1,8})"
SIDES = ("long", "short")


def operand(raw):
    token = raw.strip()
    if token in TERMS:
        return token
    if re.fullmatch(NUMBER, token):
        return float(token)
    if token in (
        "open",
        "high",
        "low",
        "close",
        "volume",
        "macd",
        "signal",
        "prevhigh",
        "prevlow",
        "prevclose",
    ):
        return token
    m = re.fullmatch(
        r"(ema|sma|rsi|atr|highest|lowest|upper|lower|volsma|roc|stoch)\s*(?:\((\d{1,3})\)|(\d{1,3}))",
        token,
    )
    if m and 2 <= (n := int(m[2] or m[3])) <= 500:
        return m[1] + str(n)
    raise ValueError(
        f"Unknown input '{token[:45]}'. Use a price, number or listed indicator (period 2–500)."
    )


def conditions(expr):
    if len(re.split(r"\b(?:and|or)\b", expr)) > 8:
        raise ValueError("Use up to eight comparisons per line.")
    groups = []
    for group in re.split(r"\bor\b", expr):
        terms = []
        for term in re.split(r"\band\b", group):
            if term.strip() in EVENTS:
                terms.append([term.strip(), "==", 1.0])
                continue
            parts = re.split(
                r"(>=|<=|==|>|<|\bcrosses above\b|\bcrosses below\b|\babove\b|\bbelow\b)",
                term,
            )
            if len(parts) != 3:
                raise ValueError(
                    "Expected a comparison such as close crosses above EMA20. Check: "
                    + term[:60]
                )
            left, op, right = parts
            a, b = operand(left), operand(right)
            if isinstance(a, float) and isinstance(b, float):
                raise ValueError("A comparison needs a price or indicator.")
            terms.append([a, ALIASES.get(op, op), b])
        groups.append(terms)
    return groups


def compile_rules(text, market, timeframe, zones="strict"):
    fields = {}
    for raw in re.split(r"[;\n]", text):
        if not raw.strip():
            continue
        key, sep, value = " ".join(raw.lower().split()).partition(":")
        key = key.strip()
        if (
            not sep
            or key
            not in (
                "long",
                "short",
                "exit",
                "exit long",
                "exit short",
                "stop",
                "target",
                "risk",
                "account",
                "hold",
            )
            or key in fields
        ):
            raise ValueError("Unknown or repeated rule: " + raw[:60])
        fields[key] = value.strip()
    sides = [s for s in SIDES if s in fields]
    if not sides:
        raise ValueError("Add Long: or Short: followed by a condition.")
    if any(
        "exit " + s in fields and (s not in sides or "exit" in fields) for s in SIDES
    ):
        raise ValueError(
            "Match each exit to its entry side. Use either Exit or separate side exits."
        )

    def number(key, unit, limit):
        raw = fields.get(key, "")
        if key == "risk":
            raw = raw.replace(",", ".")
        m = re.fullmatch("(" + NUMBER + r")\s*" + unit, raw)
        if not m or not 0 < float(m[1]) <= limit:
            raise ValueError(f"Enter {key} as a positive value up to {limit}{unit}.")
        return float(m[1])

    risk = dict(
        capital=number("account", "", 1e9), risk_per_trade_pct=number("risk", "%", 100)
    )
    target = number("target", "r", 100)
    stop = re.fullmatch(
        "(" + NUMBER + r")\s*(?:x\s*)?(atr\d{1,3}|points?)", fields.get("stop", "")
    )
    if not stop or not 0 < float(stop[1]) <= 1e6:
        raise ValueError("Specify Stop: 1.5 ATR14 or Stop: 10 points (price units).")
    basis = "unit" if stop[2].startswith("point") else operand(stop[2])
    if "hold" in fields and not re.fullmatch(
        r"[1-9]\d{0,3}(?: bars?)?", fields["hold"]
    ):
        raise ValueError("Hold must be 1–9999 bars.")
    hold = int(fields.get("hold", "100000000").split()[0])
    entry, exits = ({s: [] for s in SIDES} for _ in range(2))
    spec = {"version": 1, "basis": basis}
    for side in sides:
        spec[side] = conditions(fields[side])
        entry[side] = [dict(left="trigger_" + side, op="==", right=1)]
        exits[side] = [
            dict(type="atr_sl", atr_col="stop_basis", multiple=float(stop[1])),
            dict(type="fill_rr_tp", multiple=target),
        ]
        expr = fields.get("exit " + side, fields.get("exit"))
        if expr is not None or "hold" in fields:
            spec["exit_" + side] = conditions(expr) if expr is not None else []
            exits[side].append(
                dict(
                    type="next_open_exit",
                    max_holding_bars=hold,
                    condition=dict(left="exit_" + side, op="==", right=1),
                )
            )
    used = sorted({t for k in (*SIDES, "exit_long", "exit_short") for group in spec.get(k, []) for a, _, b in group for t in (a,b) if t in TERMS})
    if used:
        spec["price_action_v1"] = used
    d = dict(
        name="Custom rules",
        market=market,
        timeframe=timeframe,
        entry=entry,
        exit=exits,
        indicators=[],
        risk=risk,
        flex_v1=spec,
    )
    d = attach_strategy_contract(
        d,
        dict(risk=risk, source_text=text, direction=" & ".join(sides)),
        market,
        timeframe,
    )
    c = d["strategy_contract"]
    statements = [
        (k.title() + " · " + v, "entry" if k in sides else "exit")
        for k, v in fields.items()
        if k not in ("risk", "account")
    ]
    if used and zones in ("standard", "early"):
        spec_note = "Standard · Three-bar base ≤ 1.25 ATR, breakout ≥ 1 ATR. Up to three active supply/demand zones per side for 50 bars. First touch consumes a zone. Rejection takes priority, then touch, then newest. Support/resistance use the latest confirmed pivot."
        if zones == "early":
            spec_note = spec_note.replace("Standard", "Early").replace("≥ 1 ATR", "≥ 0.5 ATR")
        statements.append((spec_note, "execution"))
    elif used:
        statements.append(("Price action v1 · Signals at candle close. Zone levels start on the bar after confirmation. Latest zone per type. Supply/demand expire after first touch or 20 bars, support/resistance after a close through or 50 bars.", "execution"))
    statements.append(
        (
            "AND before OR. Signal on completed bar, fill at next open. One position. Skip conflicting entries. Stop before target on ambiguous bars. Close at sample end.",
            "execution",
        )
    )
    for i, (statement, domain) in enumerate(statements, 2):
        c["rules"].append(
            dict(
                rule_id=f"R-{i:03d}",
                domain=domain,
                component=(
                    ("fixed_price_stop" if basis == "unit" else "atr_stop")
                    if statement.startswith("Stop ·")
                    else "flex_v1"
                ),
                statement=statement,
                parameters={},
                status="executable",
                material=True,
                executor="flex_v1",
                reason="Validated rule grammar",
            )
        )
    c["coverage"].update(total_rules=len(c["rules"]), executable=len(c["rules"]))
    c["rules_fingerprint"] = rules_fingerprint(c["rules"])
    return d


def features(df, cfg, trace=None):
    spec = cfg.raw.get("flex_v1")
    if not spec:
        return df
    df = df.copy()
    used = spec.get("price_action_v1", [])
    if used:
        pa = analyze(df, cfg.raw.get("execution_v2",{}).get("zones","strict"))
        df = pd.concat([df, pa], axis=1)
    close = df.close
    cache = {"unit": pd.Series(1.0, index=df.index)}

    for key in used:
        cache[key] = df[key]

    def series(t):
        if isinstance(t, float):
            return pd.Series(t, index=df.index)
        if t in cache:
            return cache[t]
        if t.startswith("prev"):
            x = df[t[4:]].shift()
        elif t in ("macd", "signal"):
            x = (
                close.ewm(span=12, adjust=False, min_periods=12).mean()
                - close.ewm(span=26, adjust=False, min_periods=26).mean()
            )
            if t == "signal":
                x = x.ewm(span=9, adjust=False, min_periods=9).mean()
        elif t in ("open", "high", "low", "close", "volume"):
            x = df[t]
        else:
            m = re.fullmatch(r"([a-z]+)(\d+)", t)
            name, n = m[1], int(m[2])
            if name == "ema":
                x = close.ewm(span=n, adjust=False, min_periods=n).mean()
            elif name == "sma":
                x = close.rolling(n).mean()
            elif name == "volsma":
                x = df.volume.rolling(n).mean()
            elif name == "roc":
                x = (close / close.shift(n) - 1) * 100
            elif name == "highest":
                x = df.high.shift().rolling(n).max()
            elif name == "lowest":
                x = df.low.shift().rolling(n).min()
            elif name == "stoch":
                low = df.low.rolling(n).min()
                x = (
                    100
                    * (close - low)
                    / (df.high.rolling(n).max() - low).replace(0, np.nan)
                )
            elif name in ("upper", "lower"):
                x = close.rolling(n).mean() + (
                    2 if name == "upper" else -2
                ) * close.rolling(n).std(ddof=0)
            else:
                fn = {"rsi": wilder_rsi, "atr": wilder_atr}[name]
                x = fn(df, t, {"length": n})[t]
        if (
            not np.isfinite(x).any()
            or (t in ("volume",) or t.startswith("volsma"))
            and not (x > 0).any()
        ):
            raise ValueError("Insufficient data for " + t)
        cache[t] = x
        return x

    def mask(groups, side=None):
        result = pd.Series(False, index=df.index)
        for number, group in enumerate(groups, 1):
            matches = pd.Series(True, index=df.index)
            for a, op, b in group:
                x, y = series(a), series(b)
                if op == "up":
                    ok = (x > y) & (x.shift() <= y.shift())
                elif op == "down":
                    ok = (x < y) & (x.shift() >= y.shift())
                else:
                    ok = OPS[op](x, y)
                passed = ok & np.isfinite(x) & np.isfinite(y)
                matches &= passed
                if trace is not None and side:
                    op_name = {"up": "crosses above", "down": "crosses below"}.get(op, op)
                    trace.append((f"{side.title()} branch {number} · {a} {op_name} {b}",
                                  passed, matches.copy()))
            result |= matches
        return result

    df["stop_basis"] = series(spec["basis"])
    for side in SIDES:
        df["trigger_" + side] = (mask(spec.get(side, []), side) & (df.stop_basis > 0)).astype(
            int
        )
        df["exit_" + side] = mask(spec.get("exit_" + side, [])).astype(int)
    conflict = (df.trigger_long + df.trigger_short) > 1
    df["entry_conflict"] = conflict
    df.loc[conflict, ["trigger_long", "trigger_short"]] = 0
    return df
