"""One-contract replication of the Matrix-09 all-session sweep. Offline only."""
from pathlib import Path
import sys
import numpy as np
import pandas as pd
from smoke import candles
from scripts.mnq_sessions import NY, SESSIONS, execute
from core.execution_profile import FUTURES

def replay(x, levels, tick_dollars, fee):
    # All prices are integer cents. Convert 37.5 and 52.5 basis points to ticks.
    stop = int(np.ceil(x[0,0]*.00375))
    target = int(np.floor(x[0,0]*.00525))
    bars = x[6:]
    pnl = count = ready = 0
    for i, (_, high, low, close) in enumerate(bars[:-1]):
        if i < ready:
            continue
        hits = {d for bottom, top in levels for d, yes in
                ((1, low < bottom < close), (-1, high > top > close)) if yes}
        if len(hits) != 1:
            continue
        risk = min(stop, (100+pnl-fee)//tick_dollars)
        reward = min(target, int(np.ceil((100-pnl+fee)/tick_dollars)))
        if min(risk,reward) < 1:
            break
        j, move, _ = execute(bars,hits.pop(),i+1,risk,reward)
        pnl += int(move)*tick_dollars-fee
        count += 1
        if pnl >= 100 or pnl <= -100 or count == 2 or move > 0:
            break
        ready = j+4
    return pnl,count

def study(path):
    ticker = Path(path).name.split("=")[0]
    tick, multiplier = FUTURES[ticker]
    assert ticker in ("CL","MCL") and tick == .01
    dollars = round(tick * multiplier)
    frame = candles(path)[["open","high","low","close"]]
    frame = (frame*100).round().astype(int)
    rows = []
    for day in pd.bdate_range("2026-10-12","2026-12-18").strftime("%Y-%m-%d"):
        windows = {}
        for name,(tz,start,n) in {**SESSIONS,"bars":(NY,"09:30",30)}.items():
            idx = pd.date_range(day+" "+start,tz=tz,periods=n,freq="5min")
            if name != "bars":
                assert idx[-1] < pd.Timestamp(day+" 10:00",tz=NY)
            loc = frame.index.get_indexer(idx)
            if min(loc)<0:
                break
            block = frame.values[loc]
            if (block[:,2] > block.min(axis=1)).any() or (block[:,1] < block.max(axis=1)).any():
                break
            windows[name] = block
        else:
            x = windows.pop("bars")
            levels = [(b[:,2].min(),b[:,1].max()) for b in windows.values()]
            for scale in (1,2):
                fee = scale*(3*dollars + (5 if ticker=="CL" else 3))
                net,n = replay(x,levels,dollars,fee)
                rows.append(dict(symbol=ticker,date=day,scale=scale,cost=fee,net=net,
                                 trades=n,target=net>=100,loss=net<=-100,breach=net< -100))
    return pd.DataFrame(rows)

if __name__ == "__main__":
    report = pd.concat([study(p) for p in sys.argv[1:]])
    print(report.groupby(["symbol","scale"]).agg(days=("date","size"),trades=("trades","sum"),
          net=("net","sum"),target=("target","sum"),loss=("loss","sum"),breach=("breach","sum")))
    print(report[report.date>="2026-11-30"].groupby(["symbol","scale"]).net.sum())
