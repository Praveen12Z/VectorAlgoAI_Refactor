"""Five-minute research with one shared dollar budget and normalized synthetic exposure."""
import hashlib
import json
from pathlib import Path
import sys
import pandas as pd
import numpy as np

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parent/"MNQ-07"))
from study import NY,signals,exit_trade

# Price change in source units worth $1 on the simulated position.
SPEC={
"6E":("EURUSD",.00005),"6B":("GBPUSD",.0001),"6J":("USDJPY",.0000005),
"6S":("USDCHF",.00005),"6C":("USDCAD",.00005),"6A":("AUDUSD",.00005),
"6N":("NZDUSD",.00005),"GC":("Gold",.1),"SI":("Silver",.005),
"HG":("Copper",.0005),"PL":("Platinum",.1),"PA":("Palladium",.1),
"CL":("WTI",.01),"BZ":("Brent",.01),"NG":("Natural gas",.001),
"HO":("Heating oil",.001),"RB":("Gasoline",.001),"ZC":("Corn",.25),
"ZW":("Wheat",.25),"ZS":("Soybeans",.25),"KC":("Coffee",.05),
"CC":("Cocoa",1),"SB":("Sugar",.01),"CT":("Cotton",.01),
"LE":("Live cattle",.025),"HE":("Lean hogs",.025)}
DATES=pd.bdate_range("2026-10-12","2026-12-18").strftime("%Y-%m-%d")


def window(s):
    if s in ("ZC","ZW","ZS"):
        return [(360,525),(570,860)]
    if s in ("LE","HE"):
        return [(570,845)]
    if s in ("KC","SB","CC","CT"):
        return [(300,780)]
    if s in ("PA","HO","RB","BZ"):
        return [(480,960)]
    return [(120,960)]


def load(path,s):
    raw=(Path(path)/s).read_bytes()
    r=json.loads(raw)["chart"]["result"][0]
    assert r["meta"]["symbol"]==s+"=F" and r["meta"]["dataGranularity"]=="5m"
    frame=pd.DataFrame(r["indicators"]["quote"][0],index=pd.to_datetime(
        r["timestamp"],unit="s",utc=True).tz_convert(NY))
    assert frame.index.is_unique and frame.index.is_monotonic_increasing
    frame=frame[["open","high","low","close","volume"]]
    minutes=np.concatenate([np.arange(a,b,5) for a,b in window(s)])
    data={}
    for day in DATES:
        values=frame.reindex(pd.Timestamp(day,tz=NY)+pd.to_timedelta(minutes,unit="min")).values
        x,v=values[:,:4],values[:,4]
        if (not np.isfinite(values).all() or (x<=0).any() or (v<0).any() or
            (v>0).mean()<.8 or (x.max(axis=1)!=x[:,1]).any() or (x.min(axis=1)!=x[:,2]).any()):
            continue
        x=x.round({"6J":7,"6E":5,"6C":5,"6A":5,"6S":5,"6N":5,"6B":4,"HG":4,"HO":4,"RB":4}.get(s,3))
        events=[(minutes[i+1],s,i+1,side) for i,side,kind in signals(x,v)
                if kind=="breakout" and minutes[i+1]-minutes[i]==5 and v[i]>0]
        data[day]=(x,minutes,events)
    return data,hashlib.sha256(raw).hexdigest()


def replay(markets,fee=3):
    daily=[]
    log=[]
    for day in DATES:
        available={s:m[day] for s,m in markets.items() if day in m}
        if not available:
            continue
        pnl=n=0
        ready=0
        for time,s,i,side in sorted(ev for _,_,events in available.values() for ev in events):
            if time<ready or 100+pnl<=fee:
                continue
            x,minutes,_=available[s]
            # Normalize each move relative to entry. Actual traded lot sizes vary by broker.
            change=SPEC[s][1]
            rel=np.round((x[i:]-x[i,0])/change,5)
            risk=min(50,100+pnl-fee)
            reward=min(35,100-pnl+fee)
            j,fill,why=exit_trade(rel,0,side,-side*risk,reward,False)
            net=round(side*fill-fee,2)
            pnl=round(pnl+net,2)
            n+=1
            log.append(dict(day=day,symbol=s,entry_min=time,exit_min=minutes[i+j],
                            feed_side=side,price=x[i,0],fill=x[i,0]+change*fill,
                            reason=why,net=net,day_net=pnl))
            ready=minutes[i+j]+10
            if pnl>=100 or pnl<=-100:
                break
        daily.append(dict(day=day,available=len(available),trades=n,net=pnl))
    return pd.DataFrame(daily),pd.DataFrame(log)


def stats(d):
    if d.empty:
        return dict(days=0)
    eq=np.r_[0,d.net.cumsum()]
    return dict(days=len(d),trades=d.trades.sum(),idle=(d.trades==0).sum(),
                target=(d.net>=100).sum(),limit=(d.net<=-100).sum(),breach=(d.net< -100).sum(),
                net=d.net.sum(),average=d.net.mean(),worst=d.net.min(),dd=(np.maximum.accumulate(eq)-eq).max())


def run(path):
    markets={}
    manifest=[]
    for s,(name,step) in SPEC.items():
        markets[s],digest=load(path,s)
        manifest.append(dict(code=s,name=name,step=step,window=window(s),sha256=digest))
    pd.DataFrame(manifest).to_csv(ROOT/"sources.csv",index=False)
    results=[]
    for label,group in [("FX",[s for s in SPEC if s.startswith("6")]),
                        ("Commodities",[s for s in SPEC if not s.startswith("6")]),
                        ("Shared",list(SPEC))]+[(SPEC[s][0],[s]) for s in SPEC]:
        for fee in (3,6):
            d,t=replay({s:markets[s] for s in group},fee)
            results.append(dict(market=label,fee=fee,**stats(d)))
            if fee==3 and label=="Shared":
                d.to_csv(ROOT/"days.csv",index=False)
                t.to_csv(ROOT/"trades.csv",index=False)
    table=pd.DataFrame(results).round(2)
    table.to_csv(ROOT/"results.csv",index=False)
    print(table[(table.fee==3)|(table.market=="Shared")].to_string(index=False))


if __name__=="__main__":
    run(sys.argv[1])
