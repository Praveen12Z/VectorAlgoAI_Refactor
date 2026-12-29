"""Descriptive evidence. Never pass holdout observations to the candidate selector."""
import math
from core.evidence_policy import MIN_SCORABLE_TRADES


def explain(metrics, trades):
    d = metrics.get("signal_diagnostics", {})
    left = d.get("signal_bars_with_next_open", 0)
    previous, rules, notes = {}, [], []
    for r in d.get("rules", []):
        side = r["side"]
        before = previous.get(side, left)
        after = r["passed_cumulatively"]
        previous[side] = after
        rules.append(dict(side=side, rule=r["rule_number"], before=before,
                          removed=before-after, remaining=after))
    if rules:
        worst = max(rules, key=lambda x:x["removed"])
        if worst["removed"]:
            notes.append(f"Biggest sequential filter: {worst['side']} rule {worst['rule']} "
                         f"removed {worst['removed']} of {worst['before']} eligible bars. "
                         "Order matters. Inspect warm-up and rule overlap before changing it.")
    blockers = {k[8:]:v for k,v in d.items() if k.startswith("blocked_") and v}
    if blockers.get("size"):
        notes.append(f"{blockers['size']} qualifying orders skipped because the stop risk "
                     "and trading costs for one whole contract exceeded the risk budget.")
    if blockers:
        notes.append("Orders skipped after qualification: " + ", ".join(
            f"{k.replace('_',' ')} {v}" for k,v in blockers.items()) + ".")
    if d.get("final_bar_signal_without_next_open"):
        notes.append("The final signal has no next opening price.")
    groups = []
    if trades is not None and len(trades) and {"pnl","gross_pnl","exit_reason","direction"} <= set(trades):
        for (side,reason), t in trades.groupby(["direction","exit_reason"]):
            groups.append(dict(side=side, exit=reason, trades=len(t), losses=int((t.pnl<0).sum()),
                               net=float(t.pnl.sum()), loss_sum=float(t.pnl.clip(upper=0).sum())))
        worst = min(groups,key=lambda g:g["loss_sum"])
        if worst["losses"]:
            notes.append(f"{worst['side']} / {worst['exit']} contributed the largest sum of losses: "
                         f"{worst['loss_sum']:.2f} on {worst['losses']} losing trades. "
                         f"Group net including wins: {worst['net']:+.2f}.")
        erased = int(((trades.gross_pnl >= 0) & (trades.pnl < 0)).sum())
        if erased:
            notes.append(f"Costs turned {erased} non-losing gross trades into net losses.")
    return dict(rules=rules, blockers=blockers, outcomes=groups, notes=notes)


def sample_plan(dev, hold, dev_bars, hold_bars):
    floor = MIN_SCORABLE_TRADES
    required = math.ceil(floor * dev_bars / dev) if dev else None
    gap = max(0, floor-hold)
    message = (f"Development needs {max(0,floor-dev)} more trades. Holdout needs {gap}. ")
    if required and gap:
        message += (f"At the development rate, plan about {required} bars for a fresh "
                    f"{floor}-trade holdout. The current window has {hold_bars} bars. "
                    "Freeze rules before collecting new data. Frequency can change.")
    elif not dev:
        message += "No development trades. Check filters and execution blockers before extending history."
    return dict(development_shortfall=max(0,floor-dev), holdout_shortfall=gap,
                estimated_fresh_holdout_bars=required, message=message)
