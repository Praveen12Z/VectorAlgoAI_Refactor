"""Server-managed, pre-approved historical snapshots. Never splice providers."""
import hashlib
import os
from pathlib import Path
import tempfile

import numpy as np
import pandas as pd

from core.market_catalog import normalize_market

FIELDS = ["open","high","low","close","volume"]


def archive_path(symbol, timeframe):
    root = os.getenv("VA_HISTORY_DIR")
    if not root or timeframe not in {"5m","15m","1h","4h","1d"}:
        return None
    path = Path(root) / f"{normalize_market(symbol)}_{timeframe}.csv"
    return path if path.is_file() else None


def validate(df):
    if df.empty or df.index.hasnans or df.index.has_duplicates or not df.index.is_monotonic_increasing:
        raise ValueError("History requires unique, increasing timestamps")
    prices = df[FIELDS[:4]].to_numpy(dtype=float)
    if not np.isfinite(prices).all() or (prices <= 0).any():
        raise ValueError("Nonpositive or missing price")
    if (df.high < df[["open","close","low"]].max(axis=1)).any() or (
        df.low > df[["open","close","high"]].min(axis=1)).any():
        raise ValueError("Invalid candle range")
    if "volume" in df and ((df.volume < 0).any() or np.isinf(df.volume).any()):
        raise ValueError("Invalid volume")
    return df


def read_archive(path, timeframe, years):
    fields = ["timestamp", *FIELDS]
    if Path(path).name.startswith("NQ_") and "contract" in pd.read_csv(path,nrows=0).columns:
        fields.append("contract")
    df = pd.read_csv(path, float_precision="round_trip", usecols=fields)
    times = df.pop("timestamp").astype(str)
    if not times.str.contains(r"(?:Z|[+-]\d\d:\d\d)$").all():
        raise ValueError("Archive requires timezone offsets")
    df.index = pd.DatetimeIndex(pd.to_datetime(times,utc=True), name="timestamp")
    validate(df)
    duration = pd.Timedelta(timeframe)
    if (df.index.to_series().diff() < duration).any():
        raise ValueError("Overlapping archive bars")
    df = df[df.index + duration <= pd.Timestamp.now(tz="UTC")]
    if df.empty:
        raise ValueError("No completed candles")
    df = df.loc[df.index > df.index[-1]-pd.DateOffset(years=years)].copy()
    df.attrs["price_source"] = f"Historical archive {path.name} ending {df.index[-1].date()}"
    if "contract" in df:
        from core.nq_contracts import check, VERSION
        check(df)
        df.attrs["price_source"] += " · " + VERSION + " · unadjusted, scheduled rolls"
    return df


def fingerprint(df):
    cols = [k for k in FIELDS+["quote_usd"] if k in df]
    canonical = df[cols].astype(float).to_csv(float_format="%.17g",lineterminator="\n",index_label="timestamp")
    return hashlib.sha256(canonical.encode()).hexdigest()


def atomic_csv(path, df):
    path = Path(path)
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as tmp:
        name = tmp.name
    try:
        df.to_csv(name,index_label="timestamp")
        os.replace(name,path)
    finally:
        Path(name).unlink(missing_ok=True)


def extend_intraday(old, recent):
    """Keep up to two years from overlapping downloads for one provider and ticker.

    Prefer revisions from the new window. Never bridge a missing refresh window or
    combine different adjustment regimes. No new prices are generated.
    """
    if old.empty:
        return recent
    if recent.index[-1] < old.index[-1]:
        raise ValueError("Price feed regressed. Refresh before testing.")
    shared = old.index.intersection(recent.index)
    if len(shared) < 2:
        return recent
    # Reject a changed historical basis, e.g. a stock split or a rebased series.
    anchor = shared[:min(10,len(shared))]
    if not np.allclose(old.loc[anchor,"close"],recent.loc[anchor,"close"],rtol=1e-6,atol=0):
        return recent
    prior = old.loc[(old.index < recent.index[0]) &
                    (old.index > recent.index[-1]-pd.DateOffset(years=2))]
    return validate(pd.concat([prior,recent])) if len(prior) else recent


def requested_window(df, timeframe, years):
    if timeframe not in ("5m","15m"):
        return df
    subset = df.loc[df.index > df.index[-1]-pd.DateOffset(years=years)].copy()
    if subset.index[-1]-subset.index[0] > pd.Timedelta(days=60):
        subset.attrs["price_source"] = "Yahoo Finance rolling history"
    return subset
