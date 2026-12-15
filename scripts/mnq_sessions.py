"""Offline five-minute MNQ session study. No order routing."""
import json
from pathlib import Path
import numpy as np
import pandas as pd

NY = "America/New_York"
OHLC = ["open","high","low","close"]
SESSIONS = {"Asia":("Asia/Tokyo","09:00",45),
            "Europe":("Europe/Berlin","08:00",12),
            "London":("Europe/London","08:00",48),
            "US":(NY,"09:30",6)}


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


def days(x, train):
    dates=("2026-06-15","2026-09-11") if train else ("2026-10-06","2026-12-11")
    good, rejected={},{}
    for date in pd.bdate_range(*dates):
        day=str(date.date())
        levels={}
        for name,(tz,time,count) in {**SESSIONS,"trade":(NY,"10:00",24)}.items():
            idx=pd.date_range(day+" "+time,periods=count,freq="5min",tz=tz)
            f=x.reindex(idx)
            if (not np.isfinite(f.values).all() or (f.values<=0).any() or
                (f.high<f.max(axis=1)).any() or (f.low>f.min(axis=1)).any() or
                (f.values*4%1!=0).any()):
                rejected[day]=name
                break
            if name!="trade":
                assert idx[-1]+pd.Timedelta(minutes=5)<=pd.Timestamp(day+" 10:00",tz=NY)
                levels[name]=(f.low.min(),f.high.max())
        else:
            good[day]=(levels,f.values)
    return good,rejected


def execute(bars, side, entry, stop, target):
    price=bars[entry,0]
    for j in range(entry,len(bars)):
        op,hi,lo,cl=bars[j]
        adverse,favorable=((lo,hi) if side==1 else (hi,lo))
        gap=side*(op-price)
        if gap<=-stop:
            return j,gap,"gap stop"
        if gap>=target:
            return j,target,"target"
        if side*(adverse-price)<=-stop:
            return j,-stop,"stop"
        if side*(favorable-price)>=target:
            return j,target,"target"
    return j,side*(cl-price),"noon"


def trade(day,levels,bars,kind,scope,stop,target,repair="base",delay=0):
    trades=[]
    ready=0
    for i,(op,hi,lo,cl) in enumerate(bars):
        if i<ready or i+1+delay>=len(bars):
            continue
        hits=[]
        for name,(bottom,top) in levels.items():
            if (scope=="US" and name!="US") or (scope=="overseas" and name=="US"):
                continue
            if kind=="sweep":
                if lo<bottom<cl:
                    hits.append((1,name,bottom))
                if hi>top>cl:
                    hits.append((-1,name,top))
            else:
                if op<=top<cl:
                    hits.append((1,name,top))
                if op>=bottom>cl:
                    hits.append((-1,name,bottom))
        if len({h[0] for h in hits})!=1:
            continue
        side,name,level=hits[0]
        if repair=="trend" and side*(cl-sum(levels["US"])/2)<=0:
            continue
        if repair=="body" and side*(cl-op)<=0:
            continue
        if repair=="confirm":
            if i+2+delay>=len(bars) or side*(bars[i+1,3]-(hi if side==1 else lo))<=0:
                continue
        entry=i+1+delay+int(repair=="confirm")
        j,points,reason=execute(bars,side,entry,stop,target)
        clock=lambda n: f"{10+n//12:02}:{n%12*5:02}"
        trades.append(dict(date=day,signal_bar_ET=clock(i),entry_ET=clock(entry),
                           exit_bar_ET=clock(j),side=side,session=name,level=level,
                           entry=bars[entry,0],exit=bars[entry,0]+side*points,
                           reason=reason,gross=2*points,net=2*points-3))
        if repair=="once" or len(trades)==2 or points>0:
            break
        ready=j+4
    return trades


def run(data,config,delay=0):
    log=[t for day,(levels,bars) in data.items() for t in trade(day,levels,bars,*config,delay=delay)]
    frame=pd.DataFrame(log)
    daily=pd.DataFrame(0.,index=list(data),columns=["net","gross","count"])
    if log:
        groups=frame.groupby("date")
        daily.update(groups[["net","gross"]].sum())
        daily.update(groups.size().rename("count"))
    return frame,daily


def drawdown(p):
    eq=np.r_[0,np.cumsum(p)]
    return float((np.maximum.accumulate(eq)-eq).max())


def screen(data):
    rows=[]
    for kind in ("sweep","break"):
        for scope in ("all","US","overseas"):
            for stop,target in ((37.5,52.5),(50,75)):
              for change in (("base","trend","body","confirm","once") if kind=="sweep" and scope!="US" else ("base",)):
                config=(kind,scope,stop,target,change)
                log,d=run(data,config)
                stress=d.net-3*d["count"]
                thirds=[float(a.sum()) for a in np.array_split(stress.to_numpy(),3)]
                rows.append(dict(config=config,n=len(log),avg=d.net.mean(),stress=stress.mean(),
                                 thirds=thirds,dd=drawdown(d.net),
                                 eligible=len(log)>=30 and stress.mean()>0 and sum(x>0 for x in thirds)>=2))
    valid=[r for r in rows if r["eligible"]]
    return rows,max(valid,key=lambda r:r["stress"]) if valid else rows[0]


FROZEN=("sweep","overseas",50,75,"confirm")


def stats(log,daily):
    p=daily.net.to_numpy()
    rng=np.random.default_rng(42)
    # Circular resampling preserves short runs of adjacent days.
    starts=rng.integers(len(p),size=(10000,(len(p)+4)//5))
    samples=p[(starts[:,:,None]+np.arange(5))%len(p)].reshape(10000,-1)[:,:len(p)]
    equity=np.column_stack([np.zeros(len(samples)),samples.cumsum(axis=1)])
    dd=(np.maximum.accumulate(equity,axis=1)-equity).max(axis=1)
    return dict(days=len(p),trades=len(log),total=p.sum(),mean=p.mean(),median=np.median(p),
                target=(p>=100).sum(),loss=(p<0).sum(),idle=(daily["count"]==0).sum(),
                win=(p>0).sum(),worst=p.min(),trade_dd=drawdown(log.net),daily_dd=drawdown(p),
                pf=log.net.clip(lower=0).sum()/-log.net.clip(upper=0).sum(),
                double=(p-3*daily["count"]).mean(),without_best=p.sum()-p.max(),
                interval=np.percentile(samples.mean(axis=1),[2.5,97.5]).tolist(),
                stress_dd=np.percentile(dd,95))


def study(source,holdout,dest):
    dest=Path(dest)
    dest.mkdir(parents=True,exist_ok=True)
    data,excluded=days(prices(source,True),True)
    rows,best=screen(data)
    if not best["eligible"] or best["config"]!=FROZEN:
        raise ValueError("Frozen candidate not reproduced")
    pd.DataFrame(rows).to_csv(dest/"development.csv",index=False)
    for name,tr,path in [("development",True,source),("holdout",False,holdout)]:
        data,excluded=days(prices(path,tr),tr)
        log,d=run(data,FROZEN)
        print(name,excluded)
        result=stats(log,d)
        result["delayed_mean"]=run(data,FROZEN,1)[1].net.mean()
        print(json.dumps(result,default=lambda v:v.item(),indent=2))
        log.to_csv(dest/(name+"_trades.csv"),index=False)
        d.to_csv(dest/(name+"_days.csv"),index_label="date")


if __name__=="__main__":
    import sys
    study(*sys.argv[1:])
