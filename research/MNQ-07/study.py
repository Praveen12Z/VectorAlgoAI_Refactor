"""Offline five-minute MNQ study. Uses data readers and fills from the frozen sibling."""
import sys
from pathlib import Path
from itertools import product
import numpy as np
import pandas as pd

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parent/"MNQ-VWAP-06D-v1"))
from verify import NY,prices,volumes,clock,exit_trade


def signals(x,v):
    c=pd.Series(x[:,3])
    cumulative=v.cumsum()
    vw=(x[:,1:].mean(axis=1)*v).cumsum()/np.where(cumulative>0,cumulative,np.nan)
    center=c.rolling(20).mean().values
    width=2*c.rolling(20).std(ddof=0).values
    ema=c.ewm(span=50,adjust=False).mean().values
    events=[]
    for i in range(50,len(x)-1):
        for side in (-1,1):
            aligned=side*(ema[i]-ema[i-3])>0 and side*(c[i]-ema[i])>0
            above=side*(c[i]-vw[i])>0
            outside=side*(c[i]-center[i])>width[i]
            prior=side*(c[i-1]-center[i-1])>width[i-1]
            kind=None
            if aligned and above and outside and not prior:
                kind="breakout"
            if aligned and above and side*(c[i-1]-center[i-1])<=0<side*(c[i]-center[i]):
                if not outside:
                    kind="pullback"
            if aligned and above and side*(c[i-1]-center[i-1]) < -width[i-1] and abs(c[i]-center[i])<=width[i]:
                kind="reentry"
            if kind:
                events.append((i,side,kind))
            if prior and not outside and above and side*(c[i]-ema[i])>0:
                events.append((i,-side,"fade"))
    return events


def load(source,later):
    dates=pd.read_csv(ROOT.parent/"MNQ-VWAP-06D-v1"/"daily.csv").day
    vol=volumes(source,later)
    frames=prices(source,True),prices(later,False)
    data={}
    for day in dates:
        times=pd.date_range(day+" 02:00",periods=168,freq="5min",tz=NY)
        x=frames[int(day>="2026-10")].reindex(times).to_numpy()
        v=vol.reindex(times).to_numpy()
        if not np.isfinite(x).all() or not np.isfinite(v).all():
            print("Excluded",day)
            continue
        assert (v>=0).all() and (x*4%1==0).all()
        assert (x[:,1]==x.max(axis=1)).all() and (x[:,2]==x.min(axis=1)).all()
        data[day]=x,signals(x,v)
    return data


def session(x,events,style,stop,target,fee=3,lag=0):
    pnl=0.
    ready=0
    trades=[]
    for i,side,kind in events:
        e=i+1+lag
        if kind!=style or i<ready or e>=len(x):
            continue
        px=x[e,0]
        risk=min(stop,(300+pnl-fee)/2)
        reward=min(target,(120-pnl+fee)/2)
        if risk<=0:
            break
        sl=px-side*risk
        j,fill,why=exit_trade(x,e,side,sl,reward,False)
        net=2*side*(fill-px)-fee
        pnl+=net
        trades.append(dict(signal=clock(i),entry=clock(e),side=side,price=px,stop=sl,
                           target=px+side*reward,exit_bar=clock(j),fill=fill,reason=why,
                           net=net,running=pnl))
        if pnl>=120 or pnl<=-300:
            break
        ready=j+1
    return trades


def replay(data,config,fee=3,lag=0):
    daily=[]
    log=[]
    for day,(x,events) in data.items():
        trades=session(x,events,*config,fee,lag)
        log.extend(dict(day=day,**t) for t in trades)
        daily.append((day,len(trades),sum(t["net"] for t in trades)))
    return pd.DataFrame(daily,columns=["day","count","net"]),pd.DataFrame(log)


def metrics(d):
    p=d.net
    eq=np.r_[0,p.cumsum()]
    return dict(days=len(p),trades=d["count"].sum(),total=p.sum(),mean=p.mean(),
                hits=(p>=120).sum(),limits=(p<=-300).sum(),breaches=(p< -300).sum(),
                losses=(p<0).sum(),idle=(d["count"]==0).sum(),worst=p.min(),
                drawdown=(np.maximum.accumulate(eq)-eq).max())


def study(source,later):
    data=load(source,later)
    early={k:v for k,v in data.items() if k<"2026-10"}
    late={k:v for k,v in data.items() if k>="2026-10"}
    screen=[]
    for config in product(("breakout","pullback","reentry","fade"),(20,37.5,50),(35,75)):
        d,_=replay(early,config)
        stressed,_=replay(early,config,6)
        screen.append(dict(style=config[0],stop=config[1],target=config[2],
                           **metrics(d),double=stressed.net.sum()))
    table=pd.DataFrame(screen)
    table.to_csv(ROOT/"development.csv",index=False)
    row=table[table.trades>=30].nlargest(1,"double").iloc[0]
    config=row["style"],row.stop,row.target
    print(config)
    checks=[]
    for name,sample in [("September",early),("December",late),("combined",data)]:
        for fee,lag in product((3,6),(0,1)):
            d,t=replay(sample,config,fee,lag)
            checks.append(dict(sample=name,fee=fee,lag=lag,**metrics(d)))
            if name=="combined" and fee==3 and lag==0:
                d.to_csv(ROOT/"daily.csv",index=False)
                t.to_csv(ROOT/"trades.csv",index=False)
    # Secondary exploratory replay, excluded by the initial trade-count criterion.
    for name,sample in [("September",early),("December",late),("combined",data)]:
        for fee,lag in product((3,6),(0,1)):
            d,t=replay(sample,("reentry",50,75),fee,lag)
            checks.append(dict(sample="sparse_"+name,fee=fee,lag=lag,**metrics(d)))
            if name=="combined" and fee==3 and lag==0:
                d.to_csv(ROOT/"sparse_daily.csv",index=False)
                t.to_csv(ROOT/"sparse_trades.csv",index=False)
    pd.DataFrame(checks).to_csv(ROOT/"checks.csv",index=False)


if __name__=="__main__":
    study(*sys.argv[1:])
