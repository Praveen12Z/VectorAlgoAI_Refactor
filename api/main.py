"""Authenticated adapter around the same contract and evidence engine used by Streamlit."""

from api import datasets, futures_check
import base64
import gzip
import io
import json
from itertools import accumulate
import os
import re
from functools import lru_cache
from hashlib import sha256
from threading import BoundedSemaphore
from time import monotonic
from typing import Literal

import pandas as pd
import requests
import yaml
from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field

from api import statistical_audit
from api.validation_lab import register as register_validation
from api.intraday import catalog, load_snapshot, INDEX
from core.history_store import archive_path
from core.nq_contracts import segments, VERSION as NQ_VERSION
from core.evidence_policy import RESEARCH_ENGINE_VERSION
from api.repair import proposals, investigate
from api.price_action import scan, candle_quality
from core.execution_profile import configure, prepare, MissingInputs
from api.replay import snapshot
from api.flexible import compile_rules, features as apply_flexible
from core.ai_strategy_builder import UnsupportedInstruction, build_strategy_from_text
from core.auth import AccessServiceError, AuthSession, SupabaseAccessClient
from core.backtester_adapter import ExecutionCostModel
from core.data_loader import (
    EUR_DAILY_SOURCE, hourly_daily,
    _safe_period,
    describe_coverage,
    history_year_limit,
    load_ohlcv,
)
from core.indicators import apply_all_indicators
from core.market_catalog import GROUPS, SYMBOLS, normalize_market, source_note
from core.regime_analyzer import analyze_regime_shift
from core.research_record import build_research_record
from core.schema_to_yaml_compiler import compile_schema_to_yaml
from core.strategy_catalog import CATALOG
from core.strategy_config import parse_strategy_yaml
from core.strategy_contract import (
    approve_strategy_contract,
    contract_gate_issues,
    require_approved_strategy_contract,
)
from core.validation_engine import run_chronological_validation

app = FastAPI(title="VectorAlgoAI research", docs_url=None, redoc_url=None)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "https://app.vectoralgoai.com",
        "https://vectoralgoai-dashboard.onrender.com",
        os.getenv("WEB_ORIGIN", "http://localhost:3000"),
    ],
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type"],
)
capacity = BoundedSemaphore(1)


class Idea(BaseModel):
    archive: bool = False
    dataset_record: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    model_config = ConfigDict(
        extra="forbid", str_strip_whitespace=True, allow_inf_nan=False
    )
    name: str = Field(min_length=1, max_length=90)
    text: str = Field(min_length=8, max_length=1500)
    market: str
    timeframe: Literal["5m", "15m", "1h", "4h", "1d"]
    years: Literal[1, 2, 5, 10]
    spread: float = Field(ge=0, le=10000)
    slippage: float = Field(ge=0, le=10000)
    commission: float = Field(ge=0, le=10000)
    holdout: int = Field(ge=20, le=40)
    repair: bool = False
    paired: bool = False
    min_weekly: int = Field(0, ge=0, le=100, strict=True)
    cooldown: int = Field(0, ge=0, le=100)
    session: Literal["Any","London","New York","Tokyo"] = "Any"
    zones: Literal["strict","standard","early"] = "strict"


class Run(BaseModel):
    model_config = ConfigDict(extra="forbid")
    idea: Idea
    review: str = Field(pattern=r"^[a-f0-9]{64}$")
    approved: Literal[True]
    attachment: str | None = Field(default=None, max_length=4100000)


def client():
    url = os.getenv("SUPABASE_URL", "").rstrip("/")
    key = os.getenv("SUPABASE_PUBLISHABLE_KEY", "")
    if not url.startswith("https://") or not key.startswith("sb_publishable_"):
        raise HTTPException(503, "Missing public project configuration.")
    return SupabaseAccessClient(url, key)


db_dependency = Depends(client)
auth_dependency = Depends(HTTPBearer())


