"""Experiment 05. Fixed prior signal, single changes, reused dates."""
import json
from pathlib import Path
import sys
import numpy as np
import pandas as pd
from scripts.mnq_band_zones import setups,exit_trade,stop_for
from scripts.mnq_zones import clock,load,metrics
from scripts.mnq_sessions import NY

CASES=("original","expansion","squeeze","trend","volume","London","NewYork",
       "clip","trail","double","partial","clip_squeeze")


def volumes(source,later):
    m=pd.read_csv(source,sep=";",header=None)
    m.index=pd.to_datetime(m[0],format="%Y%m%d %H%M%S",utc=True)-pd.Timedelta(minutes=1)
    first=m[5].resample("5min").sum(min_count=5)
    raw=json.loads(Path(later).read_bytes())["chart"]["result"][0]
    second=pd.Series(raw["indicators"]["quote"][0]["volume"],
                     index=pd.to_datetime(raw["timestamp"],unit="s",utc=True))
    return pd.concat([first,second])


def prepare(data,vol):
    out={}
    for day,(x,_) in data.items():
        times=pd.date_range(day+" 02:00",periods=len(x),freq="5min",tz=NY)
        v=vol.reindex(times).to_numpy()
        if not np.isfinite(v).all() or (v<0).any():
            raise ValueError(day)
        out[day]=x,features(x,v)
    return out


def features(x,v):
    sd=pd.Series(x[:,3]).rolling(20).std(ddof=0).values
    rows=[]
    for i,side,edge,born in setups(x,2,"outside"):
        k=i+1
        # Last completely closed quarter-hour as of confirmation close.
        end=((k+1)//3)*3
        trend=end>=15 and side*(x[end-1,3]-x[end-13,3])>0
        expansion=sd[k]>sd[i]>sd[i-1]
        squeeze=i>=39 and sd[i-1]<=np.quantile(sd[i-20:i],.25) and expansion
        flags=dict(expansion=expansion,squeeze=squeeze,trend=trend,
                   volume=v[k]>np.median(v[k-20:k]))
        rows.append((i,side,edge,born,flags))
    return rows


def replay(prepared,case,fee=3,lag=0):
    daily=[]
    logs=[]
    for day,(x,signals) in prepared.items():
        n=ready=0
        pnl=0.
        for i,side,edge,born,flags in signals:
            e=i+2+lag
            if i<ready or e>=len(x) or not flags.get(case.removeprefix("clip_"),True):
                continue
            if case=="London" and not 12<=e<90:
                continue
            if case=="NewYork" and e<90:
                continue
            px=x[e,0]
            stop=stop_for(x[i+1],side)
            risk=side*(px-stop)
            qty=2 if case in ("double","partial") else 1
            remaining=120+min(0,pnl)
            if case in ("clip","clip_squeeze"):
                risk=min(risk,np.floor((remaining-fee)*2)/4)
                stop=px-side*risk
            if risk<=0 or qty*(risk*2+fee)>remaining:
                continue
            legs=[(25,False),(75,True)] if case=="partial" else [(75,case=="trail")]*qty
            fills=[exit_trade(x,e,side,stop,target,trail) for target,trail in legs]
            last=max(j for j,_,_ in fills)
            net=sum(2*side*(fill-px)-fee for _,fill,_ in fills)
            pnl+=net
            n+=1
            logs.append(dict(day=day,side=side,edge=edge,born=clock(born),signal=clock(i),
                             confirmed=clock(i+1),entry=clock(e),px=px,qty=qty,stop=stop,
                             exit_bar=clock(last),fills=json.dumps([(clock(j),float(p),r) for j,p,r in fills]),
                             net=net,running=pnl))
            ready=last+1
            if n==6 or pnl>=105 or pnl<=-120:
                break
        daily.append((day,n,pnl))
    return pd.DataFrame(daily,columns=["day","count","net"]),pd.DataFrame(logs)


def study(source,later,dest):
    dest=Path(dest)
    dest.mkdir(parents=True,exist_ok=True)
    data=prepare(load(source,later),volumes(source,later))
    rows=[]
    daily={}
    for case in CASES:
        for fee,lag in [(3,0),(6,0),(3,1),(6,1)]:
            d,t=replay(data,case,fee,lag)
            sep=d.day<"2026-10"
            rows.append(dict(case=case,fee=fee,lag=lag,**metrics(d),
                             september=d.net[sep].sum(),december=d.net[~sep].sum()))
            if (fee,lag)==(3,0):
                if case in ("clip","clip_squeeze"):
                    t.to_csv(dest/(case+"_trades.csv"),index=False)
                daily[case]=d.set_index("day").net
                if case=="original":
                    expected=pd.read_csv(dest.parent/"bands/outside_budget_days.csv")
                    pd.testing.assert_frame_equal(d,expected,check_dtype=False)
    table=pd.DataFrame(rows)
    table.to_csv(dest/"screen.csv",index=False)
    pd.DataFrame(daily).to_csv(dest/"daily.csv")
    print(table.query("fee==3 and lag==0").to_string(index=False))
    print(table.pivot(index="case",columns=["fee","lag"],values="total"))


if __name__=="__main__":
    study(*sys.argv[1:])
