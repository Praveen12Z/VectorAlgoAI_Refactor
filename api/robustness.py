"""Research diagnostics. No candidate selection on the final holdout."""

from copy import deepcopy
from itertools import combinations, product
from statistics import NormalDist

import numpy as np
import pandas as pd

from api.statistical_audit import outcomes, summarize
from core.backtester_adapter import ExecutionCostModel, run_backtest_v2

NORMAL = NormalDist()
SEED = 73651


def holm(p):
    p = np.asarray(p, float)
    order = np.argsort(p)
    result = np.empty_like(p)
    result[order] = np.minimum(
        1, np.maximum.accumulate(p[order] * np.arange(len(p), 0, -1))
    )
    return result.tolist()


def mean_p(x):
    """One-sided centered circular block bootstrap under a zero-mean null."""
    n = len(x)
    if n < 60 or np.std(x) < 1e-12:
        return 1.0
    rng = np.random.default_rng(SEED)
    k = max(3, round(n ** (1 / 3)))
    hits = 0
    for _ in range(40):
        ix = rng.integers(n, size=(50, (n + k - 1) // k, 1))
        means = x[((ix + np.arange(k)) % n).reshape(50, -1)[:, :n]].mean(axis=1)
        hits += int((means - x.mean() >= x.mean()).sum())
    return (hits + 1) / 2001


def sharpe(x):
    sd = x.std(axis=0, ddof=1)
    return np.divide(
        x.mean(axis=0), sd, where=sd > 1e-12, out=np.full(x.shape[1], -np.inf)
    )


def deflated(x, trials):
    # Per-observation SR and Pearson kurtosis, never annualized.
    n, m = x.shape
    sr = sharpe(x)
    if n < 60 or m < 2 or not np.isfinite(sr).all() or np.std(sr) < 1e-12:
        return None
    j = int(sr.argmax())
    z = (x[:, j] - x[:, j].mean()) / x[:, j].std()
    denominator = 1 - (z**3).mean() * sr[j] + ((z**4).mean() - 1) * sr[j] ** 2 / 4
    if denominator <= 0:
        return None
    gamma = 0.5772156649
    hurdle = sr.std(ddof=1) * (
        (1 - gamma) * NORMAL.inv_cdf(1 - 1 / trials)
        + gamma * NORMAL.inv_cdf(1 - 1 / (trials * np.e))
    )
    return dict(
        winner=j,
        sharpe=float(sr[j]),
        hurdle=float(hurdle),
        probability=NORMAL.cdf((sr[j] - hurdle) * np.sqrt((n - 1) / denominator)),
    )


def cscv(x):
    """All 70 symmetric splits of eight equal contiguous date blocks."""
    n, m = x.shape
    if n < 80 or m < 2:
        return None
    blocks = np.arange(n % 8, n).reshape(8, -1)
    losses = []
    for subset in combinations(range(8), 4):
        train = np.isin(np.arange(8), subset)
        a, b = [sharpe(x[blocks[mask].ravel()]) for mask in (train, ~train)]
        if not (np.isfinite(a).all() and np.isfinite(b).all()):
            return None
        # Midranks on evaluation ties. Average across all tied training winners.
        ranks = pd.Series(b).rank(method="average").to_numpy()[a == a.max()]
        losses.append(float((ranks <= (m + 1) / 2).mean()))
    return dict(probability=float(np.mean(losses)), splits=len(losses), dropped=n % 8)


def sequence(ledger, capital):
    r = outcomes(ledger)
    result = summarize(r)
    if len(r) < 30:
        return result
    net = ledger.pnl.to_numpy(float)
    rng = np.random.default_rng(SEED)
    drops = []
    for _ in range(2000):
        equity = np.r_[capital, capital + rng.permutation(net).cumsum()]
        peak = np.maximum.accumulate(equity)
        drops.append(float((1 - equity / peak).max()) * 100)
    result.update(
        dd50=float(np.median(drops)),
        dd95=float(np.quantile(drops, 0.95)),
        breach=float(np.mean(np.array(drops) >= 25)),
    )
    return result


def performance(m):
    return dict(
        trades=int(m["num_trades"]),
        net=float(m["total_return_pct"]),
        drawdown=abs(float(m["max_drawdown_pct"])),
        fees=float(m["total_trading_cost"]),
    )


def stress(frame, cfg, costs, split):
    capital = cfg.raw["risk"]["capital"]
    report = {}
    for key, part in (
        ("development", frame.iloc[:split]),
        ("holdout", frame.iloc[split:]),
    ):
        cases = []
        for factor in (1.0, 1.5, 2.0, 3.0) if costs.enabled else (1.0,):
            model = ExecutionCostModel(*(factor * c for c in costs.as_dict().values()))
            m, _, _, trades = run_backtest_v2(part, cfg, model)
            cases.append(dict(factor=factor, **performance(m)))
            if factor == 1:
                report[key] = dict(cases=cases, **sequence(trades, capital))
    return report


def equity(frame, cfg, costs):
    marks = []
    metrics, _, _, ledger = run_backtest_v2(frame, cfg, costs, marks=marks)
    if len(marks) != len(frame) or min(marks) <= 0:
        raise ValueError(
            "Nonpositive or incomplete marked equity. Review risk before validation."
        )
    idx = frame.index
    if idx.tz is not None:
        idx = idx.tz_convert("UTC")
    daily = pd.Series(marks, index=idx.strftime("%Y-%m-%d")).groupby(level=0).last()
    path = np.r_[cfg.raw["risk"]["capital"], daily.to_numpy()]
    return (
        pd.Series(path[1:] / path[:-1] - 1, index=daily.index),
        performance(metrics),
        ledger,
    )


def stats(ret):
    path = np.r_[1.0, np.cumprod(1 + np.asarray(ret))]
    return dict(
        net=float((path[-1] - 1) * 100),
        drawdown=float((1 - path / np.maximum.accumulate(path)).max() * 100),
    )


def surface_cfg(cfg, stop, target):
    variant = deepcopy(cfg)
    for side in ("long", "short"):
        if not variant.raw["entry"].get(side):
            continue
        kinds = set()
        for rule in variant.raw["exit"][side]:
            kind = rule.get("type")
            if kind in ("atr_sl", "signal_atr_sl"):
                rule["multiple"] *= stop
                kinds.add("stop")
            elif kind in ("atr_tp", "fill_rr_tp"):
                rule["multiple"] *= target
                kinds.add("target")
        if len(kinds) != 2:
            raise ValueError(
                "Grid requires an ATR or points stop and a numeric ATR or R target on each side."
            )
    return variant


def grid(frame, cfg, costs, trials):
    if not costs.enabled:
        raise ValueError("Include trading costs before testing variations.")
    dates = frame.index.normalize()
    days = dates.unique()
    if len(days) < 84:
        raise ValueError(
            "Grid requires at least 84 development dates before the holdout."
        )
    parts = [frame.loc[dates.isin(block)] for block in np.array_split(days, 6)]
    cells, paths, counts = [], [], []
    for a, b in product((0.8, 1.0, 1.2), repeat=2):
        variant = surface_cfg(cfg, a, b)
        runs = [equity(f, variant, costs)[:2] for f in parts]
        path = pd.concat([r for r, _ in runs])
        paths.append(path.to_numpy())
        counts.append([m["trades"] for _, m in runs])
        cells.append(dict(stop=a, target=b, trades=sum(counts[-1]), **stats(path)))
    x = np.column_stack(paths)
    raw = [mean_p(col) for col in x.T]
    # Include any additional disclosed attempts conservatively as p=1 for Holm.
    for cell, p, adj in zip(cells, raw, holm(raw + [1.0] * (trials - len(raw)))):
        cell.update(p=p, adjusted=adj)
    folds = []
    start = np.cumsum([0] + [len(f.index.normalize().unique()) for f in parts])
    selected = []
    for i in range(3, 6):
        train = x[start[i - 3] : start[i]]
        test = x[start[i] : start[i + 1]]
        score = sharpe(train)
        sizes = np.array(counts)[:, i - 3 : i].sum(axis=1)
        score[sizes < 30] = -np.inf
        pick = int(np.argmax(score)) if np.isfinite(score).any() else None
        entry = dict(
            train=str(parts[i - 3].index[0]),
            through=str(parts[i - 1].index[-1]),
            start=str(parts[i].index[0]),
            end=str(parts[i].index[-1]),
            baseline=stats(test[:, 4])["net"],
            pick=pick,
        )
        if pick is not None:
            selected.extend(test[:, pick])
            entry.update(trades=counts[pick][i], **stats(test[:, pick]))
        folds.append(entry)
    usable = (
        min(c["trades"] for c in cells) >= 30 and np.unique(x.T, axis=0).shape[0] == 9
    )
    return dict(
        cells=cells,
        folds=folds,
        days=len(x),
        trials=trials,
        combined=stats(selected) if all(f["pick"] is not None for f in folds) else None,
        dsr=deflated(x, trials) if usable else None,
        pbo=cscv(x) if usable else None,
    )


def portfolio(series, weights):
    if (
        len(series) < 2
        or len(series) != len(weights)
        or min(weights) <= 0
        or not np.isclose(sum(weights), 1)
    ):
        raise ValueError("Provide positive portfolio weights totalling 100%.")
    combined = pd.concat(series, axis=1).sort_index()
    first = max(s.index[0] for s in series)
    last = min(s.index[-1] for s in series)
    # Exclude the potentially partial first date before counting common returns.
    window = combined.loc[first:last].iloc[1:]
    if len(window.dropna()) < 30:
        raise ValueError("Need at least 30 common holdout dates.")
    # Carry closed markets flat.
    paths = (1 + window.fillna(0)).cumprod()
    total = paths.to_numpy() @ np.array(weights)
    daily = total / np.r_[1.0, total[:-1]] - 1
    corr = window.corr(min_periods=20).to_numpy()
    return dict(
        start=window.index[0],
        end=window.index[-1],
        days=len(window),
        missing=window.isna().sum().tolist(),
        components=[stats(r) for r in window.fillna(0).to_numpy().T],
        correlation=[
            [float(v) if np.isfinite(v) else None for v in row] for row in corr
        ],
        **stats(daily)
    )