def account(token: HTTPAuthorizationCredentials = auth_dependency, db=db_dependency):
    try:
        res = requests.get(
            db.url + "/auth/v1/user",
            headers={
                **db.public_headers,
                "Authorization": "Bearer " + token.credentials,
            },
            timeout=10,
        )
        if res.status_code in (401, 403):
            raise HTTPException(401, "Sign in again.")
        res.raise_for_status()
        user = res.json()
        if (
            not user.get("id")
            or not user.get("email_confirmed_at")
            or user.get("is_anonymous")
        ):
            raise HTTPException(403, "Verify your email first.")
        return AuthSession(token.credentials, "", user["id"], user.get("email", ""))
    except (requests.RequestException, ValueError):
        raise HTTPException(503, "Could not verify session.")


user_dependency = Depends(account)


def allowance(db, user):
    try:
        if db.subscription(user).grants_access:
            return None
        slots = db.free_slots(user)
        if not slots:
            raise HTTPException(
                402,
                "Both free tests have been used. Contact info@vectoralgoai.com for subscription options.",
            )
        return slots
    except AccessServiceError:
        raise HTTPException(503, "Could not verify test allowance.")


def compile_idea(idea):
    try:
        return configure(base_idea(idea),idea)
    except MissingInputs as exc:
        raise HTTPException(422,str(exc)) from exc


def base_idea(idea):
    if idea.market not in SYMBOLS:
        raise HTTPException(422, "Choose a supported market.")
    if idea.dataset_record:
        if idea.archive:
            raise HTTPException(422, "Choose either frozen history or a new archive.")
    elif idea.archive:
        catalog(idea.market,idea.timeframe,idea.years)
    elif idea.timeframe != "1d" and idea.years > 2 and not archive_path(idea.market, idea.timeframe):
        raise HTTPException(422, "Use daily bars for longer periods.")
    if re.search(r"(?:^|[;\n])\s*(?:long|short)\s*:", idea.text, re.I):
        try:
            d = compile_rules(idea.text, idea.market, idea.timeframe, idea.zones)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        problems = contract_gate_issues(d)
        if problems:
            raise HTTPException(422, " ".join(problems)[:600])
        return d
    try:
        s = build_strategy_from_text(idea.text)
        if any(s.get(k) and s[k] != getattr(idea, k) for k in ("market", "timeframe")):
            raise HTTPException(422, "Match market and timeframe to the description.")
        s.update(market=idea.market, timeframe=idea.timeframe)
        d = yaml.safe_load(compile_schema_to_yaml(s, idea.market, idea.timeframe))
        problems = contract_gate_issues(d)
        if problems:
            raise HTTPException(422, " ".join(problems)[:600])
        return d
    except UnsupportedInstruction as exc:
        raise HTTPException(422, str(exc)) from exc
    except (ValueError, TypeError, KeyError, OverflowError, yaml.YAMLError):
        raise HTTPException(422, "Clarify the entry, exit and risk settings.")


def digest(idea, contract, user, slots):
    archive = None if idea.dataset_record else archive_path(idea.market,idea.timeframe)
    payload = [catalog(idea.market,idea.timeframe,idea.years)["sha256"] if idea.archive else None, idea.model_dump(), contract, user.user_id, slots, RESEARCH_ENGINE_VERSION,
               archive.stat().st_mtime_ns if archive else None]
    if idea.market == "NQ":
        payload.append(NQ_VERSION)
    if idea.repair:
        payload.append(["repair-v6", statistical_audit.VERSION, list(proposals(idea, contract))])
    return sha256(
        json.dumps(
            payload, sort_keys=True
        ).encode()
    ).hexdigest()


@app.get("/health")
def health(db=db_dependency):
    return {"nq_construction":NQ_VERSION,"futures_check":"futures-ohlc-v1","dataset_schema": datasets.SCHEMA, "validation":"validation-1","archive_series": len(INDEX), "engine": RESEARCH_ENGINE_VERSION, "status": "ready", "repair_version": 6, "diagnostics": statistical_audit.VERSION}


