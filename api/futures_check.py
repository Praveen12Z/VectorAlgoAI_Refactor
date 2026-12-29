"""Diagnostic OHLC comparison. Never splice reference prices into saved evidence."""
from functools import lru_cache
from hashlib import sha256
import io
import json
import os
import re
from pathlib import Path

import numpy as np
import pandas as pd
import requests

from core.history_store import validate

REVISION = "60abd3fb6369c6ce0b6a4a65b0f2562fc96b1264"
BASE = f"https://raw.githubusercontent.com/axb0306/cme-futures-ohlc/{REVISION}/"
PINS = json.loads(Path(__file__).with_name("futures_reference.json").read_text())
LABEL = {"5m":"5min", "15m":"15min", "1h":"1h", "4h":"4h", "1d":"daily"}
OHLC = ["open","high","low","close"]
SOURCE = "TopstepX via axb0306 (historical)"
LIMIT = 2_000_000


def times(index, frame):
    if frame == "1d":
        # Vendor day labels only, not a claim that the session boundaries agree.
        return pd.DatetimeIndex(index.date, tz="UTC")
    if index.tz is None:
        raise ValueError("Missing timezone")
    return index.tz_convert("UTC")


def parse(raw, digest):
    if sha256(raw).hexdigest() != digest:
        raise ValueError("Reference checksum changed")
    df = pd.read_csv(io.BytesIO(raw), float_precision="round_trip")
    df.index = pd.to_datetime(df.pop("datetime"), utc=True, format="mixed")
    if not np.isfinite(df.volume).all():
        raise ValueError("Missing reference volume")
    return validate(df)


@lru_cache(maxsize=10)
def historical(name):
    with requests.get(BASE + name.split("_")[0] + "/" + name, timeout=(5,10),
                      allow_redirects=False, stream=True) as response:
        if response.status_code != 200:
            raise ValueError("Historical reference unavailable")
        raw = bytearray()
        for block in response.iter_content(65536):
            raw.extend(block)
            if len(raw) > LIMIT:
                raise ValueError("Oversized reference")
    # Final observation may have been forming at capture.
    return parse(raw, PINS[name]).iloc[:-1]


def managed(root, market, frame, identity):
    # Read-only operator directory. Never accept a path or a contract assertion from clients.
    base = Path(root)
    name = f"{market}_{frame}"
    meta = json.loads((base / (name+".json")).read_text())
    if (meta["market"] != market or meta["timeframe"] != frame
            or meta["provider"] not in {"Databento","IBKR","CME","WealthCharts"}
            or meta["independent"] is not True or meta["closed_only"] is not True):
        raise ValueError("Unapproved source")
    path = base / (name+".csv")
    if path.stat().st_size > 64_000_000:
        raise ValueError("Oversized reference")
    df = parse(path.read_bytes(),meta["sha256"])
    if not df.contract.str.fullmatch(market+r"[HMUZ][0-9]{2}",na=False).all():
        raise ValueError("Invalid reference contract")
    # Primary instrument mapping needs its own review, bound to this exact frozen version.
    confirmed = (isinstance(identity,str) and re.fullmatch("[0-9a-f]{64}",identity) is not None and
                 meta.get("reviewed_dataset_id") == identity and
                 meta.get("same_session_and_rolls") is True and "primary_contract" in df and
                 df.primary_contract.str.fullmatch(market+r"[HMUZ][0-9]{2}",na=False).all())
    return df, meta["provider"], meta["sha256"], confirmed


def exposure(index, trades, bad, gaps):
    """Window from signal through exit. Does not infer counterfactual fills."""
    if len(trades) == 0:
        return 0, []
    start = pd.to_datetime(trades["signal_time"],utc=True)
    end = pd.to_datetime(trades["exit_time"],utc=True)
    if start.isna().any() or end.isna().any() or (end < start).any():
        raise ValueError("Missing trade window")
    times_bad = index[bad].union(gaps).sort_values()
    hit = times_bad.searchsorted(end,side="right") > times_bad.searchsorted(start)
    return int(hit.sum()), (np.flatnonzero(hit)[:20]+1).tolist()


