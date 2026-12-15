"""Exploratory session study. Reuse the contract checks and conservative fill model."""
import sys
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline

from scripts.mnq_sessions import NY, FROZEN, days, execute, prices, run, drawdown

FAMILIES = ("sweep", "confirmed", "breakout", "retest", "opening", "fade")
BRACKETS = [(s, (d+3)/2) for s in (37.5,50) for d in (90,100,110,147)]
INITIAL = 40
STEP = 12


def load(source, later):
    data = {}
    for train,path in [(True,source),(False,later)]:
        x = prices(path,train)
        good,_ = days(x,train)
        for day,(levels,_) in good.items():
            idx = pd.date_range(day+" 09:30",periods=30,freq="5min",tz=NY)
            data[day] = levels,x.loc[idx].to_numpy()
    return data


def signals(levels,bars):
    """Emit the first unambiguous signal per family, without reading its outcome."""
    overseas = [levels[k] for k in ("Asia","Europe","London")]
    us = (bars[:3,2].min(),bars[:3,1].max())
    emitted = set()
    for i in range(3,len(bars)-1):
        op,hi,lo,c = bars[i]
        po,ph,pl,pc = bars[i-1]
        for kind in FAMILIES:
            if kind in emitted:
                continue
            hits = []
            for low,high in ([us] if kind in ("opening","fade") else overseas):
                if kind in ("sweep","fade"):
                    long,short = lo<low<c, hi>high>c
                elif kind=="confirmed":
                    long,short = pl<low<pc and c>ph, ph>high>pc and c<pl
                elif kind=="retest":
                    long = po<=high<pc and lo<=high<c
                    short = po>=low>pc and hi>=low>c
                else:
                    long,short = pc<=high<c,pc>=low>c
                if long:
                    hits.append(1)
                if short:
                    hits.append(-1)
            if len(set(hits))!=1:
                continue
            emitted.add(kind)
            side = hits[0]
            scale = max(us[1]-us[0],.25)
            features = [float(kind==k) for k in FAMILIES]+[
                side,i/30,scale/100,side*(c-op)/scale,side*(c-bars[0,0])/scale,
                (hi-lo)/scale,side*(c-bars[i-3,3])/scale,
                side*(c-sum(levels["London"])/2)/scale]
            yield kind,i,side,features


def events(data,delay=0):
    out=[]
    for n,(day,(levels,bars)) in enumerate(data.items()):
        for kind,i,side,features in signals(levels,bars):
            entry=i+1+delay
            if entry>=len(bars):
                continue
            for b,(stop,target) in enumerate(BRACKETS):
                j,p,why=execute(bars,side,entry,stop,target)
                out.append(dict(n=n,day=day,kind=kind,b=b,side=side,signal=i,entry=entry,
                                exit_bar=j,price=bars[entry,0],reason=why,net=2*p-3,x=features))
    return pd.DataFrame(out)


def walk(frame,size):
    # At most one trade per day. Each model sees only preceding complete dates.
    audit=[]
    for start in range(INITIAL,size,STEP):
        end=min(start+STEP,size)
        past=frame[frame.n<start]
        future=frame[(frame.n>=start)&(frame.n<end)].copy()
        board=past.assign(stress=past.net-3).groupby(["kind","b"]).stress.agg(["sum","count"])
        board=board[board["count"]>=start*.35]
        kind,b=board["sum"].idxmax()
        fixed=future[(future.kind==kind)&(future.b==b)].copy()
        fixed["policy"]="rolling rules"
        fixed["forecast"]=board.loc[(kind,b),"sum"]/start
        audit.append(fixed)
        forecasts=[]
        for bracket in range(len(BRACKETS)):
            train=past[past.b==bracket]
            test=future[future.b==bracket].copy()
            if test.empty:
                continue
            # Equal weight per date. Regularization fixed before scoring.
            weights=1/train.groupby("n").n.transform("size")
            model=make_pipeline(StandardScaler(),Ridge(alpha=25))
            model.fit(np.stack(train.x),train.net,ridge__sample_weight=weights.to_numpy())
            test["forecast"]=model.predict(np.stack(test.x))
            forecasts.append(test)
        scored=pd.concat(forecasts)
        # Earliest qualifying signal. Only compare forecasts at the same time.
        ml=scored[scored.forecast>3].sort_values(
            ["n","signal","forecast","b"],ascending=[True,True,False,True]).drop_duplicates("n")
        ml["policy"]="ridge"
        audit.append(ml)
    return pd.concat(audit).drop(columns="x")


def summary(p,counts):
    return dict(mean=p.mean(),total=p.sum(),trades=counts.sum(),idle=(counts==0).sum(),
                losses=(p<0).sum(),hit90=(p>=90).sum(),hit100=(p>=100).sum(),
                hit110=(p>=110).sum(),dd=drawdown(p),double=(p-3*counts).mean(),
                positive_blocks=sum(p[i:i+STEP].sum()>0 for i in range(0,len(p),STEP)))


def study(source,later,dest):
    dest=Path(dest)
    dest.mkdir(exist_ok=True,parents=True)
    data=load(source,later)
    idx=np.arange(INITIAL,len(data))
    daily=pd.DataFrame(index=list(data)[INITIAL:])
    rows=[]
    for delay in (0,1):
        frame=events(data,delay)
        # Post-screen audit only. Never feed this winner back to the learner.
        candidate=frame[(frame.kind=="fade") & (frame.b==7)].drop(columns="x").copy()
        for col in ("signal","entry","exit_bar"):
            candidate[col+"_ET"]=candidate[col].map(lambda i: f"{(570+5*i)//60:02}:{(570+5*i)%60:02}")
        candidate["exit_price"]=candidate.price+(candidate.net+3)*candidate.side/2
        candidate.to_csv(dest/f"fade_{delay}.csv",index=False)
        audit=walk(frame,len(data))
        audit["stop"]=audit.b.map(lambda b: BRACKETS[b][0])
        audit["target"]=audit.b.map(lambda b: BRACKETS[b][1])
        audit.to_csv(dest/f"walk_{delay}.csv",index=False)
        old={d:(lv,x[6:]) for d,(lv,x) in data.items()}
        _,previous=run(old,FROZEN,delay)
        p=previous.net.to_numpy()[INITIAL:]
        daily[f"previous_{delay}"]=p
        rows.append(dict(policy="previous",delay=delay,**summary(p,previous["count"].to_numpy()[INITIAL:])))
        for policy,log in audit.groupby("policy"):
            p=log.set_index("n").net.reindex(idx,fill_value=0).to_numpy()
            daily[f"{policy}_{delay}"]=p
            rows.append(dict(policy=policy,delay=delay,**summary(p,np.isin(idx,log.n))))
        for (kind,b),log in frame.groupby(["kind","b"]):
            p=log.set_index("n").net.reindex(idx,fill_value=0).to_numpy()
            rows.append(dict(policy=f"{kind} {BRACKETS[b]}",delay=delay,**summary(p,np.isin(idx,log.n))))
    daily.to_csv(dest/"daily.csv",index_label="date")
    table=pd.DataFrame(rows)
    table.to_csv(dest/"screen.csv",index=False)
    print(table[~table.policy.str.contains(" ",regex=False)|table.policy.eq("rolling rules")].to_string(index=False))
    print(table[table.delay==0].nlargest(4,"mean").to_string(index=False))


if __name__=="__main__":
    study(*sys.argv[1:])
