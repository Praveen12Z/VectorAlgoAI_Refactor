"""Exploratory MNQ supply/demand replays. All timestamps denote bar opens."""
import sys
from pathlib import Path
from itertools import product
import numpy as np
import pandas as pd
from api.price_action import analyze
from core.indicators import wilder_atr
from scripts.mnq_sessions import NY, prices, days, execute, drawdown


def compact(f, impulse, touches):
    """Previous candle base, departure, then later rejection. No retroactive trades."""
    atr=wilder_atr(f.copy(),"atr",{"length":14}).atr.values
    x=f.values
    zones=[]
    signals={}
    for i in range(14,len(x)):
        _,h,l,c=x[i]
        hits={}
        alive=[]
        for side,lo,hi,born,left,armed in zones:
            if i-born>50 or (c<lo if side==1 else c>hi):
                continue
            if l<=hi and h>=lo:
                if armed:
                    left-=1
                    if c>hi if side==1 else c<lo:
                        hits[side]=(lo,hi,born)
                armed=False
            else:
                armed=True
            if left:
                alive.append((side,lo,hi,born,left,armed))
        if len(hits)==1:
            side=next(iter(hits))
            signals[i]=(side,*hits[side])
        _,hi,lo,_=x[i-1]
        a=atr[i-1]
        if 0<hi-lo<=1.25*a:
            side=1 if c>=hi+impulse*a else -1 if c<=lo-impulse*a else 0
            if side:
                alive.append((side,lo,hi,i,touches,True))
        zones=[z for s in (1,-1) for z in [v for v in alive if v[0]==s][-3:]]
    return signals


def signals(f):
    result={}
    for mode in ("standard","early"):
        z=analyze(f,mode)
        sig={}
        for i in np.flatnonzero(z["demand rejection"].values!=z["supply rejection"].values):
            side=1 if z["demand rejection"].iat[i] else -1
            name="demand" if side==1 else "supply"
            sig[i]=(side,z[name+" low"].iat[i],z[name+" high"].iat[i],None)
        result[mode]=sig
    for impulse,touches in product((.25,.5),(1,2)):
        result[f"base_{impulse}_{touches}"]=compact(f,impulse,touches)
    return result


def load(source,later):
    data={}
    for train,path in [(True,source),(False,later)]:
        x=prices(path,train)
        good,_=days(x,train)
        for day in good:
            idx=pd.date_range(day+" 02:00",periods=168,freq="5min",tz=NY)
            f=x.reindex(idx)
            if (not np.isfinite(f.values).all() or (f.values<=0).any() or
                (f.high<f.max(axis=1)).any() or (f.low>f.min(axis=1)).any() or
                (f.values*4%1!=0).any()):
                continue
            data[day]=(f.values,signals(f))
    return data


def clock(i):
    return f"{2+i//12:02}:{i%12*5:02}"


def session(x,sig,stop,target,goal,fee=3,delay=0):
    trades=[]
    pnl=0
    ready=0
    for i,(side,lo,hi,born) in sorted(sig.items()):
        entry=i+1+delay
        if i<ready or entry>=len(x):
            continue
        risk,reward=stop,target
        if stop=="zone":
            # Bracket set from the opening reference price at entry.
            px=x[entry,0]
            risk=(px-lo if side==1 else hi-px)+1
            if risk<5 or risk>40:
                continue
            reward=min(np.ceil(risk*target*4)/4,(goal-pnl+fee)/2)
        j,p,why=execute(x,side,entry,risk,reward)
        net=2*p-fee
        pnl+=net
        trades.append(dict(side=side,zone_low=lo,zone_high=hi,formed=clock(born) if born is not None else "",
                           signal=clock(i),entry=clock(entry),exit_bar=clock(j),price=x[entry,0],
                           exit_price=x[entry,0]+side*p,reason="close" if why=="noon" else why,
                           stop_points=risk,target_points=reward,net=net,running=pnl))
        if len(trades)==6 or pnl>=goal or pnl<=-120:
            break
        ready=j+1
    return trades


def replay(data,mode,stop,target,goal,fee=3,delay=0):
    logs=[]
    daily=[]
    for day,(x,sigs) in data.items():
        trades=session(x,sigs[mode],stop,target,goal,fee,delay)
        logs.extend(dict(day=day,**t) for t in trades)
        daily.append((day,len(trades),sum(t["net"] for t in trades)))
    return pd.DataFrame(daily,columns=["day","count","net"]),pd.DataFrame(logs)


def metrics(d):
    p=d.net.values
    n=d["count"].values
    return dict(days=len(p),trades=n.sum(),frequency=n.mean(),five_six=(n>=5).sum(),
                band=((p>=90)&(p<=120)).sum(),above=(p>120).sum(),
                both=((n>=5)&(p>=90)&(p<=120)).sum(),loss=(p<0).sum(),idle=(n==0).sum(),
                total=p.sum(),mean=p.mean(),worst=p.min(),dd=drawdown(p))


def study(source,later,dest):
    data=load(source,later)
    out=Path(dest)
    out.mkdir(parents=True,exist_ok=True)
    rows=[]
    for mode,(stop,target),goal in product(next(iter(data.values()))[1],[(15,22.5),(20,30),(25,37.5),(20,20),("zone",1),("zone",1.5),("zone",2)],(90,105,120)):
        d,_=replay(data,mode,stop,target,goal)
        rows.append(dict(mode=mode,stop=stop,target=target,goal=goal,**metrics(d),
                         sep=d.loc[d.day<"2026-10","net"].sum(),dec=d.loc[d.day>="2026-10","net"].sum()))
    table=pd.DataFrame(rows)
    table.to_csv(out/"screen.csv",index=False)
    print(table.groupby("mode")[["frequency","mean","band","both"]].max())
    chosen={"joint":table.sort_values(["both","mean"],ascending=False).iloc[0],
            "return":table.nlargest(1,"mean").iloc[0],
            "frequency":table.sort_values(["five_six","mean"],ascending=False).iloc[0]}
    checks=[]
    chosen["five_avg"]=table[table.frequency>=5].nlargest(1,"mean").iloc[0]
    for label,row in chosen.items():
        print(label,row.to_dict())
        for fee,lag in [(3,0),(6,0),(3,1)]:
            d,t=replay(data,row["mode"],row.stop,row.target,row.goal,fee,lag)
            checks.append(dict(label=label,fee=fee,delay=lag,**metrics(d)))
            if (fee,lag)==(3,0):
                d.to_csv(out/(label+"_days.csv"),index=False)
                t.to_csv(out/(label+"_trades.csv"),index=False)
    pd.DataFrame(checks).to_csv(out/"stress.csv",index=False)


if __name__=="__main__":
    study(*sys.argv[1:])
