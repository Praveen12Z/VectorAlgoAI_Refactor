"""Build NQ outright history without fitting prices to a comparison feed."""
import argparse
from pathlib import Path
import numpy as np
import pandas as pd

from core.history_store import FIELDS, atomic_csv, validate

VERSION = "nq-outright-v1"
# CME customary US equity index roll sessions. Store explicitly, not third-Friday arithmetic.
# https://www.cmegroup.com/trading/equity-index/rolldates.html
ROLLS = {
    "2025-03-17":"NQM25", "2025-06-16":"NQU25", "2025-09-15":"NQZ25", "2025-12-15":"NQH26",
    "2026-03-16":"NQM26", "2026-06-15":"NQU26", "2026-09-14":"NQZ26", "2026-12-14":"NQH27",
    "2027-03-15":"NQM27", "2027-06-14":"NQU27", "2027-09-13":"NQZ27", "2027-12-13":"NQH28",
}
INTERVALS = ("5m","15m","1h","4h")


def sessions(index):
    if index.tz is None:
        raise ValueError("NQ bar starts require timezone offsets")
    local = index.tz_convert("America/New_York").tz_localize(None)
    return (local + pd.Timedelta(hours=6)).normalize()


def scheduled(index):
    days = sessions(index)
    if days.min() < pd.Timestamp("2025-01-01") or days.max() >= pd.Timestamp("2028-01-01"):
        raise ValueError("Date outside reviewed NQ roll calendar")
    pos = pd.to_datetime(list(ROLLS)).searchsorted(days,side="right")
    return np.array(["NQH25",*ROLLS.values()])[pos]


def check(frame):
    validate(frame)
    if not np.array_equal(frame.contract.to_numpy(),scheduled(frame.index)):
        raise ValueError("Unexpected NQ delivery month")
    quotes = frame[FIELDS[:4]].to_numpy(dtype=float)
    if not np.equal(quotes*4,np.rint(quotes*4)).all():
        raise ValueError("Off-tick NQ prices")
    if not np.isfinite(frame.volume).all():
        raise ValueError("Missing NQ volume")
    return frame


def construct(minutes, interval):
    """UTC minute opens from simultaneous outright contracts, never continuous symbols."""
    if interval not in INTERVALS or minutes.empty:
        raise ValueError("Unsupported NQ input")
    raw = minutes.copy()
    if not raw.contract.str.fullmatch(r"NQ[HMUZ][0-9]{2}",na=False).all():
        raise ValueError("Expected NQ outright symbols such as NQM25")
    if not raw.timestamp.str.contains(r"(?:Z|[+-]\d\d:\d\d)$",na=False).all():
        raise ValueError("Ambiguous minute timezone")
    raw.index = pd.DatetimeIndex(pd.to_datetime(raw.pop("timestamp"),utc=True,format="mixed"))
    if not raw.index.floor("min").equals(raw.index) or raw.reset_index().duplicated(["timestamp","contract"]).any():
        raise ValueError("Invalid minute or duplicate instrument/time")
    raw.sort_index(inplace=True)
    chosen = raw.loc[raw.contract == scheduled(raw.index)].copy()
    if chosen.empty or not sessions(raw.index).unique().equals(sessions(chosen.index).unique()):
        raise ValueError("No matching outright for an observed session")
    check(chosen)
    step = pd.Timedelta(interval)
    # Anchor buckets to the local 18:00 session start, including DST changes.
    starts = (sessions(chosen.index) - pd.Timedelta(hours=6)).tz_localize("America/New_York").tz_convert("UTC")
    local = chosen.index.tz_convert("America/New_York")
    if ((local.hour==17) | (sessions(chosen.index).dayofweek>=5)).any():
        raise ValueError("Unexpected NQ session time")
    bucket = starts + ((chosen.index-starts)//step)*step
    bars = chosen.groupby(bucket,sort=True).agg(dict(open="first",high="max",low="min",
                                                     close="last",volume="sum",contract="first"))
    bars.index.name = "timestamp"
    # No trading across a missing contract month or incomplete outgoing roll session.
    traded = sessions(chosen.index)
    for day in pd.to_datetime(list(ROLLS)):
        if traded[0] < day <= traded[-1]:
            end = (day-pd.Timedelta(days=3)+pd.Timedelta(hours=16,minutes=59)).tz_localize("America/New_York")
            if end not in chosen.index or day not in traded:
                raise ValueError("Incomplete NQ roll boundary")
    return check(bars)


def segments(frame, transform):
    if "contract" not in frame:
        return transform(frame)
    pieces = frame.groupby(frame.contract.ne(frame.contract.shift()).cumsum(),sort=False)
    return pd.concat([transform(part.copy()) for _,part in pieces])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("minutes",type=Path)
    cli.add_argument("interval",choices=INTERVALS)
    cli.add_argument("directory",type=Path)
    args = cli.parse_args()
    output = args.directory / f"NQ_{args.interval}.csv"
    if output.exists():
        cli.error("Choose a new directory to preserve the previous version")
    atomic_csv(output,construct(pd.read_csv(args.minutes,float_precision="round_trip"),args.interval))
