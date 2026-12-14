"""Offline ^NDX validation. Supply saved Yahoo chart JSON for 5m, then 15m."""
import json
import sys
from pathlib import Path
from typing import Literal
from unittest.mock import patch

import numpy as np
import pandas as pd

from api.main import Idea, compile_idea, simulate
from scripts.repair_intraday import CASES


class ReplayIdea(Idea):
    timeframe: Literal["5m", "15m"]


def read(path, interval):
    data = json.loads(Path(path).read_bytes())["chart"]["result"][0]
    meta = data["meta"]
    if meta["symbol"] != "^NDX" or meta["dataGranularity"] != interval:
        raise ValueError("Wrong symbol or resolution")
    index = pd.to_datetime(data["timestamp"], unit="s", utc=True)
    if not index.is_unique or not index.is_monotonic_increasing:
        raise ValueError("Duplicate or unordered timestamps")
    return pd.DataFrame(data["indicators"]["quote"][0], index=index)[["open","high","low","close"]]


def matched(raw, start, end):
    frames = []
    for minutes, data in zip((5, 15), raw):
        # Fixed US cash calendar for these windows only.
        expected = []
        for date in pd.bdate_range(start, end):
            day = date.strftime("%Y-%m-%d")
            if day == "2026-11-26":
                continue
            duration = 210 if day == "2026-11-27" else 390
            expected.extend(pd.date_range(day+" 09:30", periods=duration//minutes,
                                          freq=f"{minutes}min", tz="America/New_York"))
        frame = data.reindex(pd.DatetimeIndex(expected).tz_convert("UTC"))
        if (not np.isfinite(frame.values).all() or (frame.values <= 0).any()
                or (frame.high < frame.max(axis=1)).any() or (frame.low > frame.min(axis=1)).any()):
            raise ValueError("Missing or invalid regular-session candle")
        frames.append(frame)
    agg = frames[0].resample("15min").agg(dict(open="first", high="max", low="min", close="last")).dropna()
    pd.testing.assert_frame_equal(agg, frames[1], check_exact=True, check_freq=False)
    # Trim only the prefix to align the 70/30 boundary exactly.
    skip = len(frames[1]) % 10
    return frames[0].iloc[3*skip:], frames[1].iloc[skip:]


def replay(frame, tf, label, rules):
    idea = ReplayIdea(name=label, market="NAS100", timeframe=tf, years=1, holdout=30,
                      text=rules+"; Stop: 1.5 ATR14; Target: 2R; Risk: 0.5%; Account: 25000",
                      spread=1, slippage=.5, commission=0, paired=True, repair=True,
                      zones="standard", min_weekly=3)
    with patch("api.main.Idea", ReplayIdea), patch("api.main.load_ohlcv", return_value=frame.copy()) as loader, \
            patch("api.main.describe_coverage", return_value={"source":"offline ^NDX"}):
        result = simulate(idea, compile_idea(idea))
        loader.assert_called_once()
    report = result["regime_analysis"]["repair_v1"]
    if report["version"] != 5 or not report.get("paired"):
        raise RuntimeError(report["conclusion"])
    split = result["execution_assumptions"]["holdout_start"]
    if pd.Timestamp(split) != frame.index[7*len(frame)//10]:
        raise ValueError(f"Unexpected split {split}")
    return dict(case=label, interval=tf, start=str(frame.index[0]), end=str(frame.index[-1]),
                bars=len(frame), split=split, development=result["development_metrics"],
                later=result["holdout_metrics"], report=report)


def run(raw):
    for dates in [("2026-09-21","2026-10-30"), ("2026-11-06","2026-12-11")]:
        for tf, frame in zip(("5m","15m"), matched(raw, *dates)):
            for label, rules in CASES:
                original = replay(frame, tf, label, rules)
                changed = frame.copy()
                changed.iloc[7*len(frame)//10:] *= 1.05
                control = replay(changed, tf, label, rules)
                for key in ("trials","selected","diagnosis"):
                    if original["report"].get(key) != control["report"].get(key):
                        raise RuntimeError(f"Holdout affected {key}")
                yield original


if __name__ == "__main__":
    for row in run([read(sys.argv[1],"5m"), read(sys.argv[2],"15m")]):
        print(json.dumps(row, allow_nan=False), flush=True)
