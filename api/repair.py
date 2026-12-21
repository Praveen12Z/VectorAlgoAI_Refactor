"""Small, opt-in, deterministic search. Never retry after inspecting the holdout."""
from api.repair_evidence import attribution, research_check
from api.pairs import confirmations, schedule
from hashlib import sha256
import math
from statistics import median
import re
from core.execution_profile import allowed
from core.backtester_adapter import ExecutionCostModel, run_backtest_v2
from core.evidence_policy import baseline_edge_is_demonstrated, MIN_SCORABLE_TRADES
from core.validation_engine import _comparison_status

MAX_BARS = 18000
KEYS = ("num_trades", "total_return_pct", "profit_factor", "max_drawdown_pct")
ATR_STOP = re.compile(r"(?im)(^|;)[ \t]*stop[ \t]*:[ \t]*(\d+(?:\.\d+)?)(?=[ \t]*x?[ \t]*atr\d{1,3}[ \t]*(?:;|$))")
TARGET = re.compile(r"(?im)(^|;)\s*target\s*:\s*(\d+(?:\.\d+)?)\s*r(?=\s*(;|$))")


def entry_changes(text):
    """Only alter explicit numeric entry operands. Never edit stops, exits or risk."""
    for line in re.finditer(r"(?im)(?:^|[;\n])\s*(long|short)\s*:[^;\n]+", text):
        body = line.group()
        for m in re.finditer(r"(?i)\b(rsi\d+|stoch\d+)\s*(>=|<=|>|<|above|below)\s*(\d{1,2})(?![.\d])", body):
            old = int(m[3])
            new = old + (-5 if m[2].lower() in (">", ">=", "above") else 5)
            if 5 <= new <= 95:
                a, b = line.start()+m.start(3), line.start()+m.end(3)
                yield (f"{line[1]} · {m[1]} {m[2]} {old} → {new}",
                       {"text": text[:a]+str(new)+text[b:]})
        for m in re.finditer(r"(?i)\b(highest|lowest)(\d{1,3})\b", body):
            old = int(m[2])
            if old >= 5:
                new = round(old*.75)
                a, b = line.start()+m.start(2), line.start()+m.end(2)
                yield (f"{line[1]} · {m[1]} lookback {old} → {new}",
                       {"text": text[:a]+str(new)+text[b:]})


def proposals(idea, raw):
    # Review the whole bounded menu before inspecting development prices.
    seen = set()
    labels = set()
    for number, (label, patch) in enumerate(_options(idea, raw), 1):
        key = tuple(patch.items())
        if key not in seen:
            seen.add(key)
            if label in labels:
                label += f" (option {number})"
            labels.add(label)
            yield label, patch


def _options(idea, raw):
    spec = raw.get("flex_v1")
    if spec and any(re.match("supply|demand", t) for t in spec.get("price_action_v1", [])):
        if idea.zones == "standard":
            yield "Early zones · breakout 1 → 0.5 ATR", {"zones": "early"}
        mode = "strict" if idea.zones == "standard" else "standard"
        yield "Use " + mode + " zones", {"zones": mode}
    if spec:
        yield from entry_changes(idea.text)
        if getattr(idea, "paired", False):
            yield from confirmations(idea)
    for bars in (1, 3):
        if bars > idea.cooldown:
            yield f"Wait {bars} bar(s) after a stop", {"cooldown": bars}
    spec = raw.get("flex_v1")
    if not spec:
        return
    # Only explicit ATR multiples. Preserve the percentage risk and account.
    stop = ATR_STOP.search(idea.text)
    if stop and getattr(idea, "paired", False):
        before = float(stop[2])
        for scale in (.75, 1.25):
            after = round(before * scale, 5)
            text = idea.text[:stop.start(2)] + str(after) + idea.text[stop.end(2):]
            if 0 < after <= 100 and after != before and len(text) <= 1500:
                yield f"ATR stop multiplier {before:g} → {after:g} (same risk budget)", {"text": text}
    match = TARGET.search(idea.text)
    if match:
        before = float(match[2])
        for scale in (.75, 1.25):
            after = round(before * scale, 5)
            if 0 < after <= 100 and after != before:
                text = idea.text[:match.start(2)] + str(after) + idea.text[match.end(2):]
                if len(text) <= 1500:
                    yield f"Change target from {before:g}R to {after:g}R", {"text": text}


