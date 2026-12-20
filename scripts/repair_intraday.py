"""Offline v6 regression. Input CSV is timestamp (UTC Unix seconds), open, high, low, close without headers."""
import json
import sys
from unittest.mock import patch

import pandas as pd

from api.main import Idea, compile_idea, simulate

CASES = (
    ("zones", "Long: demand rejection; Short: supply rejection"),
    ("momentum", "Long: close > EMA20 and RSI14 > 70; Short: close < EMA20 and RSI14 < 30"),
    ("channel", "Long: close > highest20 and RSI14 > 65; Short: close < lowest20 and RSI14 < 35"),
)


def run(path):
    frame = pd.read_csv(path, names=["timestamp","open","high","low","close"], index_col=0)
    frame.index = pd.to_datetime(frame.index, unit="s", utc=True)
    if not frame.index.is_unique or not frame.index.is_monotonic_increasing:
        raise ValueError("Supply unique candles in increasing order")
    steps = frame.index.to_series().diff().dropna()
    intervals = {pd.Timedelta(t): t for t in ("5min","15min","1h","4h")}
    if steps.empty or steps.mode().iloc[0] not in intervals:
        raise ValueError("Expected five-minute, fifteen-minute, hourly or four-hour bars")
    timeframe = intervals[steps.mode().iloc[0]].replace("min", "m")
    for label, rules in CASES:
        idea = Idea(name=label, market="NAS100", timeframe=timeframe, years=1 if timeframe.endswith("m") else 2, holdout=30,
                    text=rules+"; Stop: 1.5 ATR14; Target: 2R; Risk: 0.5%; Account: 25000",
                    spread=1, slippage=.5, commission=0, paired=True, repair=True,
                    zones="standard", min_weekly=3)
        with patch("api.main.load_ohlcv",return_value=frame.copy()) as loader:
            result = simulate(idea,compile_idea(idea))
            loader.assert_called_once()
        report = result["regime_analysis"]["repair_v1"]
        if report["version"] != 6 or not report.get("paired"):
            raise RuntimeError(report["conclusion"])
        yield dict(case=label, timeframe=timeframe, start=str(frame.index[0]), end=str(frame.index[-1]),
                   bars=len(frame), development=result["development_metrics"], report=report)


if __name__=="__main__":
    for result in run(sys.argv[1]):
        print(json.dumps(result, allow_nan=False))