@app.get("/markets")
def markets():
    return {k: list(v) for k, v in GROUPS.items()}


@app.post("/review")
def review(idea: Idea, user=user_dependency, db=db_dependency):
    d = compile_idea(idea)
    slots = allowance(db, user)
    pinned = pinned_history(idea, user, db) if idea.dataset_record else None
    c = d["strategy_contract"]
    archive = None if idea.dataset_record else archive_path(idea.market, idea.timeframe)
    pack = catalog(idea.market,idea.timeframe,idea.years) if idea.archive else None
    if pack and idea.market == "NQ":
        pack = dict(pack,notice="Legacy continuous prices show adjustment and roll differences. Exploratory only. No verified contract fills.")
    options = [label for label, _ in proposals(idea, d)] if idea.repair else []
    if idea.repair and idea.paired:
        options.append("Test up to three compatible pairs of the listed changes after testing each modification separately.")
    return {
        "review": digest(idea, d, user, slots),
        "remaining": None if slots is None else len(slots),
        "rules": [r["statement"] for r in c["rules"]] + ["Possible change · " + label for label in options],
        "risk": d["risk"],
        "assumptions": c["source"].get("assumptions", []),
        "direction": c["identity"]["direction"],
        "source": f"Frozen dataset {pinned[1]['dataset']['id']}" if pinned else (pack["source"] + " · " + pack["notice"]) if pack else f"Historical archive {archive.name}" if archive else (EUR_DAILY_SOURCE if hourly_daily(idea.market, idea.timeframe, idea.years) else source_note(idea.market)),
        "period": f"{pinned[0].index[0]} through {pinned[0].index[-1]}" if pinned else (f"{idea.years}y archive ending {pack['end']}" if pack else f"{idea.years}y archive" if archive else
                   f"60d download + available overlapping history up to {idea.years}y"
                   if idea.timeframe in ("5m","15m") else _safe_period(idea.timeframe, idea.years)),
    }