def score(frame, cfg, costs, capture=None):
    metrics, _, _, trades = run_backtest_v2(frame.copy(), cfg, costs)
    if capture is not None:
        capture.append(trades)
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


def development_context(segment, bars):
    """Describe the original development sample only. Never score or tune changes here."""
    counts = segment["metrics"].get("signal_diagnostics", {})
    blocked = int(counts.get("blocked_size", 0))
    entered = int(counts.get("entries_executed", 0))
    checked = entered + blocked
    result = dict(size_checked=checked, size_blocked=blocked, entries=entered)
    notes = []
    if blocked:
        notes.append(f"Whole-contract sizing blocked {blocked} of {checked} otherwise eligible "
                     f"entries ({blocked/checked:.1%}). Check contract size and stop distance "
                     "against the risk budget before changing signal rules.")
    trades = segment.get("trades")
    required = {"signal_time", "direction", "entry_price", "stop_distance", "pnl"}
    if trades is None or trades.empty or not required.issubset(trades) or "close" not in bars:
        return result, notes

    # Twenty completed close-to-close moves ending at the signal. No entry-bar close.
    close = bars["close"].astype(float)
    path = close.diff().abs().rolling(20).sum()
    efficiency = (close.diff(20).abs() / path.where(path > 0)).where(path != 0, 0)
    groups = {"market_path": {}, "entry_gap": {}}
    for t in trades.itertuples(index=False):
        signal = t.signal_time
        value = efficiency.get(signal, float("nan"))
        regime = ("unknown" if not math.isfinite(value) else
                  "directional" if value >= .4 else "choppy" if value <= .2 else "mixed")
        distance = t.stop_distance
        gap = "unknown"
        if distance and math.isfinite(distance) and distance > 0 and t.direction in ("long", "short"):
            move = (t.entry_price - close.get(signal, float("nan"))) / distance
            adverse = move if t.direction == "long" else -move
            if math.isfinite(adverse):
                gap = "worse" if adverse >= .1 else "better" if adverse <= -.1 else "near"
        for dimension, key in (("market_path", regime), ("entry_gap", gap)):
            bucket = groups[dimension].setdefault(key, [])
            bucket.append(float(t.pnl))

    for dimension, buckets in groups.items():
        result[dimension] = {
            k: dict(trades=len(v), net=round(math.fsum(v), 2),
                    mean_net=round(math.fsum(v)/len(v), 2), small_sample=len(v)<30)
            for k, v in buckets.items()
        }
        summary = ", ".join(
            f"{k} {v['mean_net']:+,.2f} ({v['trades']} trades)"
            for k, v in sorted(result[dimension].items()))
        label = ("Price path at signal (20-bar net move ÷ total movement, absolute, "
                 "choppy ≤20%, directional ≥40%)" if dimension == "market_path" else
                 "Next open vs signal close (better or worse by ≥10% of stop distance)")
        notes.append(f"{label}. Mean net per trade in account units — {summary}.")
    notes.append("Development only. Groups under 30 trades are small. These comparisons "
                 "describe closed trades and do not establish why a trade lost.")
    return result, notes


def diagnosis(segment):
    metrics = segment["metrics"]
    counts = metrics.get("signal_diagnostics", {})
    notes = list(metrics.get("diagnosis", {}).get("notes", []))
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


def week_count(frame):
    # Include partial weeks and weeks without trades. Never divide by active weeks.
    if not len(frame) or not hasattr(frame.index, "to_period"):
        return None
    dates = frame.index
    if dates.tz is not None:
        dates = dates.tz_convert("UTC").tz_localize(None)
    weeks = dates.to_period("W-SUN")
    return weeks[-1].ordinal - weeks[0].ordinal + 1


def opportunities(frame, session):
    """Only next opens within session. A signal is not necessarily a fill."""
    eligible = allowed(frame.index, session)[1:]
    return {(i, side) for side in ("long", "short")
            for i, flag in enumerate(frame["trigger_"+side].to_numpy()[:-1])
            if eligible[i] and flag == 1}