def compare(prices, ref, frame, trades, confirmed):
    idx, other = times(prices.index,frame), times(ref.index,frame)
    if not idx.is_unique or not other.is_unique:
        raise ValueError("Duplicate aligned timestamps")
    where = other.get_indexer(idx)
    hit = where >= 0
    missing = (idx >= other[0]) & (idx <= other[-1]) & ~hit
    extra = other[(other >= idx[0]) & (other <= idx[-1])].difference(idx)
    positions = np.flatnonzero(hit)
    left = prices[OHLC].to_numpy(dtype=float)[hit]
    right = ref[OHLC].to_numpy(dtype=float)[where[hit]]
    offset = left - right
    diff = np.abs(offset)
    different = (diff > 1e-8).any(axis=1)
    off_tick = (np.abs(np.vstack([left,right])*4-np.rint(np.vstack([left,right])*4)) > 1e-7)
    invalid = off_tick.reshape(2,len(left),4).any(axis=(0,2))
    bad = np.zeros(len(idx),dtype=bool)
    wrong_month = np.zeros(len(left),dtype=bool)
    if confirmed:
        aligned = ref.iloc[where[hit]]
        wrong_month = (aligned.contract != aligned.primary_contract).to_numpy()
        if "contract" in prices:
            wrong_month |= aligned.contract.to_numpy() != prices.contract.to_numpy()[hit]
    bad[hit] = different | invalid | wrong_month
    count, sample = exposure(idx,trades,bad,extra)
    unchecked, _ = exposure(idx,trades,~hit,pd.DatetimeIndex([],tz="UTC"))
    complete = bool(hit.all() and not len(extra))
    exact = bool(complete and not bad.any() and confirmed)
    status = ("verified" if exact else "no overlap" if not hit.any() else
              "review" if bad.any() or len(extra) or missing.any() else
              "partial" if not complete else "contract unconfirmed")
    result = dict(status=status, verified=exact, matched=len(left),
                  identical=int((~different & ~invalid).sum()), different=int(different.sum()),
                  off_tick=int(invalid.sum()), reference_missing=int(missing.sum()),
                  outside=int((~hit & ~missing).sum()), primary_missing=len(extra),
                  coverage_pct=round(100*len(left)/len(idx),4),
                  exposed_trades=count, exposed_trade_numbers=sample, uncovered_trades=unchecked,
                  first_reference=other[0].isoformat(), last_reference=other[-1].isoformat(),
                  field_differences=dict(zip(OHLC,(diff>1e-8).sum(axis=0).tolist())),
                  contract_mismatches=int(wrong_month.sum()) if confirmed else None,
                  contract_confirmed=bool(confirmed and not wrong_month.any()))
    uniform = different & (np.ptp(offset,axis=1)<1e-8)
    result["uniform_offsets"] = int(uniform.sum())
    if uniform.any():
        top = pd.Series(offset[uniform,0]).value_counts().head(3)
        result["common_offsets"] = [dict(points=float(k),bars=int(v)) for k,v in top.items()]
    if different.any():
        i,j = np.unravel_index(diff.argmax(),diff.shape)
        result.update(worst_time=idx[positions[i]].isoformat(), worst_field=OHLC[j],
                      max_ticks=float(diff[i,j]*4))
    if "contract" in ref:
        rolls = other[ref.contract.ne(ref.contract.shift()).to_numpy()][1:]
        rolls = rolls[(rolls >= idx[0]) & (rolls <= idx[-1])]
        result["rolls"] = len(rolls)
        result["disputed_roll_bars"] = int(idx[bad].isin(rolls).sum())
    return result, where, complete


