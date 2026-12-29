"""Price action v1. All events are dated at confirmation, never at the pivot."""

import numpy as np
import pandas as pd
from core.indicators import wilder_atr

ZONES = ("demand", "supply", "support", "resistance")
PATTERNS = (
    "bullish engulfing",
    "bearish engulfing",
    "hammer",
    "shooting star",
    "doji",
    "inside bar",
    "outside bar",
    "bullish pin",
    "bearish pin",
    "morning star",
    "evening star",
    "three bullish bars",
    "three bearish bars",
)
STRUCTURE = (
    "break up",
    "break down",
    "sweep high",
    "sweep low",
    "higher high",
    "higher low",
    "lower high",
    "lower low",
)
EVENTS = (
    PATTERNS
    + STRUCTURE
    + tuple(z + " " + e for z in ZONES for e in ("formed", "touch", "rejection"))
)
LEVELS = tuple(z + " " + e for z in ZONES for e in ("low", "high"))
TERMS = set(EVENTS + LEVELS)


def analyze(df, mode="strict"):
    standard = mode in ("standard", "early")
    breakout = {"early": .5, "standard": 1, "strict": 1.5}[mode]
    o, h, l, c = (df[k].astype(float) for k in ("open", "high", "low", "close"))
    if (
        not np.isfinite(np.array([o, h, l, c])).all()
        or (h < np.maximum(o, c)).any()
        or (l > np.minimum(o, c)).any()
        or not df.index.is_monotonic_increasing
        or df.index.has_duplicates
    ):
        raise ValueError("Invalid price history")
    body = (c - o).abs()
    span = h - l
    top = h - np.maximum(o, c)
    bottom = np.minimum(o, c) - l
    up = c > o
    down = c < o
    large = body > span * 0.55
    small = (body <= span * 0.3) & (span > 0)
    mid = (o.shift(2) + c.shift(2)) / 2
    candles = [
        up & down.shift() & (o <= c.shift()) & (c >= o.shift()),
        down & up.shift() & (o >= c.shift()) & (c <= o.shift()),
        (body > span * 0.1)
        & (bottom >= 2 * body)
        & (top <= span * 0.1)
        & (c.shift() < c.shift(4)),
        (body > span * 0.1)
        & (top >= 2 * body)
        & (bottom <= span * 0.1)
        & (c.shift() > c.shift(4)),
        (body <= span * 0.1) & (span > 0),
        (h < h.shift()) & (l > l.shift()),
        (h > h.shift()) & (l < l.shift()),
        up & (bottom >= span * 0.6) & (top <= span * 0.15),
        down & (top >= span * 0.6) & (bottom <= span * 0.15),
        (down & large).shift(2)
        & small.shift()
        & up
        & (c > mid)
        & (np.maximum(c, o).shift() < mid),
        (up & large).shift(2)
        & small.shift()
        & down
        & (c < mid)
        & (np.minimum(c, o).shift() > mid),
        up & up.shift() & up.shift(2) & (c > c.shift()) & (c.shift() > c.shift(2)),
        down
        & down.shift()
        & down.shift(2)
        & (c < c.shift())
        & (c.shift() < c.shift(2)),
    ]
    out = {k: v.astype(int).to_numpy() for k, v in zip(PATTERNS, candles)}
    n = len(df)
    out.update({k: np.zeros(n, dtype=int) for k in EVENTS if k not in out})
    out.update({k: np.full(n, np.nan) for k in LEVELS})
    atr = wilder_atr(
        df[["high", "low", "close"]].copy(), "a", {"length": 14}
    ).a.to_numpy()
    h, l, c = h.to_numpy(), l.to_numpy(), c.to_numpy()
    out["_zone_ready"] = np.zeros(n, dtype=int)
    out["_zone_base"] = np.zeros(n, dtype=int)
    active = {}
    previous = {}
    for i in range(n):
        # Select one consistent range for each side. Rejection beats touch,
        # then newest wins. All touched supply/demand zones are consumed.
        best = {}
        for key, (born, lo, hi) in list(active.items()):
            z = key[0]
            floor = z in ("support", "demand")
            fresh = z in ("demand", "supply")
            if i - born > (20 if fresh and not standard else 50):
                del active[key]
                continue
            touched = l[i] <= hi and h[i] >= lo
            broken = c[i] < lo if floor else c[i] > hi
            rejection = touched and (c[i] > hi if floor else c[i] < lo)
            rank = (rejection, touched, born)
            if z not in best or rank > best[z]:
                best[z] = rank
                out[z + " low"][i] = lo
                out[z + " high"][i] = hi
            if touched:
                out[z + " touch"][i] = 1
                if c[i] > hi if floor else c[i] < lo:
                    out[z + " rejection"][i] = 1
            if not fresh:
                if broken:
                    out["break down" if floor else "break up"][i] = 1
                elif (l[i] < lo and c[i] > hi) if floor else (h[i] > hi and c[i] < lo):
                    out["sweep low" if floor else "sweep high"][i] = 1
            if broken or (fresh and touched):
                del active[key]
        if i < 14 or not atr[i - 1] > 0:
            continue
        out["_zone_ready"][i] = 1
        a = atr[i - 1]
        base_low, base_high = min(l[i - 3 : i]), max(h[i - 3 : i])
        new = {}
        if base_high - base_low <= (1.25 if standard else 1) * a:
            out["_zone_base"][i] = 1
            if c[i] >= base_high + breakout * a:
                new["demand"] = (base_low, base_high)
            if c[i] <= base_low - breakout * a:
                new["supply"] = (base_low, base_high)
        for z, values, label in (("support", l, "low"), ("resistance", h, "high")):
            pivot = values[i - 2]
            others = (values[i - 4], values[i - 3], values[i - 1], values[i])
            if pivot < min(others) if z == "support" else pivot > max(others):
                if z in previous and previous[z] != pivot:
                    out[("higher " if pivot > previous[z] else "lower ") + label][i] = 1
                previous[z] = pivot
                new[z] = (
                    (pivot, pivot + 0.25 * a)
                    if z == "support"
                    else (pivot - 0.25 * a, pivot)
                )
        for z, (lo, hi) in new.items():
            cap = 3 if standard and z in ("demand","supply") else 1
            same = [key for key in active if key[0] == z]
            if len(same) >= cap:
                del active[same[0]]
            active[(z,i)] = (i, lo, hi)
            out[z + " formed"][i] = 1
    return pd.DataFrame(out, index=df.index)