def prioritize(idea, segment, development, original, changes, build, minimum):
    """Compare actual entry masks, including OR branches and conflicting directions.
    Never access later bars or use candidate returns to schedule the search.
    """
    if original is None or "trigger_long" not in original:
        return changes[:5], []
    signals = opportunities(original, idea.session)
    ledger = segment.get("trades")
    count = segment["metrics"]["num_trades"]
    scarce = count < max(MIN_SCORABLE_TRADES, minimum)
    stops = 0 if ledger is None or ledger.empty else int(ledger.exit_reason.eq("SL").sum())
    immediate = 0
    if stops:
        immediate = int((ledger.exit_reason.shift().eq("SL") &
                         ledger.signal_time.eq(ledger.exit_time.shift())).sum())
    notes = [f"{len(signals)} in-session signals before position and risk checks. "
             f"{stops} stop exits, {immediate} immediate re-entries."]
    if minimum > len(signals):
        notes.append(f"Even filling every eligible signal would fall {minimum-len(signals)} trades short. "
                     "Exit or cooldown changes alone cannot meet this objective.")
    ranked = []
    skipped = []
    for label, patch in changes:
        if "cooldown" in patch:
            if not stops or (scarce and not immediate):
                skipped.append(label)
                continue
            priority = 3 if immediate and not scarce else 1
            impact = immediate
        elif "text" in patch and ATR_STOP.search(idea.text) and ATR_STOP.sub("", patch["text"]) == ATR_STOP.sub("", idea.text):
            blocked = segment["metrics"].get("signal_diagnostics", {}).get("blocked_size", 0)
            tighter = float(ATR_STOP.search(patch["text"])[2]) < float(ATR_STOP.search(idea.text)[2])
            if not count and not (blocked and tighter):
                skipped.append(label)
                continue
            priority, impact = (4, blocked) if blocked and tighter else (1, 0)
        elif "text" in patch and TARGET.sub("", patch["text"]) == TARGET.sub("", idea.text):
            if count == 0:
                skipped.append(label)
                continue
            priority, impact = 1, 0
        else:
            try:
                frame, _ = build(patch, development.copy())
                revised = opportunities(frame, patch.get("session", idea.session))
            except (ValueError, ArithmeticError):
                notes.append(f"{label} · unavailable on development data.")
                continue
            added, removed = len(revised-signals), len(signals-revised)
            notes.append(f"{label} · {added} new signals, {removed} removed in session.")
            if not revised or not (added or removed) or (scarce and not added):
                skipped.append(label)
                continue
            priority = 2
            impact = added-removed if scarce else added+removed
        ranked.append((priority, impact, label, patch))
    ranked.sort(key=lambda x: (-x[0], -x[1]))
    if skipped:
        notes.append("Skipped changes without a matching opportunity · " + " / ".join(skipped))
    if len(ranked)>5:
        notes.append(f"Backtested five of {len(ranked)} relevant changes. Remaining changes were not scored.")
    return [(label, patch) for _, _, label, patch in ranked[:5]], notes


