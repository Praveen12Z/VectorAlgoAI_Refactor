"""Authenticated, on-demand research on an owner's immutable saved strategy."""

from hashlib import sha256
import json
from typing import Literal

import numpy as np
import pandas as pd
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field

from api.datasets import restore
from api.flexible import features
from api.robustness import equity, grid, portfolio, stress
from core.auth import AccessServiceError
from core.backtester_adapter import ExecutionCostModel, run_backtest_v2
from core.data_loader import _fetch_yfinance
from core.evidence_policy import RESEARCH_ENGINE_VERSION
from core.execution_profile import prepare
from core.indicators import apply_all_indicators
from core.market_catalog import SYMBOLS, source_note
from core.research_record import _json_safe
from core.strategy_config import parse_strategy_yaml


class Check(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    record_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    action: Literal["stress", "grid", "portfolio", "markets", "start", "paper"]
    trials: int = Field(default=9, ge=9, le=10000, strict=True)
    others: list[str] = Field(default_factory=list, max_length=4)
    weights: list[float] = Field(default_factory=list, max_length=5)


def frozen(row):
    if row.get("evidence_engine_version") != RESEARCH_ENGINE_VERSION or not row.get(
        "strategy_yaml"
    ):
        raise ValueError(
            "This test uses a different engine. Save a new test with current rules."
        )
    cfg = parse_strategy_yaml(row["strategy_yaml"])
    if (
        cfg.market not in SYMBOLS
        or cfg.market != row["market"]
        or cfg.timeframe != row["timeframe"]
    ):
        raise ValueError("Market or interval does not match the saved rules.")
    if cfg.raw.get("session_rejection"):
        raise ValueError(
            "Previous-session rejection excluded pending a causal session audit."
        )
    if not cfg.raw.get("execution_v2"):
        raise ValueError(
            "This test predates current execution settings. Save a new test."
        )
    costs = ExecutionCostModel(**row["execution_assumptions"]["cost_model"])
    if not costs.enabled:
        raise ValueError("Include nonzero costs and save a new test first.")
    return cfg, costs


def history(row, cfg, unpack):
    data = row.get("regime_analysis") or {}
    snap = (
        unpack(data["archive_replay_gz"])
        if "archive_replay_gz" in data
        else data.get("replay_v1")
    )
    if not snap or len(snap["bars"]) != row["data_bars"]:
        raise ValueError(
            "No complete candle snapshot. Save a new test with executed trades."
        )
    df = restore(row, snap)
    if df is None:
        df = pd.DataFrame(
            snap["bars"], columns=["timestamp", "open", "high", "low", "close"]
        )
        date = df.pop("timestamp")
        aware = pd.Timestamp(date.iloc[0]).tz is not None
        df.index = pd.to_datetime(date, utc=aware, format="mixed")
        if not df.index.is_monotonic_increasing or df.index.has_duplicates:
            raise ValueError("Invalid snapshot order.")
        for name in ("volume", "quote_usd"):
            if name in snap:
                df[name] = snap[name]
    if cfg.raw["execution_v2"].get("pair") and "quote_usd" not in df:
        raise ValueError("No frozen conversion prices. Save a new test.")
    if "volume" not in df:
        spec = json.dumps(cfg.raw.get("flex_v1", {})).lower()
        if "volume" in spec or "volsma" in spec:
            raise ValueError("Missing original volume. Save a new test.")
        df["volume"] = 0.0
    stamp = pd.Timestamp(row["execution_assumptions"]["holdout_start"])
    split = df.index.get_loc(stamp)
    if not 0 < split < len(df):
        raise ValueError("Cannot verify the original holdout.")
    return df, int(split)


def build(frame, cfg):
    from core.nq_contracts import segments
    return segments(frame, lambda part: features(apply_all_indicators(part.copy(), cfg), cfg))


def signature(cfg):
    raw = cfg.raw
    return json.dumps(
        [
            cfg.timeframe,
            *(raw.get(k) for k in ("entry", "exit", "risk", "indicators", "flex_v1")),
            *(raw["execution_v2"].get(k) for k in ("cooldown", "session", "zones")),
        ],
        sort_keys=True,
    )


def validate_original(frame, cfg, costs, saved):
    path, metrics, trades = equity(frame, cfg, costs)
    if metrics["trades"] != saved["num_trades"] or not np.isclose(
        metrics["net"], saved["total_return_pct"], rtol=1e-8, atol=1e-7
    ):
        raise ValueError(
            "Replay diverges from saved evidence. This comparison was stopped."
        )
    return path, metrics, trades


def clock(db, user, key, start):
    headers = {**db.public_headers, "Authorization": f"Bearer {user.access_token}"}
    url = db.url + "/rest/v1/paper_starts"

    def read():
        return db._request(
            "GET",
            url,
            headers=headers,
            params={
                "select": "started_at",
                "user_id": "eq." + user.user_id,
                "record_hash": "eq." + key,
            },
        ).json()

    rows = read()
    if not rows and start:
        try:
            db._request("POST", url, headers=headers, json={"record_hash": key})
        except AccessServiceError:
            if not read():
                raise
        rows = read()
    return pd.Timestamp(rows[0]["started_at"]) if rows else None


def paper(frame, cfg, costs, start, now):
    if frame.empty or frame.index.tz is None or start.tz is None:
        raise ValueError("Forward validation requires timestamped intraday prices.")
    frame = frame.tz_convert("UTC")
    if not frame.index.is_monotonic_increasing or frame.index.has_duplicates:
        raise ValueError("Forward bars must be unique and chronological.")
    step = pd.Timedelta(cfg.timeframe)
    frame = frame.loc[frame.index + step <= now]
    prior = frame.loc[frame.index + step <= start].tail(500)
    after = frame.loc[frame.index >= start]
    if len(prior) < 500:
        raise ValueError(
            "The provider no longer covers the original 500 warm-up bars. No partial score generated."
        )
    prepare(frame.loc[prior.index[0] :], cfg, 1, None)
    report = dict(
        start=start.isoformat(),
        as_of=now.isoformat(),
        bars=len(after),
        closed=0,
        feed=source_note(cfg.market),
        latest=str(frame.index[-1]),
        pending=True,
    )
    if len(after) < 2:
        return report
    # Include any bar straddling registration only for indicator warm-up.
    # No order can originate until a full post-registration bar has closed.
    inputs = frame.loc[prior.index[0] :]
    post = build(inputs, cfg).loc[after.index]
    marks = []
    _, _, _, ledger = run_backtest_v2(post, cfg, costs, marks=marks)
    active = None
    if len(ledger) and ledger.iloc[-1].exit_reason == "time_exit":
        active = ledger.iloc[-1][
            [
                "direction",
                "entry_time",
                "entry_price",
                "initial_stop",
                "initial_target",
                "size",
            ]
        ].to_dict()
        ledger = ledger.iloc[:-1]
    cash = cfg.raw["risk"]["capital"]
    curve = np.r_[cash, marks]
    report.update(
        pending=False,
        closed=len(ledger),
        active=active,
        net=float(ledger.pnl.sum()) if len(ledger) else 0.0,
        marked=100 * (marks[-1] / cash - 1),
        drawdown=float((1 - curve / np.maximum.accumulate(curve)).max() * 100),
        digest=sha256(pd.util.hash_pandas_object(inputs).values.tobytes()).hexdigest(),
        trades=ledger.tail(20).to_dict("records"),
    )
    return report


def run_check(body, user, db, unpack):
    def get(key):
        row = db.research_record(user, key)
        if row.get("user_id") != user.user_id or row.get("record_hash") != key:
            raise HTTPException(404, "Saved test unavailable.")
        return row

    if body.action in ("start", "paper"):
        cfg, costs = frozen(get(body.record_hash))
        if cfg.timeframe == "1d" or cfg.raw["execution_v2"].get("pair"):
            raise ValueError(
                "Use an intraday test without a separate FX conversion feed."
            )
        start = clock(db, user, body.record_hash, body.action == "start")
        if start is None:
            raise ValueError("Start this paper test first.")
        if body.action == "start":
            return dict(start=start.isoformat(), feed=source_note(cfg.market))
        try:
            frame = _fetch_yfinance(cfg.market, cfg.timeframe, 1)
        except Exception as exc:
            raise ValueError(
                "Forward feed unavailable. No historical archive substituted."
            ) from exc
        return paper(frame, cfg, costs, start, pd.Timestamp.now(tz="UTC"))
    keys = [body.record_hash] + body.others
    if body.action in ("markets", "portfolio"):
        import re

        if (
            len(set(keys)) != len(keys)
            or len(keys) < 2
            or any(not re.fullmatch("[a-f0-9]{64}", k) for k in keys)
        ):
            raise ValueError("Choose two to five different saved tests.")
        paths, legs, sigs = [], [], []
        for key in keys:
            row = get(key)
            cfg, costs = frozen(row)
            df, cut = history(row, cfg, unpack)
            del row["regime_analysis"]
            later = build(df, cfg).iloc[cut:]
            path, m, _ = validate_original(later, cfg, costs, row["holdout_metrics"])
            if m["trades"] == 0:
                raise ValueError("Every selected test needs executed holdout trades.")
            paths.append(path)
            sigs.append(signature(cfg))
            legs.append(dict(market=cfg.market, hash=key, **m))
            del row, df, later
        compare = body.action == "markets"
        if compare and (
            len(set(sigs)) != 1 or len({l["market"] for l in legs}) != len(legs)
        ):
            raise ValueError(
                "Cross-market checks require identical executable rules, risk and timeframe on distinct markets."
            )
        weights = (
            [1 / len(keys)] * len(keys) if compare else [v / 100 for v in body.weights]
        )
        result = portfolio(paths, weights)
        result.update(legs=legs, weights=weights)
        return result
    row = get(body.record_hash)
    cfg, costs = frozen(row)
    df, cut = history(row, cfg, unpack)
    del row["regime_analysis"]
    if body.action == "grid":
        # No final holdout rows passed to feature calculation or ranking.
        dev = build(df.iloc[:cut], cfg)
        validate_original(dev, cfg, costs, row["development_metrics"])
        # Guard against features whose past values depend on later fold data.
        dates = dev.index.normalize()
        for block in np.array_split(dates.unique().to_numpy(), 6)[3:]:
            stop = dev.index.searchsorted(block[0])
            earlier = build(df.iloc[:stop], cfg)
            if not earlier.equals(dev.iloc[:stop]):
                raise ValueError(
                    "Earlier features changed when later dates were added. Grid withheld."
                )
        return grid(dev, cfg, costs, body.trials)
    report = stress(build(df, cfg), cfg, costs, cut)
    for k in ("development", "holdout"):
        base = report[k]["cases"][0]
        saved = row[k + "_metrics"]
        if base["trades"] != saved["num_trades"] or not np.isclose(
            base["net"], saved["total_return_pct"]
        ):
            raise ValueError("Cost baseline did not reproduce the saved test.")
    return report


def register(app, user_dependency, db_dependency, capacity, unpack):
    @app.post("/validation")
    def check(body: Check, user=user_dependency, db=db_dependency):
        if not capacity.acquire(blocking=False):
            raise HTTPException(429, "Research service busy. Retry shortly.")
        try:
            result = _json_safe(run_check(body, user, db, unpack))
            json.dumps(result, allow_nan=False)
            return {
                "version": "validation-1",
                "action": body.action,
                "record_hash": body.record_hash,
                "result": result,
            }
        except AccessServiceError as exc:
            raise HTTPException(503, "Saved test or paper clock unavailable.") from exc
        except (ValueError, TypeError, KeyError, IndexError) as exc:
            message = (
                str(exc)
                if type(exc) is ValueError and str(exc).endswith(".")
                else "Validation unavailable for this snapshot."
            )
            raise HTTPException(422, message) from exc
        finally:
            capacity.release()
