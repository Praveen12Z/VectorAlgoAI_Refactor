"""Small, opt-in, deterministic search. Never retry after inspecting the holdout."""
from hashlib import sha256
import math
from statistics import median
import re
from core.backtester_adapter import ExecutionCostModel, run_backtest_v2
from core.evidence_policy import baseline_edge_is_demonstrated, MIN_SCORABLE_TRADES
from core.validation_engine import _comparison_status

KEYS = ("num_trades", "total_return_pct", "profit_factor", "max_drawdown_pct")
TARGET = re.compile(r"(?im)(^|;)\s*target\s*:\s*(\d+(?:\.\d+)?)\s*r(?=\s*(;|$))")


def proposals(idea, raw):
    for bars in (1, 3):
        if bars > idea.cooldown:
            yield f"Wait {bars} bar(s) after a stop", {"cooldown": bars}
    spec = raw.get("flex_v1")
    if not spec:
        return
    if any(re.match("supply|demand", t) for t in spec.get("price_action_v1", [])):
        mode = "strict" if idea.zones == "standard" else "standard"
        yield "Use " + mode + " zones", {"zones": mode}
    match = TARGET.search(idea.text)
    if match:
        before = float(match[2])
        for scale in (.75, 1.25):
            after = round(before * scale, 5)
            if 0 < after <= 100 and after != before:
                text = idea.text[:match.start(2)] + str(after) + idea.text[match.end(2):]
                if len(text) <= 1500:
                    yield f"Change target from {before:g}R to {after:g}R", {"text": text}


def score(frame, cfg, costs):
    metrics, _, _, trades = run_backtest_v2(frame.copy(), cfg, costs)
    result = {key: metrics[key] for key in KEYS}
    result["without_best"] = (float(trades.pnl.sum() - trades.pnl.max())
                              if len(trades) else 0.0)
    return result


def qualifies(m):
    return (all(math.isfinite(m[k]) for k in KEYS)
            and baseline_edge_is_demonstrated(m) and abs(m["max_drawdown_pct"]) <= 25)


def improves(m, original):
    return (qualifies(m) and m["total_return_pct"] > original["total_return_pct"]
            and abs(m["max_drawdown_pct"]) <= abs(original["max_drawdown_pct"]))


def diagnosis(segment):
    metrics = segment["metrics"]
    counts = metrics.get("signal_diagnostics", {})
    notes = []
    for key, text in [("blocked_size", "entries were too large for the risk budget"),
                      ("blocked_session", "signals fell outside the entry session")]:
        if counts.get(key):
            notes.append(f"{counts[key]} {text}.")
    ledger = segment.get("trades")
    if ledger is None or ledger.empty:
        return notes or ["No closed development trades to diagnose."]
    net = float(ledger.pnl.sum())
    costs = float(ledger.trading_cost.sum())
    if net <= 0 < net + costs:
        notes.append(f"Costs erased a gross gain of {net+costs:,.2f} account units.")
    elif net + costs <= 0:
        notes.append("Gross P&L was zero or negative before costs.")
    elif net <= ledger.pnl.max():
        notes.append("Removing the largest win wipes out the net gain.")
    immediate = ledger.loc[ledger.exit_reason.shift().eq("SL") &
                           ledger.signal_time.eq(ledger.exit_time.shift())]
    if len(immediate):
        notes.append(f"{len(immediate)} entries followed signals on the prior stop bar. "
                     f"Combined net P&L was {immediate.pnl.sum():+,.2f} account units.")
    return notes


