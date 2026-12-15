"""Five-minute continuation research. No order routing."""
from itertools import product
from pathlib import Path
import sys
import numpy as np
import pandas as pd

from core.indicators import wilder_atr
from scripts.mnq_zones import clock, load, metrics


def breaks(frame):
    """First close through the far edge of an unbroken one-bar zone."""
    atr = wilder_atr(frame.copy(), "a", {"length": 14}).a.values
    x = frame.values
    zones, events = [], {}
    for i in range(14,len(x)):
        c = x[i,3]
        active = []
        for direction,edge,born in zones:
            if i-born > 50:
                continue
            if direction*(c-edge)>0:
                events[i,direction] = (edge,born)
            else:
                active.append((direction,edge,born))
        _,hi,lo,_ = x[i-1]
        a = atr[i-1]
        if 0 < hi-lo <= 1.25*a:
            if c >= hi+.5*a:
                active.append((-1,lo,i))  # demand, later short below
            if c <= lo-.5*a:
                active.append((1,hi,i))   # supply, later long above
        zones = [z for s in (-1,1) for z in [v for v in active if v[0]==s][-3:]]
    return events


def setups(x,width,mode):
    f = pd.DataFrame(x,columns=["open","high","low","close"])
    events = breaks(f)
    roll = f.close.rolling(20)
    mid,sd = roll.mean().values,roll.std(ddof=0).values
    result = []
    for side in (1,-1):
        outside = side*(x[:,3]-mid)>width*sd
        for i in range(20,len(x)-2):
            # i is the combined breakout. i+1 must confirm both conditions.
            if not (outside[i] and outside[i+1]):
                continue
            if mode=="bands":
                if not outside[i-1]:
                    result.append((i,side,None,None))
                continue
            if (i,side) not in events:
                continue
            if mode=="same" and outside[i-1]:
                continue
            edge,born = events[i,side]
            if side*(x[i+1,3]-edge)>0:
                result.append((i,side,edge,born))
    return sorted(result)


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


def replay(data,signals,target,trail,fee=3,delay=0,budget=False):
    daily,logs=[],[]
    for day,(x,_) in data.items():
        ready,n,pnl=0,0,0.
        for i,side,edge,born in signals[day]:
            entry=i+2+delay
            if i<ready or entry>=len(x):
                continue
            stop=stop_for(x[i+1],side)
            px=x[entry,0]
            if side*(px-stop)<=0:
                continue
            if budget and 2*abs(px-stop)+fee>120+min(pnl,0):
                continue
            j,fill,why=exit_trade(x,entry,side,stop,target,trail)
            net=2*side*(fill-px)-fee
            pnl+=net
            n+=1
            logs.append(dict(day=day,side=side,zone_edge=edge,zone_born=clock(born) if born is not None else "",
                             breakout=clock(i),confirmation=clock(i+1),entry=clock(entry),price=px,
                             initial_stop=stop,exit_bar=clock(j),fill=fill,reason=why,net=net,running=pnl))
            ready=j+1
            if n==6 or pnl>=105 or pnl<=-120:
                break
        daily.append((day,n,pnl))
    return pd.DataFrame(daily,columns=["day","count","net"]),pd.DataFrame(logs)


def study(source,later,dest):
    data=load(source,later)
    out=Path(dest)
    out.mkdir(exist_ok=True,parents=True)
    rows=[]
    for mode,width in product(("same","outside","bands"),(2,1.5)):
        sig={day:setups(x,width,mode) for day,(x,_) in data.items()}
        for target,trail in product((10,20,35,50,75),(False,True)):
            d,t=replay(data,sig,target,trail)
            rows.append(dict(mode=mode,width=width,target=target,trail=trail,**metrics(d),
                             sep=d.loc[d.day<"2026-10","net"].sum(),dec=d.loc[d.day>="2026-10","net"].sum()))
    table=pd.DataFrame(rows)
    table.to_csv(out/"screen.csv",index=False)
    print(table.groupby(["mode","width"])[["frequency","mean","band","both"]].max())
    stress=[]
    for mode,group in table.groupby("mode"):
        row=group.nlargest(1,"mean").iloc[0]
        print(row.to_dict())
        sig={day:setups(x,row.width,mode) for day,(x,_) in data.items()}
        for fee,lag,budget in product((3,6),(0,1),(False,True)):
            d,t=replay(data,sig,row.target,row.trail,fee,lag,budget)
            stress.append(dict(mode=mode,budget=budget,fee=fee,delay=lag,**metrics(d)))
            if (fee,lag)==(3,0):
                key=mode+("_budget" if budget else "")
                d.to_csv(out/(key+"_days.csv"),index=False)
                t.to_csv(out/(key+"_trades.csv"),index=False)
    pd.DataFrame(stress).to_csv(out/"stress.csv",index=False)


if __name__=="__main__":
    study(*sys.argv[1:])