def simulate(idea, d, attachment=None, *, pinned=None):
    approved = approve_strategy_contract(d, assumptions_accepted=True)
    require_approved_strategy_contract(approved)
    raw = yaml.safe_dump(approved, sort_keys=False)
    cfg = parse_strategy_yaml(raw)
    if bool(idea.dataset_record) != (pinned is not None):
        raise MissingInputs("Frozen dataset required.")
    prices = pinned[0] if pinned else (load_snapshot(cfg.market,cfg.timeframe,idea.years,attachment) if idea.archive
              else load_ohlcv(cfg.market, cfg.timeframe, idea.years))
    if (
        prices.empty
        or not prices.index.is_monotonic_increasing
        or prices.index.has_duplicates
    ):
        raise ValueError("Invalid price history")
    prices = prepare(prices, cfg, idea.years, load_ohlcv, frozen=pinned is not None)
    if "contract" in prices and len(prices) > 165000:
        raise MissingInputs("More than 165,000 contract bars. Select a shorter window.")
    if len(prices) > 100000 and "contract" not in prices and not idea.archive and not pinned:
        raise MissingInputs("More than 100,000 bars. Select a shorter window.")
    trace = [] if idea.repair else None
    if "contract" in prices:
        features = segments(prices, lambda part: apply_flexible(apply_all_indicators(part,cfg),cfg))
    else:
        features = apply_flexible(apply_all_indicators(prices, cfg), cfg, trace)
    costs = ExecutionCostModel(idea.spread, idea.slippage, idea.commission)
    validation = run_chronological_validation(
        features, cfg, costs, holdout_pct=idea.holdout
    )
    validation["regime_analysis"] = analyze_regime_shift(features, cfg, validation)
    validation["full"]["metrics"]["data_coverage"] = describe_coverage(
        prices, cfg.market, cfg.timeframe, idea.years
    )
    if idea.archive:
        coverage = validation["full"]["metrics"]["data_coverage"]
        coverage.update(symbol=cfg.market,archive_id=catalog(cfg.market,cfg.timeframe,idea.years)["sha256"])
    coverage = validation["full"]["metrics"]["data_coverage"]
    coverage["dataset"] = datasets.manifest(prices, cfg.market, cfg.timeframe)
    coverage["candle_quality"] = candle_quality(prices)
    coverage["original_source"] = coverage["source"]
    coverage["source"] += " · Frozen dataset " + coverage["dataset"]["id"][:12]
    if pinned:
        if coverage["dataset"] != pinned[1]["dataset"]:
            raise MissingInputs("Frozen history changed.")
        if "archive_id" in pinned[1]:
            coverage["archive_id"] = pinned[1]["archive_id"]
    if idea.repair:
        def build(patch, frame):
            variant = Idea.model_validate({**idea.model_dump(), **patch, "repair": False})
            try:
                contract = compile_idea(variant)
            except HTTPException as exc:
                raise ValueError("Unsupported change") from exc
            variant_raw = approve_strategy_contract(contract, assumptions_accepted=True)
            require_approved_strategy_contract(variant_raw)
            variant_cfg = parse_strategy_yaml(yaml.safe_dump(variant_raw, sort_keys=False))
            return segments(frame, lambda part: apply_flexible(apply_all_indicators(part, variant_cfg), variant_cfg)), variant_cfg
        try:
            repair = investigate(idea, prices, validation, list(proposals(idea, d)), costs, build, features, trace)
        except Exception:
            import logging
            logging.getLogger(__name__).exception("Repair unavailable")
            repair = dict(version=6, trials=[], conclusion="Repair unavailable. Original result preserved.")
        try:
            stats = statistical_audit.audit(prices, validation)
            json.dumps(stats, allow_nan=False)
            repair["statistics"] = stats
        except Exception:
            import logging
            logging.getLogger(__name__).exception("Statistics unavailable")
            repair.setdefault("diagnosis", []).append("Statistical check unavailable. No model result inferred.")
        plan = validation["full"]["metrics"]["sample_plan"]
        if plan["holdout_shortfall"] or plan["development_shortfall"]:
            repair.setdefault("diagnosis", []).append(plan["message"])
        validation["regime_analysis"]["repair_v1"] = repair
    if cfg.market in ("NQ", "MNQ"):
        def replay_reference(frame):
            from core.backtester_adapter import run_backtest_v2
            indicators = segments(frame, lambda part: apply_flexible(apply_all_indicators(part, cfg), cfg))
            metrics, _, _, ledger = run_backtest_v2(indicators, cfg, costs)
            return dict(num_trades=len(ledger), total_return_pct=float(metrics["total_return_pct"]),
                        drawdown_pct=float(metrics["max_drawdown_pct"]))

        report = futures_check.verify(prices, cfg.market, cfg.timeframe, coverage["dataset"]["id"],
                                      validation["full"]["trades"], replay_reference)
        futures_check.gate(validation, report)
    record = build_research_record(
        strategy_name=idea.name,
        strategy_yaml=raw,
        contract=approved,
        cfg=cfg,
        validation=validation,
    )
    record["execution_assumptions"]["holdout_start"] = str(
        validation["holdout"]["period"][0]
    )
    record["execution_assumptions"]["input"] = idea.model_dump()
    saved = snapshot(features, cfg, record["trade_records"])
    if "contract" in prices:
        saved["contract"] = prices.contract.tolist()
    saved["dataset_id"] = coverage["dataset"]["id"]
    for field in ("volume", "quote_usd"):
        if field in prices:
            saved[field] = [float(v) if pd.notna(v) else None for v in prices[field]]
    datasets.restore(record, saved)
    if len(features) > 18000:
        record["regime_analysis"]["archive_replay_gz"] = pack_replay(saved)
    else:
        record["regime_analysis"]["replay_v1"] = saved
    return record


