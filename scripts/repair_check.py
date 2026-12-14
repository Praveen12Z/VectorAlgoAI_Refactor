"""Offline smoke check. Run from repo root with python -m scripts.repair_check PATH_TO_DAILY_CSVS."""
import json
from pathlib import Path
import sys
from unittest.mock import patch

import pandas as pd
from api.main import Idea, compile_idea, simulate

CASES = (
    ("rsi", "Long: close > EMA20 and RSI14 > 70; Short: close < EMA20 and RSI14 < 30"),
    ("direction", "Long: close > open; Short: close < open"),
    ("trend", "Long: close > EMA20; Short: close < EMA20"),
    ("demand", "Long: demand rejection; Short: supply rejection"),
)


def run(folder):
    for market, spread, slip, fee in (("MNQ", .25, .25, 1.5), ("AAPL", .01, .005, 0)):
        frame = pd.read_csv(folder / f"{market}_1d_1y_yf.csv", parse_dates=["timestamp"], index_col="timestamp")
        for label, rules in CASES:
            idea = Idea(name=label, market=market, timeframe="1d", years=1, holdout=30,
                        text=rules+"; Stop: 0.5 ATR14; Target: 2R; Risk: 0.5%; Account: 100000",
                        spread=spread, slippage=slip, commission=fee, repair=True, paired=True, zones="standard")
            with patch("api.main.load_ohlcv",return_value=frame.copy()):
                r=simulate(idea,compile_idea(idea))
            report=r["regime_analysis"]["repair_v1"]
            if report["version"] != 5 or "unavailable" in report["conclusion"]:
                raise RuntimeError(report["conclusion"])
            yield dict(market=market,case=label,bars=len(frame),start=str(frame.index[0]),
                       end=str(frame.index[-1]),development=r["development_metrics"]["num_trades"],
                       holdout=r["holdout_metrics"]["num_trades"],report=report)


if __name__=="__main__":
    for result in run(Path(sys.argv[1])):
        print(json.dumps(result,allow_nan=False))
