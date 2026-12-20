"""Replay a cached five-minute CL Yahoo chart through the strategy API locally."""
import json, sys
from pathlib import Path
from unittest.mock import patch
import pandas as pd
from api.main import Idea, compile_idea, simulate

def candles(path):
    data = json.loads(Path(path).read_bytes())["chart"]["result"][0]
    assert data["meta"]["dataGranularity"] == "5m" and data["meta"]["symbol"] == Path(path).name
    idx = pd.to_datetime(data["timestamp"], unit="s", utc=True)
    f = pd.DataFrame(data["indicators"]["quote"][0], index=idx)
    f = f[(idx.second == 0) & (idx.minute % 5 == 0)].dropna()
    assert f.index.is_unique and f.index.is_monotonic_increasing
    f[["open","high","low","close"]] = f[["open","high","low","close"]].round(2)
    return f

if __name__ == "__main__":
    f = candles(sys.argv[1])
    for label, rules in [("sweep","Long: sweep low; Short: sweep high"),
                         ("zones","Long: demand rejection; Short: supply rejection")]:
        idea = Idea(name=label, market="CL", timeframe="5m", years=1, holdout=30,
                    text=rules+"; Stop: 1.5 ATR14; Target: 2R; Risk: 0.5%; Account: 50000",
                    spread=.01, commission=5, slippage=.01, repair=True, paired=True,
                    zones="standard", min_weekly=3)
        assert Path(sys.argv[1]).name == "CL=F"
        with patch("api.main.load_ohlcv", return_value=f.copy()):
            r = simulate(idea,compile_idea(idea))
        a = r["regime_analysis"]["repair_v1"]
        print(label,len(f),r["data_start"],r["data_end"],a["version"],len(a["trials"]),a["conclusion"],flush=True)
        for part in ("development_metrics","holdout_metrics"):
            print(part,{k:r[part][k] for k in ("num_trades","total_return_pct","profit_factor")})
        assert a["version"] == 6 and a["trials"]
        print(a["diagnosis"][:4],flush=True)