def save(db, user, record, slots):
    # One PostgREST bulk insert is one transaction. A slot conflict rolls back both rows.
    rows = [dict(record, user_id=user.user_id)]
    if slots:
        receipt = {
            "user_id": user.user_id,
            "record_hash": slots[0],
            "strategy_name": "Free test receipt",
            "market": "",
            "timeframe": "",
            "contract_version": "trial-v1",
            "strategy_yaml": "",
            "source_text": "",
            "evidence_engine_version": "trial-v1",
            "validation_status": "usage",
            "execution_assumptions": {},
            "full_metrics": {},
            "development_metrics": {},
            "holdout_metrics": {},
            "data_bars": 0,
            "validation_passed": False,
            "regime_analysis": {},
            "trade_records": [],
        }
        rows.append({k: receipt.get(k) for k in rows[0]})
    try:
        res = requests.post(
            db.url + "/rest/v1/research_records",
            json=rows,
            timeout=20,
            headers={
                **db.public_headers,
                "Authorization": "Bearer " + user.access_token,
                "Prefer": "return=minimal",
            },
        )
        if res.status_code == 409:
            lookup = requests.get(
                db.url + "/rest/v1/research_records",
                headers={
                    **db.public_headers,
                    "Authorization": "Bearer " + user.access_token,
                },
                params={
                    "select": "user_id,record_hash",
                    "user_id": "eq." + user.user_id,
                    "record_hash": "eq." + record["record_hash"],
                    "limit": "1",
                },
                timeout=10,
            )
            lookup.raise_for_status()
            if lookup.json() == [
                {"user_id": user.user_id, "record_hash": record["record_hash"]}
            ]:
                return True
            raise HTTPException(
                409,
                "Your allowance changed in another request. Review your settings again.",
            )
        res.raise_for_status()
        return False
    except requests.RequestException:
        raise HTTPException(
            503, "Save could not be confirmed. Refresh your dashboard before retrying."
        )


@app.post("/run")
def run(body: Run, user=user_dependency, db=db_dependency):
    d = compile_idea(body.idea)
    slots = allowance(db, user)
    if digest(body.idea, d, user, slots) != body.review:
        raise HTTPException(409, "Settings or allowance changed. Review again.")
    if not capacity.acquire(blocking=False):
        raise HTTPException(429, "Engine is busy. Please retry shortly.")
    try:
        try:
            if body.attachment and not body.idea.archive:
                raise MissingInputs("Choose archive mode before attaching candles.")
            if body.idea.dataset_record:
                record = simulate(body.idea, d, pinned=pinned_history(body.idea, user, db))
            else:
                record = simulate(body.idea, d, body.attachment) if body.idea.archive else simulate(body.idea, d)
        except MissingInputs as exc:
            raise HTTPException(422, str(exc)+" No test saved.") from exc
        except Exception as exc:
            raise HTTPException(
                422, "No test saved. Check market data availability and rule settings."
            ) from exc
        if save(db, user, record, slots):
            return {"record_hash": record["record_hash"], "reused": True}
        return {
            k: record[k]
            for k in (
                "record_hash",
                "validation_status",
                "data_start",
                "data_end",
                "data_bars",
                "full_metrics",
                "holdout_metrics",
            )
        }
    finally:
        capacity.release()


def pack_replay(saved):
    raw = json.dumps(saved, separators=(",", ":"), allow_nan=False).encode()
    if len(raw) > 32_000_000:
        raise MissingInputs("Replay too large. Select a shorter window.")
    return base64.b64encode(gzip.compress(raw, compresslevel=2, mtime=0)).decode()


def unpack_replay(encoded):
    try:
        with gzip.GzipFile(fileobj=io.BytesIO(base64.b64decode(encoded, validate=True))) as f:
            raw = f.read(32_000_001)
        if len(raw) > 32_000_000:
            raise ValueError()
        return json.loads(raw)
    except Exception as exc:
        raise HTTPException(422, "Invalid archive replay.") from exc


class Replay(BaseModel):
    record_hash: str = Field(pattern=r"^[a-f0-9]{64}$")


