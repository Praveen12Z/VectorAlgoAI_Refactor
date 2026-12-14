"""Small, opt-in, deterministic search. Never retry after inspecting the holdout."""
import math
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
    metrics = run_backtest_v2(frame.copy(), cfg, costs)[0]
    return {key: metrics[key] for key in KEYS}


def qualifies(m):
    return (all(math.isfinite(m[k]) for k in KEYS)
            and baseline_edge_is_demonstrated(m) and abs(m["max_drawdown_pct"]) <= 25)


def improves(m, original):
    return (qualifies(m) and m["total_return_pct"] > original["total_return_pct"]
            and abs(m["max_drawdown_pct"]) <= abs(original["max_drawdown_pct"]))


def select(development, original, changes, costs, build):
    """build only gets the development slice here. No holdout metrics available."""
    trials, eligible = [], []
    for label, patch in changes:
        try:
            frame, cfg = build(patch, development.copy())
            m = score(frame, cfg, costs)
        except (ValueError, ArithmeticError):
            trials.append(dict(label=label, reason="Unsupported on this history"))
            continue
        entry = dict(label=label, metrics=m)
        trials.append(entry)
        if improves(m, original):
            eligible.append((m["total_return_pct"], label, patch, m))
            entry["reason"] = "Eligible"
        else:
            entry["reason"] = ("Too few trades" if m["num_trades"] < MIN_SCORABLE_TRADES
                               else "Failed evidence thresholds" if not qualifies(m)
                               else "Return or drawdown did not improve enough")
    return trials, max(eligible, key=lambda x:x[0], default=None)


def investigate(idea, prices, validation, changes, costs, build):
    dev = validation["development"]["metrics"]
    report = dict(version=1, trials=[])
    def finish(message):
        return dict(report, conclusion=message)
    if not costs.enabled:
        return finish("Include trading costs before testing changes.")
    if dev["num_trades"] < MIN_SCORABLE_TRADES:
        return finish("Too few development trades. Extend the history before changing rules.")
    if qualifies(dev):
        return finish("The original cleared development. Check its holdout separately. No changes were tried.")
    if not math.isfinite(dev["profit_factor"]):
        return finish("Development profit factor is undefined. Collect more evidence.")
    if len(prices) > 5000:
        return finish("The repair preview supports up to 5,000 bars. Original result preserved.")
    if not changes:
        return finish("No supported single change is available for this setup.")
    cut = validation["development"]["period"][2]
    report["trials"], selected = select(prices.iloc[:cut], dev, changes, costs, build)
    if not selected:
        return finish("No tested change raised net return while meeting the evidence and drawdown limits.")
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
    if not improves(hold, validation["holdout"]["metrics"]):
        return finish("The selected change did not beat the original on later data within the drawdown limit.")
    doubled = ExecutionCostModel(costs.spread_points*2, costs.slippage_points_per_side*2,
                                 costs.commission_per_unit_round_turn*2)
    report["stress"] = score(later, cfg, doubled)
    if not qualifies(report["stress"]):
        return finish("The selected change failed the later-period check at double costs.")
    report["patch"] = patch
    return finish("Candidate for a fresh forward test. Confirm the change and paper trade before considering automation.")
