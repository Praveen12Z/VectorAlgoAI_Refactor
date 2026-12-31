"""Conservative plain-English strategy interpretation.

Fallbacks are recorded as assumptions so the UI can require explicit approval.
"""

from __future__ import annotations

import re

from core.market_catalog import SYMBOLS
from core.session_rejection import build_rejection_schema
from core.universal_schema import UniversalStrategy


class UnsupportedInstruction(ValueError):
    """Actionable feedback suitable for the strategy review form."""


def _assume(items: list[dict], field: str, value, reason: str) -> None:
    items.append({"field": field, "value": value, "reason": reason})


def _extract_research_capital(text: str) -> float | None:
    """Extract account capital whether the amount appears before or after its label."""
    amount = r"([\d][\d,]*(?:\.\d+)?)"
    patterns = (
        rf"(?:capital|account(?:\s+size)?)[^\d€$£]{{0,20}}[€$£]?\s*{amount}",
        rf"[€$£]?\s*{amount}\s*(?:[€$£]\s*)?(?:trading\s+|research\s+)?(?:account|capital)\b",
    )
    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            return float(match.group(1).replace(",", ""))
    return None


def build_strategy_from_text(text: str) -> dict:
    retest_models = {
        "VA-006: Resistance break and first retest": (
            "resistance_retest", {"pivot_wing": 2, "pivot_max_age": 50, "retest_bars": 10,
                                 "atr_period": 14, "atr_tolerance": 0.25},
        ),
        "VA-008: Fresh demand-zone first retest": (
            "demand_zone_retest", {"base_bars": 3, "departure_atr": 1.5, "retest_bars": 20,
                                  "atr_period": 14, "stop_buffer_atr": 0.25},
        ),
    }
    if text.strip() in retest_models:
        component, params = retest_models[text.strip()]
        return {
            "source_text": text.strip(),
            "risk": {"capital": 25000, "risk_per_trade_pct": 0.5},
            "components": [
                {"category": "entry", "component": component, "params": params},
                {"category": "risk", "component": "structural_stop",
                 "params": {"buffer_atr": 0.25, "target_r": 2}},
            ],
        }
    catalog_models = {
        "VA-002: 20-bar channel breakout": ("channel_breakout", {"period": 20}, 2.0, 3.0),
        "VA-004: Bollinger squeeze breakout": ("bollinger_squeeze", {
            "period": 20, "stddev": 2, "width_lookback": 120, "quantile": 0.20,
        }, 1.5, 2.0),
    }
    if text.strip() == "VA-003: RSI2 pullback in a long-term uptrend":
        return {
            "source_text": text.strip(),
            "risk": {"capital": 25000, "risk_per_trade_pct": 0.5},
            "assumptions": [{"field": "RSI smoothing", "value": "Wilder",
                             "reason": "The catalog specifies RSI2 without a smoothing convention."}],
            "components": [
                {"category": "entry", "component": "rsi_pullback",
                 "params": {"trend_sma": 200, "rsi_period": 2, "threshold": 10}},
                {"category": "exit", "component": "next_open_exit",
                 "params": {"exit_sma": 5, "max_holding_bars": 10}},
                {"category": "risk", "component": "atr_stop", "params": {
                    "period": 14, "multiple": 2.0, "smoothing": "wilder", "anchor": "signal_close",
                }},
            ],
        }
    if text.strip() in catalog_models:
        component, params, stop, target = catalog_models[text.strip()]
        return {
            "source_text": text.strip(),
            "risk": {"capital": 25000, "risk_per_trade_pct": 0.5},
            "components": [
                {"category": "entry", "component": component, "params": params},
                {"category": "risk", "component": "atr_stop", "params": {
                    "period": 14, "multiple": stop, "smoothing": "wilder", "anchor": "signal_close",
                }},
                {"category": "risk", "component": "rr_target", "params": {"rr": target}},
            ],
        }
    rejection = build_rejection_schema(text)
    if rejection is not None:
        return rejection

    schema = UniversalStrategy()
    txt = text.lower().replace("stop-loss", "stop loss").replace("take-profit", "target")
    assumptions: list[dict] = []

    # Do not let a leading decimal turn .5 ATR or .5R into five.
    txt = re.sub(r"(?<![\d.,])([.,])(\d+)(?=\s*(?:[x×]\s*)?(?:atr\d*|r)\b)", r"0.\2", txt)
    txt = re.sub(r"(\d),(\d+)(?=\s*(?:[x×]\s*)?(?:atr\d*|r)\b)", r"\1.\2", txt)
    timing = (
        r"\b(?:trail(?:ing)?|weekdays?|weekends?|(?:mon|tues|wednes|thurs|fri|satur|sun)days?"
        r"|utc|gmt|cet|est|edt|[ap]m|time[- ]?stop|breakeven|break even"
        r"|(?:close|exit|hold)\s+(?:the\s+(?:trade|position)\s+)?(?:after|within|at|before|for)"
        r"|(?:after|before|within|hold)\s+\d+\s*(?:bars?|candles?|minutes?|hours?))\b"
        r"|\b\d{1,2}:\d{2}\b"
    )
    if re.search(timing, txt):
        raise UnsupportedInstruction(
            "Unsupported timing or trailing rule. For a fixed bar limit, use Hold: 5 in explicit rules.")
    if re.search(r"\b(?:cross(?:es|ed)?|closes?|closed)\s+(?:back\s+)?(?:under|below)\s+ema", txt):
        raise UnsupportedInstruction("Use explicit Long: or Short: rules for a downward cross.")
    short_requested = bool(re.search(r"\b(?:short(?:ing)?|sell)\b", txt))
    if short_requested:
        schema.add_component("entry", "unresolved_short_entry")

    ema_periods = sorted({int(v) for v in re.findall(r"\bema\s*[-:]?\s*(\d{1,3})\b", txt)})
    if not short_requested and ("ema" in txt or "moving average" in txt or "trend" in txt):
        if len(ema_periods) < 2:
            ema_periods = [50, 200]
            _assume(assumptions, "EMA periods", "50 and 200", "Two EMA periods were not supplied.")
        relations = re.findall(
            r"\bema\s*(\d+)\s*(?:is\s+)?(above|below|over|under|greater than|less than|>|<)\s*ema\s*(\d+)", txt)
        if relations:
            if len(relations) != 1 or len(ema_periods) != 2 or relations[0][0] == relations[0][2]:
                raise UnsupportedInstruction("Use explicit rules for multiple EMA comparisons.")
            left, relation, right = relations[0]
            greater = relation in ("above", "over", "greater than", ">")
            op = ">" if greater == (int(left) < int(right)) else "<"
        else:
            op = ">"
        schema.add_component("trend", "ema_trend", {"periods": ema_periods, "op": op})

    crossover = re.search(r"\bema\s*(\d{1,3})\s*(?:crosses|crossed|cross)\s*(?:above|over)\s*ema\s*(\d{1,3})\b", txt)
    if crossover:
        schema.add_component("entry", "ema_cross_entry", {
            "fast": int(crossover.group(1)),
            "slow": int(crossover.group(2)),
        })

    if "trendline" in txt:
        schema.add_component("trend", "trendline")
    reclaim_match = re.search(
        r"(?:close|closes|closed)\s+(?:back\s+)?above\s+ema\s*[-:]?\s*(\d{1,3})",
        txt,
    )
    reclaim_requested = "back above" in txt and "ema" in txt
    if reclaim_match:
        schema.add_component(
            "entry", "ema_reclaim_entry", {"period": int(reclaim_match.group(1))}
        )
    elif reclaim_requested:
        # Preserve the requested rule as a blocker instead of silently reducing
        # it to a generic pullback.
        schema.add_component("entry", "ema_reclaim_entry")
    elif any(term in txt for term in ("pullback", "pulls back", "retracement", "retest")):
        schema.add_component("entry", "pullback_entry")
    if "breakout" in txt:
        schema.add_component("entry", "breakout")
    if "support" in txt or "resistance" in txt:
        schema.add_component("entry", "support_resistance")

    if "rsi" in txt:
        period_match = re.search(r"\brsi\s*[-:]?\s*(\d{1,2})\b", txt)
        period = int(period_match.group(1)) if period_match else 14
        if not period_match:
            _assume(assumptions, "RSI period", 14, "No RSI lookback was supplied.")
        threshold_match = re.search(
            r"\brsi(?:\s*[-:]?\s*\d{1,2})?\s*(?:(?:is|remains|stays)\s*)?"
            r"(?:(?:must|should)\s+be\s*)?"
            r"(at or below|at or above|<=|>=|above|over|greater than|below|under|less than|>|<)\s*(\d{1,3}(?:\.\d+)?)",
            txt,
        )
        threshold = float(threshold_match.group(2)) if threshold_match else 55.0
        below_words = {"below", "under", "less than", "<"}
        op = "<" if threshold_match and threshold_match.group(1) in below_words else ">"
        if threshold_match and threshold_match.group(1) in ("at or below", "<=", "at or above", ">="):
            op = "<=" if threshold_match.group(1) in ("at or below", "<=") else ">="
        if not threshold_match and re.search(r"\brsi\s*\d*\s*(?:is\s+)?(?:at|not|[<>=]|between)", txt):
            raise UnsupportedInstruction("Use a supported RSI comparison such as RSI14 <= 30.")
        if not threshold_match:
            _assume(assumptions, "RSI threshold", 55, "No RSI comparison was supplied.")
        schema.add_component("confirmation", "rsi_filter", {
            "period": period, "threshold": threshold, "op": op
        })

    if "volume" in txt:
        schema.add_component("confirmation", "volume_filter")
    if "atr" in txt or "volatility" in txt:
        atr_match = re.search(r"\batr\s*[-:]?\s*(\d{1,2})\b", txt)
        atr_period = int(atr_match.group(1)) if atr_match else 14
        if not atr_match:
            _assume(assumptions, "ATR period", 14, "No ATR lookback was supplied.")
        relative_atr_match = re.search(
            r"\batr\s*[-:]?\s*(\d{1,2})\s+(?:is\s+)?"
            r"(below|under|above|over)\s+(?:its\s+)?"
            r"(\d{1,3})\s*[- ]?period\s+(?:moving\s+)?average",
            txt,
        )
        relative_atr_requested = (
            "atr" in txt and "period" in txt and "average" in txt
            and any(word in txt for word in ("below", "under", "above", "over"))
        )
        if relative_atr_match:
            schema.add_component("confirmation", "atr_relative_filter", {
                "period": int(relative_atr_match.group(1)),
                "average_period": int(relative_atr_match.group(3)),
                "op": "<" if relative_atr_match.group(2) in {"below", "under"} else ">",
            })
        elif relative_atr_requested:
            schema.add_component("confirmation", "atr_relative_filter")
        else:
            schema.add_component("confirmation", "atr_filter", {"period": atr_period})
    else:
        atr_period = 14

    for phrase, component in (
        ("bullish engulfing", "bullish_engulfing"),
        ("bearish engulfing", "bearish_engulfing"),
        ("pin bar", "pin_bar"),
    ):
        if phrase in txt:
            schema.add_component("price_action", component)

    sessions = [name for name in ("london", "new york", "ny") if re.search(rf"\b{name}\b", txt)]
    if sessions:
        schema.add_component("session", "session_filter", {"sessions": sessions})
    if any(term in txt for term in ("news", "fomc", "nfp", "cpi")):
        schema.add_component("news", "news_filter", {"avoid_high_impact": True})

    for terms, component in (
        (("liquidity", "sweep"), "liquidity_sweep"),
        (("order block", "orderblock"), "order_block"),
        (("fair value gap", "fvg"), "fair_value_gap"),
        (("break of structure", "bos"), "bos"),
        (("change of character", "choch"), "choch"),
    ):
        if any(term in txt for term in terms):
            schema.add_component("smc", component)

    stop_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:[x×]\s*)?atr\s*\d*\s*(?:stop|sl)", txt)
    if not stop_match:
        stop_match = re.search(r"(?:stop(?:\s+loss)?|sl)[^\d]{0,20}(\d+(?:\.\d+)?)\s*(?:[x×]\s*)?atr", txt)
    stop_mentioned = "stop loss" in txt or "atr stop" in txt or bool(re.search(r"\bsl\b", txt))
    if stop_match:
        schema.add_component("risk", "atr_stop", {
            "multiple": float(stop_match.group(1)), "period": atr_period
        })
    elif not short_requested and (stop_mentioned or "atr" in txt):
        schema.add_component("risk", "atr_stop", {"multiple": 2.0, "period": atr_period})
        _assume(assumptions, "Stop distance", "2 ATR", "No executable stop distance was supplied.")

    # Distinguish an explicit ATR-distance target from a reward/risk multiple.
    # "take-profit of 3 ATR" must never be silently rewritten as 2R.
    atr_target = re.search(
        r"(?:take\s*profit|profit\s*target|target|tp)\s*(?:of|at|=|:)??\s*(\d+(?:\.\d+)?)\s*(?:[x×]\s*)?atr\b",
        txt,
    )
    rr_match = re.search(r"\b(\d+(?:\.\d+)?)\s*r\b", txt)
    if not rr_match:
        rr_match = re.search(r"(?:rr|risk\s*reward)[^\d]{0,8}(?:1\s*[:/]\s*)?(\d+(?:\.\d+)?)", txt)
    target_mentioned = any(term in txt for term in ("target", "rr", "risk reward", "take profit", "take-profit"))
    if atr_target and rr_match:
        raise UnsupportedInstruction("Specify either an ATR take-profit or an R-multiple target, not both.")
    if atr_target:
        schema.add_component("risk", "atr_target", {"multiple": float(atr_target.group(1)), "period": atr_period})
    elif rr_match:
        schema.add_component("risk", "rr_target", {"rr": float(rr_match.group(1))})
    elif target_mentioned:
        schema.add_component("risk", "rr_target", {"rr": 2.0})
        _assume(assumptions, "Profit target", "2R", "You asked for a target without a usable amount. We suggest twice the initial stop distance (2R). Edit the rules to change it.")

    percentages = re.findall(
        r"\brisk(?:ing)?\b(?:\s+per\s+trade)?(?:\s+(?:of|is|at))?\s*[:=]?\s*"
        r"((?:\d+(?:[.,]\d+)?|[.,]\d+))\s*%", txt)
    if "%" in txt and (len(percentages) != 1 or txt.count("%") != 1):
        raise UnsupportedInstruction("Specify a single risk percentage, for example risk 0.5%.")
    if percentages:
        risk_pct = float(percentages[0].replace(",", "."))
        if not 0 < risk_pct <= 100:
            raise UnsupportedInstruction("Risk must be positive and at most 100%.")
    else:
        if re.search(r"\brisk(?:ing)?\s*(?:[:=]|per trade|\d)", txt):
            raise UnsupportedInstruction("Include a percent sign for position risk.")
        risk_pct = 0.5
        _assume(assumptions, "Risk per trade", "0.5%", "We suggest risking 0.5% per trade because you left risk blank.")

    explicit_capital = _extract_research_capital(txt)
    capital = explicit_capital if explicit_capital is not None else 10000.0
    if explicit_capital is None:
        _assume(assumptions, "Research capital", 10000, "No account capital was supplied.")

    result = schema.to_dict()
    tokens = re.findall(r"(?<!\w)[A-Za-z0-9]+(?:/[A-Za-z]{3}|[.-][A-Za-z]{1,3}\b)?(?!\w)", text)
    markets = {t.upper().replace("/", "") for t in tokens
               if (t.isupper() or len(t) >= 6 or t.upper() in {"MNQ","NQ","MES","ES","GOLD"}) and t.upper().replace("/", "") in SYMBOLS}
    frames = {n + unit[0] for n, unit in re.findall(
        r"\b(\d+)[ -]?(minutes?|mins?|m|hours?|hrs?|h|days?|d)\b", txt)}
    frames.update(n + unit for unit,n in re.findall(r"\b([mhd])(\d{1,3})\b", txt))
    if re.search(r"\bdaily(?:\s+(?:chart|bars?|candles?|timeframe))?\b", txt):
        frames.add("1d")
    if len(markets) > 1 or len(frames) > 1:
        raise UnsupportedInstruction("Use one market and timeframe per test.")
    if markets:
        result["market"] = markets.pop()
    if frames:
        result["timeframe"] = frames.pop()
    result["risk"] = {"capital": capital, "risk_per_trade_pct": risk_pct}
    result["assumptions"] = assumptions
    result["source_text"] = text.strip()
    if short_requested:
        result["direction"] = "short"
    return result