def scan(frame, mode="strict"):
    # Exclude the potentially incomplete provider candle.
    df = frame.iloc[:-1]
    if len(df) < 20:
        raise ValueError("Not enough candles")
    signals = analyze(df, mode).tail(100)
    rows = []
    for ts, r in signals.iterrows():
        rows.append(
            dict(
                time=ts.isoformat(),
                ohlc=[float(df.at[ts, k]) for k in ("open", "high", "low", "close")],
                events=[e for e in EVENTS if r[e]],
                zones={
                    z: [r[z + " low"], r[z + " high"]]
                    for z in ZONES
                    if np.isfinite(r[z + " low"])
                },
            )
        )
    # Include the unseen part of the first displayed UTC day, through bar one only.
    start = signals.index[0]
    midnight = (start.tz_convert("UTC") if start.tzinfo else start).normalize()
    prior = df.loc[midnight:start]
    warmup = df.loc[df.index < start].tail(20)
    if len(warmup):
        rows[0]["baseline"] = [(warmup.high - warmup.low).tolist(),float(warmup.close.iloc[-1])]
    rows[0]["daySeed"] = [float(prior.high.max()), float(prior.low.min())]
    return rows


def candle_quality(df):
    """Descriptive alerts only. Never change prices or feed future ranges into a signal."""
    span = df.high - df.low
    typical = span.shift().rolling(20).median()
    large = (typical > 0) & (span > 6 * typical)
    gap = (typical > 0) & ((df.open - df.close.shift()).abs() > 6 * typical)
    flat = span == 0
    flags = df.index[flat | large | gap]
    return dict(method="range-median-20x6-v1", checked=len(df), flagged=len(flags),
                flat=int(flat.sum()), large_range=int(large.sum()), gap=int(gap.sum()),
                latest=[t.isoformat() for t in flags[-10:]])
