"""Re-run the original session grid with dynamic net risk caps."""
from matrix import *
from scripts import mnq_sessions as ms
from unittest.mock import patch
def replay_session(day,levels,bars,kind,scope,risk,goal,repair,fee):
 execute=ms.execute
 p=n=0
 def limited(bars,side,entry,stop,target):
  nonlocal p,n
  if p>=100 or 100+p<=fee:return entry,1,'skip'
  j,move,why=execute(bars,side,entry,min(stop,(100+p-fee)/2),min(target,(100-p+fee)/2))
  n+=1
  p=round(p+move*2-fee,2)
  return j,move,why
 with patch.object(ms,'execute',limited):
  ms.trade(day,levels,bars,kind,scope,risk,goal,repair)
 return p,n

def run(s):
 try:f,tz,_=read(s)
 except Exception:return
 if not (tz.startswith('America') or s.endswith(('-USD','=X','=F'))):return
 rows=[]
 for day in DATES:
  idx=pd.date_range(day+' 09:30',tz=NY,periods=30,freq='5min')
  loc=f.index.get_indexer(idx)
  if min(loc)<0:continue
  scale=10000/f.open.values[loc[0]]
  x=f[OH].values[loc]*scale
  levels={}
  for k,(zone,time,count) in SESSIONS.items():
   idx=pd.date_range(day+' '+time,tz=zone,periods=count,freq='5min')
   ids=f.index.get_indexer(idx)
   if min(ids)>=0 and idx[-1]<pd.Timestamp(day+' 10:00',tz=NY):levels[k]=(min(f.low.values[ids])*scale,max(f.high.values[ids])*scale)
  for scope in ('all','US','overseas') if len(levels)==4 else ('US',):
   for kind in ('sweep','break'):
    for repair in ('base','trend','body','confirm','once') if kind=='sweep' and scope!='US' else ('base',):
     for risk,goal in ((37.5,52.5),(50,75)):
      args=(day,levels,x[6:],kind,scope,risk,goal,repair)
      p,n=replay_session(*args,3)
      rows.append((day,f'session-{scope}/{kind}-{repair}-{risk}',p,n,replay_session(*args,6)[0]))
 (Path(sys.argv[2])/s).write_text(json.dumps(rows))
if __name__=='__main__':
 with ProcessPoolExecutor(2) as pool:list(pool.map(run,dict.fromkeys([*SYMBOLS.values(),'6N=F'])))