def select(development, original, changes, costs, build, minimum=0, sparse=False, paired_text=None):
    """build only gets the development slice here. No holdout metrics available."""
    trials, eligible = [], []
    baseline = None
    queue = [(label, patch, ()) for label, patch in changes]
    if paired_text:
        queue.extend(schedule(paired_text, changes))
    for label, patch, parents in queue:
        entry = dict(label=label)
        trials.append(entry)
        if parents:
            entry["parents"] = list(parents)
            if any("metrics" not in trials[i] for i in parents):
                entry["reason"] = "One component could not be scored"
                continue
        try:
            frame, cfg = build(patch, development.copy())
            m = score(frame, cfg, costs)
        except (ValueError, ArithmeticError):
            entry["reason"] = "Unsupported on this history"
            continue
        entry["metrics"] = m
        if minimum:
            entry["shortfall"] = max(0, minimum - m["num_trades"])
        if parents:
            components = [trials[i]["metrics"] for i in parents]
            entry["return_gain_pp"] = m["total_return_pct"] - max(x["total_return_pct"] for x in components)
            entry["drawdown_change_pp"] = abs(m["max_drawdown_pct"]) - min(abs(x["max_drawdown_pct"]) for x in components)
        if sparse:
            if m["num_trades"] <= original["num_trades"]:
                entry["reason"] = "No additional closed trades"
            elif m["num_trades"] < max(minimum, MIN_SCORABLE_TRADES):
                entry["reason"] = "More trades, still below the sample or frequency floor"
            elif not qualifies(m) or m["without_best"] <= 0:
                entry["reason"] = "More trades but weak or concentrated results"
            else:
                entry["reason"] = "Exploratory only. Extend history for a fair baseline"
            continue
        if m["num_trades"] < minimum:
            entry["reason"] = "Below the weekly frequency objective"
            continue
        if not improves(m, original):
            entry["reason"] = ("Too few trades" if m["num_trades"] < MIN_SCORABLE_TRADES
                               else "Failed evidence thresholds" if not qualifies(m)
                               else "Lower return or deeper drawdown")
            continue
        if parents and any(x["num_trades"] < MIN_SCORABLE_TRADES for x in components):
            entry["reason"] = "Too few trades in an individual change for comparison"
            continue
        if parents and not all(improves(m, x) for x in components):
            entry["reason"] = "Pair did not beat both individual changes within their drawdowns"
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