def windows(frame, cfg, costs):
    # Three chronological, flat-start segments. Preserve trailing indicator warmup.
    return [score(frame.iloc[len(frame)*i//3:len(frame)*(i+1)//3], cfg, costs)
            for i in range(3)]


def stability(original, candidate):
    if any(m["num_trades"] < 10 for m in original + candidate):
        return "Fewer than 10 trades in a development window", None
    gains = [c["total_return_pct"] - o["total_return_pct"]
             for o, c in zip(original, candidate)]
    wins = sum(diff > 0 and c["total_return_pct"] > 0
               for diff, c in zip(gains, candidate))
    if wins < 2:
        return "Positive improvement in fewer than two windows", None
    return "Eligible", median(gains)


def double(costs):
    return ExecutionCostModel(costs.spread_points*2, costs.slippage_points_per_side*2,
                              costs.commission_per_unit_round_turn*2)


def select(development, original, changes, costs, build):
    """build only gets the development slice here. No holdout metrics available."""
    trials, eligible = [], []
    baseline = None
    for label, patch in changes:
        try:
            frame, cfg = build(patch, development.copy())
            m = score(frame, cfg, costs)
        except (ValueError, ArithmeticError):
            trials.append(dict(label=label, reason="Unsupported on this history"))
            continue
        entry = dict(label=label, metrics=m)
        trials.append(entry)
        if not improves(m, original):
            entry["reason"] = ("Too few trades" if m["num_trades"] < MIN_SCORABLE_TRADES
                               else "Failed evidence thresholds" if not qualifies(m)
                               else "Lower return or deeper drawdown")
            continue
        if m["without_best"] <= 0:
            entry["reason"] = "One trade accounts for the gain"
            continue
        if baseline is None:
            base_frame, base_cfg = build({}, development.copy())
            baseline = windows(base_frame, base_cfg, costs)
        parts = windows(frame, cfg, costs)
        entry["windows"] = parts
        entry["reason"], rank = stability(baseline, parts)
        if rank is None:
            continue
        entry["stress"] = score(frame, cfg, double(costs))
        if not qualifies(entry["stress"]) or entry["stress"]["without_best"] <= 0:
            entry["reason"] = "Failed doubled development costs"
            continue
        entry["median_gain"] = rank
        eligible.append((rank, label, patch, m))
    return trials, max(eligible, key=lambda x:x[0], default=None), baseline


def investigate(idea, prices, validation, changes, costs, build, features=None):
    dev = validation["development"]["metrics"]
    report = dict(version=2, trials=[], diagnosis=diagnosis(validation["development"]))
    report["data_sha256"] = sha256(prices.to_csv(float_format="%.17g", lineterminator="\n").encode()).hexdigest()
    if features is not None and re.search(r"\b(supply|demand)\b",idea.text,re.I):
        development = features.iloc[:validation["development"]["period"][2]]
        if "_zone_ready" in development:
            ready = int(development["_zone_ready"].sum())
            base = int(development["_zone_base"].sum())
            formed = int(development["supply formed"].sum()+development["demand formed"].sum())
            report["diagnosis"].append(
                f"Of {ready} eligible bars, {base} passed the three-bar base rule. "
                f"{formed} also passed the breakout rule in either direction.")
        for side in ("supply","demand"):
            if side+" formed" in development and side in idea.text.lower():
                counts = [int(development[side+" "+e].sum()) for e in ("formed","touch","rejection")]
                report["diagnosis"].append(
                    f"{side.title()} zones · {counts[0]} formed, {counts[1]} bars touched, "
                    f"{counts[2]} bars rejected. Other entry conditions still apply.")
    def finish(message):
        return dict(report, conclusion=message)
    if not costs.enabled:
        return finish("Include trading costs before testing changes.")
    if dev["num_trades"] < MIN_SCORABLE_TRADES:
        return finish("Too few development trades. Extend the history before changing rules.")
    if qualifies(dev):
        later = validation["holdout"]["metrics"]
        if later["num_trades"] < MIN_SCORABLE_TRADES:
            return finish("Original cleared development, but the holdout has too few trades. Wait for more data.")
        if not validation.get("passed") or not qualifies(later):
            return finish("Original cleared development but failed later checks. Keep this period out of tuning and reserve a new test window.")
        return finish("Original cleared both historical checks. Keep the rules frozen for forward testing.")
    if not math.isfinite(dev["profit_factor"]):
        return finish("Development profit factor is undefined. Collect more evidence.")
    if len(prices) > 5000:
        return finish("The repair preview supports up to 5,000 bars. Original result preserved.")
    if not changes:
        return finish("No supported single change is available for this setup.")
    cut = validation["development"]["period"][2]
    report["trials"], selected, report["windows"] = select(prices.iloc[:cut], dev, changes, costs, build)
    if not selected:
        return finish("No change passed all development checks. Keep the original unchanged.")
    _, label, patch, metrics = selected
    report["selected"] = label
    # Freeze before accessing later bars. Warm indicators on prior bars as in validation.
    full, cfg = build(patch, prices.copy())
    later = full.iloc[cut:]
    hold = score(later, cfg, costs)
    report["holdout"] = hold
    verdict = _comparison_status(metrics, hold, True)
    if not verdict["passed"]:
        return finish(verdict["reason"] + " No second candidate was tried on this period.")
    if validation["holdout"]["metrics"]["num_trades"] < MIN_SCORABLE_TRADES:
        return finish("Too few original holdout trades for a fair comparison.")
    if hold["without_best"] <= 0:
        return finish("The candidate relies on one large holdout win.")
    if not improves(hold, validation["holdout"]["metrics"]):
        return finish("The selected change did not beat the original on later data within the drawdown limit.")
    doubled = double(costs)
    report["stress"] = score(later, cfg, doubled)
    if not qualifies(report["stress"]) or report["stress"]["without_best"] <= 0:
        return finish("The selected change failed the later-period check at double costs.")
    report["patch"] = patch
    return finish("Candidate for a fresh forward test. Confirm the change and paper trade before considering automation.")
