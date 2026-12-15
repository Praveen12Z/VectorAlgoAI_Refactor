"""Exploratory session highs with five-minute bar VWAP and net daily limits."""
import sys
from pathlib import Path
from itertools import product
import numpy as np
import pandas as pd
from scripts.mnq_band_iteration import volumes
from scripts.mnq_band_zones import stop_for,exit_trade
from scripts.mnq_sessions import NY,SESSIONS,days,prices
from scripts.mnq_zones import clock,load,metrics


def prepare(source,later):
    vol=volumes(source,later)
    refs={}
    for train,path in [(True,source),(False,later)]:
        good,_=days(prices(path,train),train)
        for day,(levels,_) in good.items():
            refs[day]={}
            for name,(tz,time,count) in SESSIONS.items():
                close=pd.Timestamp(day+" "+time,tz=tz)+pd.Timedelta(minutes=5*count)
                refs[day][name]=(close,levels[name][1])
    out={}
    for day,(x,_) in load(source,later).items():
        times=pd.date_range(day+" 02:00",periods=len(x),freq="5min",tz=NY)
        v=vol.reindex(times).to_numpy()
        if not np.isfinite(v).all() or (v<0).any():
            raise ValueError(day)
        out[day]=(x,signals(x,times,v,refs[day]))
    return out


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


def score(d):
    base=metrics(d)
    five_six=d["count"].between(5,6)
    base.update(five_six=five_six.sum(),both=(five_six&d.net.between(90,120)).sum())
    return dict(**base,hit120=(d.net>=120).sum(),limit=(d.net<=-300).sum(),
                breach=(d.net< -300).sum(),peak_count=d["count"].max(),
                sep=d.loc[d.day<"2026-10","net"].sum(),dec=d.loc[d.day>="2026-10","net"].sum())


def study(source,later,dest):
    data=prepare(source,later)
    dest=Path(dest)
    dest.mkdir(exist_ok=True,parents=True)
    results=[]
    for args in product(("fixed","running","both"),("break","reject","fade","trend","all"),(0,1),(20,40,75)):
        d,_=simulate(data,*args)
        results.append(dict(zip(("scope","style","wait","target"),args),**score(d)))
    table=pd.DataFrame(results)
    table.to_csv(dest/"screen.csv",index=False)
    print(table.nlargest(4,"mean").to_string(index=False))
    stress=[]
    for label,row in [("best",table.nlargest(1,"mean").iloc[0]),
                      ("active",table.sort_values(["trades","mean"],ascending=False).iloc[0]),
                      ("combined",table[table.scope=="both"].nlargest(1,"mean").iloc[0]),
                      ("confirmed",table[table.wait==1].nlargest(1,"mean").iloc[0])]:
        args=[row[k] for k in ("scope","style","wait","target")]
        print(label,args)
        for fee,lag in product((3,6),(0,1)):
            d,t=simulate(data,*args,fee,lag)
            stress.append(dict(label=label,fee=fee,lag=lag,**score(d)))
            if fee==3 and (lag==0 or label=="confirmed"):
                if lag: label_out=label+"_delay"
                else: label_out=label
                d.to_csv(dest/(label_out+"_days.csv"),index=False)
                t.to_csv(dest/(label_out+"_trades.csv"),index=False)
    pd.DataFrame(stress).to_csv(dest/"stress.csv",index=False)


if __name__=="__main__":
    study(*sys.argv[1:])
