"""One immutable candle version per saved research record, committed atomically."""
from hashlib import sha256
import json

import numpy as np
import pandas as pd

from core.history_store import fingerprint, validate

SCHEMA = "candles-v1"


def manifest(frame, market, timeframe):
    validate(frame)
    if "quote_usd" in frame and (
        not np.isfinite(frame.quote_usd).all() or (frame.quote_usd <= 0).any()
    ):
        raise ValueError("Invalid conversion prices.")
    meta = dict(schema=SCHEMA, market=market, timeframe=timeframe,
                timezone=str(frame.index.tz) if frame.index.tz else None,
                bars=len(frame), first=frame.index[0].isoformat(),
                last=frame.index[-1].isoformat(), history_sha256=fingerprint(frame))
    if "contract" in frame:
        from core.nq_contracts import check, VERSION
        if market != "NQ":
            raise ValueError("Unexpected contract mapping")
        check(frame)
        meta.update(construction=VERSION,contract_sha256=sha256(
            "\n".join(frame.contract).encode()).hexdigest())
    identity = json.dumps(meta, sort_keys=True, separators=(",", ":")).encode()
    return dict(meta, id=sha256(identity).hexdigest())


def restore(row, snap):
    """Return None only for legacy records. Never substitute newer candles."""
    coverage = (row.get("full_metrics") or {}).get("data_coverage") or {}
    if "dataset" not in coverage and "dataset_id" not in (snap or {}):
        return None
    try:
        version = coverage["dataset"]
        if not snap or snap["dataset_id"] != version["id"]:
            raise ValueError()
        frame = pd.DataFrame(snap["bars"], columns=["timestamp","open","high","low","close"])
        zone = version["timezone"]
        index = pd.DatetimeIndex(pd.to_datetime(frame.pop("timestamp"), format="mixed",
                                                utc=zone is not None))
        frame.index = index.tz_convert(zone) if zone else index
        for field in ("volume", "quote_usd"):
            if field in snap:
                frame[field] = np.asarray(snap[field], dtype=float)
        if "contract" in snap:
            if not isinstance(snap["contract"],list):
                raise ValueError()
            frame["contract"] = snap["contract"]
        if (len(frame) != row["data_bars"]
                or coverage["history_sha256"] != version["history_sha256"]
                or manifest(frame, row["market"], row["timeframe"]) != version):
            raise ValueError()
        frame.attrs["price_source"] = coverage["original_source"]
        return frame
    except Exception as exc:
        raise ValueError("Saved dataset failed integrity verification.") from exc