def verify(prices, market, frame, identity, trades, replay=None):
    report = dict(method="futures-ohlc-v1", market=market, timeframe=frame,
                  dataset_id=identity, bars=len(prices), verified=False,
                  status="unavailable", source=SOURCE, trades=len(trades))
    legacy = market=="NQ" and "TGT Analytics" in str(prices.attrs.get("price_source",""))
    if legacy:
        report["construction"]="legacy-adjusted-risk"
    if market not in {"NQ","MNQ"} or frame not in LABEL:
        return report
    try:
        root = os.getenv("VA_FUTURES_REFERENCE_DIR")
        if root:
            report["source"] = "Managed reference"
            ref, source, digest, confirmed = managed(root,market,frame,identity)
            report.update(source=source, reference_sha256=digest)
        else:
            # Provider 4h boundaries differ from the research archive. Only use
            # complete sets of four provider hours at the primary UTC boundary.
            interval = "1h" if frame == "4h" else LABEL[frame]
            name = next(n for n in PINS if n.startswith(f"{market}_{interval}_"))
            end = pd.to_datetime(name[-12:-4],format="%Y%m%d",utc=True)+pd.Timedelta(days=1)
            start = pd.to_datetime(name.split("_")[2],format="%Y%m%d",utc=True)
            index = times(prices.index,frame)
            report.update(reference_sha256=PINS[name], reference_file=name,
                          available_through=name[-12:-4])
            if index[0] >= end or index[-1] < start:
                report.update(status="no overlap", matched=0, identical=0, outside=len(index),
                              uncovered_trades=len(trades), coverage_pct=0.0)
                return report
            ref,confirmed = historical(name),False
            if frame == "4h":
                grouped = ref.resample("4h",origin=index[0])
                ref = grouped.agg(dict(open="first",high="max",low="min",close="last",volume="sum"))
                ref = ref[grouped.size()==4]
                report["aggregation"] = "four complete reference hours"
                if ref.empty:
                    return report
        if market == "NQ" and "contract" not in prices:
            confirmed = False
        if legacy:
            if not root and frame=="1h":
                from api.nq_audit import attribution
                report["attribution"] = attribution(prices,ref)
        result, where, complete = compare(prices,ref,frame,trades,confirmed)
        report.update(result)
        if result["contract_confirmed"] and complete and replay and not result["off_tick"]:
            aligned = ref.iloc[where][OHLC+["volume"]].copy()
            aligned.index = prices.index
            if "contract" in prices:
                aligned["contract"] = prices.contract
            try:
                report["reference_performance"] = replay(aligned)
            except Exception:
                report.update(verified=False,status="replay unavailable")
    except Exception as exc:
        # Keep network locations, paths and raw input out of returned evidence.
        report.update(verified=False,status="unavailable",failure=type(exc).__name__)
    return report


def summary(r):
    text = f"Futures data {r['status']} · {r['source']}"
    if r.get("construction")=="legacy-adjusted-risk":
        text += " · legacy NQ, adjustment risk, exploratory only"
    if "attribution" in r:
        a = r["attribution"]
        text += f" · {a['parallel']} parallel shifts, {a['roll_window']} in roll windows, {a['other']} other bars"
    if "matched" in r:
        text += f" · {r['matched']:,}/{r['bars']:,} bars compared"
    if r.get("matched"):
        text += (f" · {r['different']:,} OHLC differences, {r['reference_missing']:,} gaps in reference, "
                 f"{r['primary_missing']:,} gaps in primary · {r['exposed_trades']} trades intersect discrepancies")
        if r.get("uniform_offsets") and "attribution" not in r:
            text += f" · {r['uniform_offsets']:,} uniform shifts (check adjustment or rollover)"
        if r.get("exposed_trade_numbers"):
            text += " (first trade numbers " + ", ".join(map(str,r["exposed_trade_numbers"][:5])) + ")"
    if "uncovered_trades" in r:
        text += f" · {r['uncovered_trades']} trades outside matched coverage"
    if r.get("available_through"):
        text += " · reference ends "+str(pd.Timestamp(r["available_through"]).date())
    if r.get("reference_performance"):
        result = r["reference_performance"]
        text += f" · independent rerun {result['num_trades']} trades, {result['total_return_pct']:.2f}% net"
    if r.get("contract_mismatches"):
        text += f" · {r['contract_mismatches']} contract-month mismatches"
    if r.get("worst_time"):
        text += f" · largest gap {r['max_ticks']:,.2f} ticks on {r['worst_field']} at {r['worst_time']}"
    if not r.get("contract_confirmed"):
        text += " · contract rolls and sessions unconfirmed"
    return text


def gate(validation, report):
    metrics = validation["full"]["metrics"]
    coverage = metrics["data_coverage"]
    coverage["futures_verification"] = report
    replay = report.get("reference_performance")
    if replay and (replay["num_trades"] != metrics["num_trades"] or
                   abs(replay["total_return_pct"]-metrics["total_return_pct"]) > 1e-8 or
                   abs(replay["drawdown_pct"]-metrics["max_drawdown_pct"]) > 1e-8):
        report["performance_changed"] = True
        report.update(status="performance differs",verified=False)
    coverage["source"] += " · " + summary(report)
    if report["verified"]:
        return
    report["original_status"] = validation["status"]
    if validation["passed"]:
        validation.update(passed=False,status="FUTURES DATA UNVERIFIED")
        metrics.update(oos_passed=False,validation_status=validation["status"])
    metrics["validation_reason"] = ("Independent futures verification incomplete. " +
                                    metrics.get("validation_reason",""))
    if metrics.get("grade") in ("A","B","A+","B+"):
        report["original_grade"] = metrics["grade"]
        metrics["grade"] = "UNVERIFIED"
