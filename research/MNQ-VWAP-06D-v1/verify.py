"""MNQ-VWAP-06D v1. Historical verification only."""
import json
import sys
from pathlib import Path
import numpy as np
import pandas as pd

NY="America/New_York"
OHLC=["open","high","low","close"]
ROOT=Path(__file__).resolve().parent

def prices(path, train):
    if train:
        x = pd.read_csv(path,sep=";",names=["time",*OHLC,"volume"])
        x.index = pd.to_datetime(x.pop("time"),format="%Y%m%d %H%M%S",utc=True)-pd.Timedelta(minutes=1)
    else:
        d=json.loads(Path(path).read_bytes())["chart"]["result"][0]
        if d["meta"]["symbol"]!="MNQZ26.CME" or d["meta"]["dataGranularity"]!="5m":
            raise ValueError("Wrong contract or interval")
        x=pd.DataFrame(d["indicators"]["quote"][0],index=pd.to_datetime(d["timestamp"],unit="s",utc=True))
    if not x.index.is_unique or not x.index.is_monotonic_increasing:
        raise ValueError("Bad timestamps")
    x=x[OHLC].dropna()
    if train:
        groups=x.resample("5min")
        x=groups.agg(dict(open="first",high="max",low="min",close="last")).loc[groups.size()==5]
    return x


def volumes(source,later):
    m=pd.read_csv(source,sep=";",header=None)
    m.index=pd.to_datetime(m[0],format="%Y%m%d %H%M%S",utc=True)-pd.Timedelta(minutes=1)
    first=m[5].resample("5min").sum(min_count=5)
    raw=json.loads(Path(later).read_bytes())["chart"]["result"][0]
    second=pd.Series(raw["indicators"]["quote"][0]["volume"],
                     index=pd.to_datetime(raw["timestamp"],unit="s",utc=True))
    return pd.concat([first,second])


def clock(i):
    return f"{2+i//12:02}:{i%12*5:02}"


def stop_for(bar,side):
    return bar[2]-.25 if side==1 else bar[1]+.25


def exit_trade(x,entry,side,stop,target,trail):
    price=x[entry,0]
    for j in range(entry,len(x)):
        op,h,l,cl=x[j]
        adverse,favorable=(l,h) if side==1 else (h,l)
        if side*(op-stop)<=0:
            return j,op,"open stop"
        if side*(op-price)>=target:
            return j,price+side*target,"target"
        if side*(adverse-stop)<=0:
            return j,stop,"stop"
        if side*(favorable-price)>=target:
            return j,price+side*target,"target"
        if trail:
            tighter=stop_for(x[j],side)
            if side*(tighter-stop)>0:
                stop=tighter
    return j,cl,"close"


def signals(x,times,v,refs):
    total=np.cumsum(v)
    vw=np.cumsum(x[:,1:].mean(axis=1)*v)/np.where(total>0,total,np.nan)
    records=[]
    for i in range(1,len(x)-1):
        c=x[i,3]
        if not np.isfinite(vw[i]):
            continue
        levels=[(name,h) for name,(end,h) in refs.items() if end<=times[i]]
        # Also test the session high known at the start of this candle.
        start=90 if i>=90 else 0
        if i>start:
            levels.append(("running",x[start:i,1].max()))
        for name,h in levels:
            if x[i-1,3]<=h<c and c>vw[i]:
                records.append((i,name,h,vw[i],1,"break"))
            elif x[i,1]>h>c and x[i-1,3]<=h and c!=vw[i]:
                records.append((i,name,h,vw[i],-1,"reject" if c<vw[i] else "fade"))
    return records


def simulate(data,scope,style,wait,target,fee=3,lag=0):
    log=[]
    daily=[]
    for day,(x,events) in data.items():
        ready=n=0
        pnl=0.
        for i,name,h,vw,side,kind in events:
            if (scope=="fixed" and name=="running") or (scope=="running" and name!="running"):
                continue
            if style=="trend" and kind=="fade":
                continue
            if style not in ("all","trend") and kind!=style:
                continue
            k=i+wait
            e=k+1+lag
            if i<ready or e>=len(x) or side*(x[k,3]-h)<=0:
                continue
            px=x[e,0]
            raw=side*(px-stop_for(x[k],side))
            risk=min(raw,(300+pnl-fee)/2)
            if risk<=0:
                continue
            stop=px-side*risk
            goal=min(target,(120-pnl+fee)/2)
            j,fill,why=exit_trade(x,e,side,stop,goal,False)
            net=2*side*(fill-px)-fee
            pnl+=net
            n+=1
            log.append(dict(day=day,name=name,high=h,vwap=vw,side=side,kind=kind,
                            signal=clock(i),entry=clock(e),px=px,stop=stop,
                            target=px+side*goal,exit_bar=clock(j),fill=fill,why=why,
                            net=net,running=pnl))
            ready=j+1
            if pnl>=120 or pnl<=-300:
                break
        daily.append((day,n,pnl))
    return pd.DataFrame(daily,columns=["day","count","net"]),pd.DataFrame(log)


def verify(source,later):
    expected=pd.read_csv(ROOT/"daily.csv")
    volume=volumes(source,later)
    frames=prices(source,True),prices(later,False)
    data={}
    for day in expected.day:
        times=pd.date_range(day+" 02:00",periods=168,freq="5min",tz=NY)
        x=frames[int(day>="2026-10")].reindex(times).to_numpy()
        v=volume.reindex(times).to_numpy()
        if not np.isfinite(x).all() or not np.isfinite(v).all():
            raise ValueError(day)
        data[day]=x,signals(x,times,v,{})
    for row in pd.read_csv(ROOT/"stress.csv").itertuples():
        d,t=simulate(data,"running","fade",1,75,fee=row.fee,lag=row.lag)
        if len(t)!=row.trades or d.net.sum()!=row.total:
            raise ValueError("Stress result changed")
        if row.fee==3 and row.lag==1:
            pd.testing.assert_frame_equal(d,expected,check_exact=True)
            saved=pd.read_csv(ROOT/"trades.csv",float_precision="round_trip")
            pd.testing.assert_frame_equal(t,saved,check_exact=True)
            print(len(d),"days",len(t),"trades",d.net.sum(),"net USD")
    print("All four timing and cost checks matched.")


if __name__=="__main__":
    verify(*sys.argv[1:])