def read_snapshot(body, user, db):
    try:
        row = db.research_record(user, body.record_hash)
    except AccessServiceError:
        raise HTTPException(404, "Saved test unavailable.")
    if row.get("user_id") != user.user_id or row.get("record_hash") != body.record_hash:
        raise HTTPException(404, "Saved test unavailable.")
    analysis = row.get("regime_analysis") or {}
    saved = (unpack_replay(analysis["archive_replay_gz"])
             if "archive_replay_gz" in analysis else analysis.get("replay_v1"))
    try:
        return row, saved, datasets.restore(row, saved)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


def pinned_history(idea, user, db):
    row, _, frame = read_snapshot(Replay(record_hash=idea.dataset_record), user, db)
    if frame is None:
        raise HTTPException(422, "This record predates versioned history.")
    coverage = row["full_metrics"]["data_coverage"]
    if (row["market"], row["timeframe"], coverage["requested_years"]) != (
            idea.market, idea.timeframe, idea.years):
        raise HTTPException(422, "Match the original market, interval and requested years.")
    return frame, coverage


@app.post("/futures-check")
def recheck_futures(body: Replay, user=user_dependency, db=db_dependency):
    """Read-only check. Never spend a test slot or overwrite a frozen report."""
    if not capacity.acquire(blocking=False):
        raise HTTPException(429, "Research service busy.")
    try:
        row, _, frame = read_snapshot(body, user, db)
        if frame is None or row.get("market") not in {"NQ","MNQ"}:
            raise HTTPException(422, "Choose a versioned NQ or MNQ test.")
        identity = row["full_metrics"]["data_coverage"]["dataset"]["id"]
        return futures_check.verify(frame, row["market"], row["timeframe"], identity,
                                    pd.DataFrame(row["trade_records"]))
    finally:
        capacity.release()


@app.post("/replay")
def replay(body: Replay, user=user_dependency, db=db_dependency):
    row, saved, frame = read_snapshot(body, user, db)
    if saved:
        result = {"snapshot": saved, "original": True}
        if frame is not None:
            result["dataset"] = row["full_metrics"]["data_coverage"]["dataset"]
        return result
    raise HTTPException(422, "No original candles saved. No replacement data used.")


class History(BaseModel):
    archive: bool = False
    attachment: str | None = Field(default=None,max_length=4100000)
    market: str = Field(max_length=30)
    timeframe: Literal["5m", "15m", "1h", "4h", "1d"]
    years: int = Field(ge=1, le=15)
    zones: Literal["strict","standard","early"] = "strict"


@app.post("/indicator-history")
def history(body: History, user=user_dependency, price_action: bool = False):
    try:
        symbol = normalize_market(body.market)
        if body.archive:
            catalog(symbol,body.timeframe,body.years)
        elif body.years > history_year_limit(body.timeframe) and not archive_path(symbol,body.timeframe):
            raise ValueError()
    except ValueError:
        raise HTTPException(422, "Check ticker and history window.")
    if not capacity.acquire(blocking=False):
        raise HTTPException(429, "Research service busy. Retry shortly.")
    try:
        frame = (load_snapshot(symbol,body.timeframe,body.years,body.attachment) if body.archive
                 else load_ohlcv(symbol, body.timeframe, body.years))
        if "contract" in frame:
            frame = frame.loc[frame.contract == frame.contract.iloc[-1]]
        origin = str(frame.attrs.get("price_source", "Yahoo Finance"))
        if not body.archive and not archive_path(symbol,body.timeframe):
            origin += " · " + source_note(symbol)
        if price_action:
            return {"rows": scan(frame.tail(2000) if body.archive else frame, body.zones), "source": origin}
        bars = frame[["close", "open", "high", "low", "volume"]].copy()
        if len(bars) < 10 or bars.close.isna().any() or (bars.close <= 0).any():
            raise ValueError()
        if not (bars.volume > 0).any():
            bars["volume"] = None
        bars.insert(0, "time", [d.isoformat() for d in bars.index])
        return {
            "label": f"{symbol} · {body.timeframe}",
            "rows": json.loads(bars.to_json(orient="values", double_precision=14)),
            "source": origin,
        }
    except Exception as e:
        raise HTTPException(422, "History unavailable. Try daily bars or a CSV.") from e
    finally:
        capacity.release()