def investigate(idea, prices, validation, changes, costs, build, features=None, trace=None):
    dev = validation["development"]["metrics"]
    report = dict(version=6, trials=[], diagnosis=diagnosis(validation["development"]),
                  research_status="unverified", automation_allowed=False)
    breakdown = attribution(validation["development"].get("trades"))
    report["development_breakdown"] = breakdown
    hours = breakdown.get("hour_utc", {})
    negative = [h for h, row in hours.items() if row["trades"] >= 10 and row["net"] < 0]
    if negative:
        worst = min(negative, key=lambda h: hours[h]["net"])
        row = hours[worst]
        report["diagnosis"].append(
            f"Weakest development entry hour with at least 10 trades was {worst}:00 UTC. "
            f"{row['losses']} losses across {row['trades']} trades, net {row['net']:+,.2f} account units.")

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
    cut = validation["development"]["period"][2]
    context, notes = development_context(validation["development"], prices.iloc[:cut])
    report["development_context"] = context
    report["diagnosis"].extend(notes)
    weeks = week_count(prices.iloc[:cut])
    target = getattr(idea, "min_weekly", 0)
    minimum = target * (weeks or 0)
    if weeks:
        report.update(weeks=weeks, min_weekly=target)
        report["diagnosis"].append(
            f"{dev['num_trades']} closed trades over {weeks} calendar weeks "
            f"({dev['num_trades']/weeks:.2f} per week, partial weeks included)."
            + (f" Requested average ≥ {target}." if target else ""))
    if minimum > dev["num_trades"]:
        report["diagnosis"].append(
            f"Target requires {minimum} closed trades. The original falls short by "
            f"{minimum-dev['num_trades']} in development.")
    for label, passed, matches in trace or []:
        n = max(0, cut-1)
        report["diagnosis"].append(
            f"{label} · {int(passed.iloc[:n].sum())} of {n} bars passed alone, "
            f"{int(matches.iloc[:n].sum())} passed with preceding conditions in this branch.")
    def finish(message):
        report["attempted_variants"] = len(report["trials"])
        report["holdout_candidates"] = int("holdout" in report)
        report["validation_scope"] = "within_run_only"
        report["diagnosis"].append(
            f"{len(report['trials'])} variants considered. A reused holdout is exploratory. "
            "Confirm any selected change on a fresh period before drawing conclusions.")
        return dict(report, conclusion=message)
    if not costs.enabled:
        return finish("Include trading costs before testing changes.")
    paired_text = idea.text if getattr(idea, "paired", False) else None
    report["paired"] = bool(paired_text)
    sparse = dev["num_trades"] < MIN_SCORABLE_TRADES
    if sparse or not qualifies(dev) or dev["num_trades"] < minimum:
        if cut > MIN_SCORABLE_TRADES and len(prices) <= MAX_BARS and changes:
            changes, notes = prioritize(idea, validation["development"], prices.iloc[:cut],
                                        features.iloc[:cut] if features is not None else None,
                                        changes, build, minimum)
            report["diagnosis"].extend(notes)
    if sparse:
        report["exploratory"] = True
        if len(prices) > MAX_BARS:
            return finish("Repair supports up to 18,000 bars. Original result preserved.")
        if cut <= MIN_SCORABLE_TRADES or not changes:
            return finish("Too few development trades for comparison. Check the history and supported changes.")
        report["trials"], _, _ = select(prices.iloc[:cut], dev, changes, costs, build, minimum, sparse=True, paired_text=paired_text)
        return finish("Too few original trades for a reliable comparison. Development only. No repair chosen or tested on later data.")
    if qualifies(dev) and dev["num_trades"] >= minimum:
        later = validation["holdout"]["metrics"]
        if later["num_trades"] < MIN_SCORABLE_TRADES:
            return finish("Original cleared development, but the holdout has too few trades. Wait for more data.")
        if target and later["num_trades"] < target * week_count(prices.iloc[cut:]):
            return finish("The original missed the weekly objective on later data. Reserve a fresh window.")
        if not validation.get("passed") or not qualifies(later):
            return finish("Original cleared development but failed later checks. Keep this period out of tuning and reserve a new test window.")
        if len(prices) > MAX_BARS:
            return finish("Stress replay supports up to 18,000 bars. Original result preserved.")
        for part in ("development", "holdout"):
            trades = validation[part].get("trades")
            if trades is None or trades.empty or trades.pnl.sum() <= trades.pnl.max():
                return finish(f"Original lacks independent gains after removing the best {part} trade.")
        full, cfg = build({}, prices.copy())
        report["original_stress"] = {}
        for part, frame in (("development", full.iloc[:cut]), ("holdout", full.iloc[cut:])):
            m = score(frame, cfg, double(costs))
            report["original_stress"][part] = m
            if not qualifies(m) or m["without_best"] <= 0:
                return finish(f"Original failed {part} at double costs. Keep this holdout out of tuning.")
        return finish(research_check(report, prices, dev, later, validation["holdout"]["trades"]))
    if not math.isfinite(dev["profit_factor"]):
        return finish("Development profit factor is undefined. Collect more evidence.")
    if len(prices) > MAX_BARS:
        return finish("The repair preview supports up to 18,000 bars. Original result preserved.")
    if not changes:
        return finish("No supported single change is available for this setup.")
    report["trials"], selected, report["windows"] = select(prices.iloc[:cut], dev, changes, costs, build, minimum, paired_text=paired_text)
    if not selected:
        return finish("No change passed all development checks. Keep the original unchanged.")
    _, label, patch, metrics = selected
    report["selected"] = label
    report["selected_index"] = next(i for i,t in enumerate(report["trials"]) if t["label"] == label)
    # Freeze before accessing later bars. Warm indicators on prior bars as in validation.
    full, cfg = build(patch, prices.copy())
    # Rebuild without future bars. Reject features that depend on the held-out suffix.
    prefix, prefix_cfg = build(patch, prices.iloc[:cut].copy())
    if (not full.index.equals(prices.index) or not prefix.index.equals(prices.index[:cut])
            or not prefix.equals(full.iloc[:cut])
            or getattr(prefix_cfg,"raw",None) != getattr(cfg,"raw",None)):
        return finish("Candidate changed on historical bars after adding later data. Check for look-ahead.")
    report["prefix_verified"] = True
    later = full.iloc[cut:]
    captured = []
    hold = score(later, cfg, costs, capture=captured)
    report["holdout"] = hold
    if target and hold["num_trades"] < target * week_count(later):
        return finish("The change missed the weekly trade objective on later data. No second candidate tested.")
    verdict = _comparison_status(metrics, hold, True)
    if verdict["passed"] and not qualifies(hold):
        return finish("Holdout failed the absolute risk or finite-metric check. No second candidate tested.")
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
    return finish(research_check(report, prices, metrics, hold, captured[0] if captured else None))

