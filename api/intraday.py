"""Opt-in historical snapshots. Never replace a requested feed with another."""
import base64
import gzip
import hashlib
import io
import json
from pathlib import Path
import tempfile

import pandas as pd
import requests

from core.execution_profile import MissingInputs
from core.history_store import validate

INDEX = json.loads(Path(__file__).with_name("intraday.json").read_text(encoding="utf-8"))
BASE = "https://huggingface.co/datasets/Yllvar/fx-historical-data/resolve/4e694887c7f63d7e2c15a66aeebc4f45450cb381/"


def catalog(market, timeframe, years):
    meta = INDEX.get(f"{market}_{timeframe}")
    if not meta or str(years) not in meta["windows"]:
        raise MissingInputs("This archive has no matching window.")
    return meta


def remote(meta, timeframe):
    digest = meta["upstream"]
    path = Path(tempfile.gettempdir()) / ("va-" + digest + ".parquet")
    if not path.exists() or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        with requests.get(BASE + meta["remote"], stream=True, timeout=(18,32)) as response:
            response.raise_for_status()
            buf = bytearray()
            for chunk in response.iter_content(131072):
                buf.extend(chunk)
                if len(buf) > 9000000:
                    raise ValueError("Unexpected source size")
        if hashlib.sha256(buf).hexdigest() != digest:
            raise ValueError("Source changed")
        with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as tmp:
            tmp.write(buf)
        Path(tmp.name).replace(path)
    frame = pd.read_parquet(path,engine="pyarrow",use_threads=False).set_index("Time")
    frame.columns = frame.columns.str.lower()
    frame = frame[["open","high","low","close","volume"]]
    if timeframe == "4h":
        frame = frame[frame.index > frame.index[-1]-pd.DateOffset(years=10)]
        frame = frame.resample("4h").agg(dict(open="first",high="max",low="min",close="last",volume="sum")).dropna().iloc[1:-1]
    frame.index.name = "timestamp"
    return frame.tail(meta["rows"])


def load_snapshot(market, timeframe, years, encoded=None):
    meta = catalog(market,timeframe,years)
    try:
        if encoded:
            data = base64.b64decode(encoded, validate=True)
            if len(data) != meta["bytes"] or hashlib.sha256(data).hexdigest() != meta["sha256"]:
                raise MissingInputs("The archive does not match the reviewed instrument and interval.")
            df = pd.read_csv(io.BytesIO(gzip.decompress(data)), float_precision="round_trip")
            df.index = pd.DatetimeIndex(pd.to_datetime(df.pop("timestamp"),utc=True),name="timestamp")
        elif meta.get("file_required"):
            raise MissingInputs("Select the matching verified .csv.gz from the research pack.")
        else:
            df = remote(meta,timeframe)
        validate(df)
        if (len(df)!=meta["rows"] or df.index[-1].date().isoformat()!=meta["end"]
                or (df.index.to_series().diff()<pd.Timedelta(timeframe)).any()):
            raise ValueError("Archive index changed")
        df = df.loc[df.index > df.index[-1]-pd.DateOffset(years=years)].copy()
        if len(df) != meta["windows"][str(years)]:
            raise ValueError("Archive window changed")
        df.attrs["price_source"] = f"Historical archive {market} · {meta['source']} · {meta['notice']}"
        return df
    except MissingInputs:
        raise
    except Exception as exc:
        raise MissingInputs("Archive unavailable. Attach the matching research pack file and retry.") from exc