class Sandbox(BaseModel):
    model_config = ConfigDict(extra="forbid")
    starter: int = Field(ge=0, le=3)
    market: Literal["AAPL", "MNQ","NAS100","EURUSD","XAUUSD"]
    costs: Literal[1, 2]


@lru_cache(maxsize=32)
def guest_summary(starter, market, costs, hour):
    spread, slip = {"NAS100":(1,.5),"EURUSD":(.0001,.00005),"XAUUSD":(.3,.1),"AAPL":(.01,.005),"MNQ":(.25,.25)}[market]
    item = CATALOG[starter]
    idea = Idea(
        name=item["name"],
        text=item["prompt"].replace("NAS100 long on 1h", f"{market} long on 1d"),
        market=market,
        timeframe="1d",
        years=1,
        holdout=30,
        spread=costs * spread,
        slippage=costs * slip,
        commission=0,
    )
    record = simulate(idea, compile_idea(idea))
    keys = [
        "total_return_pct",
        "profit_factor",
        "num_trades",
        "max_drawdown_pct",
        "win_rate_pct",
    ]
    return {
        "source": (record["full_metrics"]["data_coverage"]["source"] if archive_path(market,"1d") or hourly_daily(market,"1d",1) else source_note(market)),
        **({"futures_verification": record["full_metrics"]["data_coverage"]["futures_verification"]}
           if market == "MNQ" else {}),
        "dataset_id": record["full_metrics"]["data_coverage"]["dataset"]["id"],
        "equity": list(accumulate((float(t["pnl"]) for t in record["trade_records"]), initial=0.0)),
        "dates": [record["data_start"], record["data_end"]],
        "status": record["validation_status"],
        "reason": " ".join([record["full_metrics"].get("validation_reason",""),
                             *record["development_metrics"].get("diagnosis",{}).get("notes",[])[:2]]).strip(),
        "metrics": [
            {k: record[segment + "_metrics"].get(k) for k in keys}
            for segment in ["full", "development", "holdout"]
        ],
    }


@app.post("/sandbox")
def sandbox(body: Sandbox):
    # Only bounded public scenarios. No user text, database access or ledger.
    if not capacity.acquire(blocking=False):
        raise HTTPException(429, "Research service busy. Retry shortly.")
    try:
        return guest_summary(
            body.starter, body.market, body.costs, int(monotonic() // 3600)
        )
    except Exception as exc:
        raise HTTPException(422, "Daily history unavailable for this example.") from exc
    finally:
        capacity.release()



register_validation(app,user_dependency,db_dependency,capacity,unpack_replay)

# Independent of the embedded chart. A delayed reference, never an execution input.
daily_capacity = BoundedSemaphore(2)


@lru_cache(maxsize=256)
def daily_reference(market, minute):
    import yfinance as yf
    from core.history_store import validate
    frame = yf.Ticker(SYMBOLS[market]).history(period="5d", interval="1d",
                                               auto_adjust=False, timeout=8)
    frame.columns = frame.columns.str.lower()
    row = validate(frame).iloc[-1]
    return dict(day=row.name.date().isoformat(), symbol=SYMBOLS[market],
                high=float(row.high), low=float(row.low))


@app.get("/daily-range")
def daily_range(market: str):
    if market not in SYMBOLS:
        raise HTTPException(422, "Unsupported market.")
    if not daily_capacity.acquire(blocking=False):
        raise HTTPException(429, "Daily reference busy.")
    try:
        return daily_reference(market, int(monotonic() // 60))
    except Exception as exc:
        raise HTTPException(503, "Daily reference unavailable.") from exc
    finally:
        daily_capacity.release()
