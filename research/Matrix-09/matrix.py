"""Independent, normalized five-minute entry screens."""
import sys,json,hashlib
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
import numpy as np
import pandas as pd
from core.market_catalog import SYMBOLS
from core.indicators import wilder_rsi,wilder_atr
from scripts import mnq_zones as zones, mnq_band_zones as bands, mnq_band_iteration as bi, mnq_vwap as vw, mnq_walk as walk
from scripts.mnq_sessions import NY,SESSIONS
from api.price_action import analyze
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'MNQ-07'))
import study
DATES=pd.bdate_range('2026-10-12','2026-12-18').strftime('%Y-%m-%d')
OH=['open','high','low','close']
def read(s):
 raw=(Path(sys.argv[1])/s).read_bytes()
 r=json.loads(raw)['chart']['result'][0]
 f=pd.DataFrame(r['indicators']['quote'][0],index=pd.to_datetime(r['timestamp'],unit='s',utc=True))
 f=f[~f.index.duplicated() & (f.index.second==0) & (f.index.minute%5==0)].sort_index()
 f=f[(f.low>0)&(f.low<=f[['open','close']].min(axis=1))&(f.high>=f[['open','close']].max(axis=1))].dropna(subset=OH)
 return f,r['meta']['exchangeTimezoneName'],hashlib.sha256(raw).hexdigest()
def replay(x,events,fee):
 p=n=ready=0
 for i,e,d,r,t,trail in events:
  if i<ready or e>=len(x) or not r>0:continue
  price=x[e,0]
  stop=price-d*min(r,(100+p-fee)/2)
  j,fill,_=bands.exit_trade(x,e,d,stop,min(t,(100-p+fee)/2),trail)
  p=round(p+2*d*(fill-price)-fee,2)
  n+=1
  ready=j+1
  if p>=100 or p<=-100 or 100+p<=fee:break
 return p,n
def generate(f,v,refs):
 times=f.index
 x=f.to_numpy()
 n=len(x)
 valid=np.isfinite(v).all() and (v>=0).all() and (v>0).mean()>=.5
 def fixed(rows,r=25,t=17.5):
  return [(i,i+1,d,r,t,False) for i,d in rows if i+1<n]
 for name,a in zones.signals(f).items():
  rows=[(i,z[0]) for i,z in a.items()]
  yield 'zone/'+name,fixed(rows)
  yield 'zone-edge/'+name,[(i,i+1,d,r,1.5*r,False) for i,(d,l,h,_) in a.items() if i+1<n and 5<=(r:=d*(x[i+1,0]-(l if d==1 else h))+1)<=40]
 z=analyze(f,'strict')
 for name,long,short in [('strict','demand rejection','supply rejection'),('structure','break up','break down'),('sweep','sweep low','sweep high'),('engulf','bullish engulfing','bearish engulfing'),('wick','hammer','shooting star'),('pin','bullish pin','bearish pin'),('star','morning star','evening star'),('three','three bullish bars','three bearish bars'),('retest','support rejection','resistance rejection')]:
  s=(z[long]-z[short]).values
  yield 'action/'+name,fixed([(i,s[i]) for i in np.flatnonzero(s)])
 c=f.close
 ema=c.ewm(span=20,adjust=False).mean()
 slow=c.ewm(span=50,adjust=False).mean()
 a=wilder_atr(f.copy(),'a',{'length':14}).a.values
 r=wilder_rsi(f.copy(),'r',{'length':14}).r
 for name,L,S in [('momentum',(c>ema)&(r>70),(c<ema)&(r<30)),('channel',(c>f.high.shift().rolling(20).max())&(r>65),(c<f.low.shift().rolling(20).min())&(r<35)),('reclaim',(c>ema)&(c.shift()<=ema.shift())&(ema>slow)&(r>50),(c<ema)&(c.shift()>=ema.shift())&(ema<slow)&(r<50)),('pullback',(r.shift()<30)&(r>=30),(r.shift()>70)&(r<=70))]:
  yield 'ATR/'+name,[(i,i+1,1 if L.iat[i] else -1,1.5*a[i],3*a[i],False) for i in np.flatnonzero(L|S) if i>=19]
 def candle(i,d,k,lag=0,t=35,trail=False):
  e=k+1+lag
  return i,e,d,d*(x[e,0]-bands.stop_for(x[k],d)) if e<n else 0,t,trail
 for w in (1.5,2):
  for mode in ('same','outside','bands'):
   rows=bands.setups(x,w,mode)
   for trail in (False,True):
    yield f'BB{w}/{mode}'+('-trail' if trail else ''),[candle(i,d,i+1,trail=trail) for i,d,*_ in rows]
 feats=bi.features(x,v)
 for flag in ('expansion','trend','squeeze','volume'):
  if valid or flag!='volume':yield 'filter/'+flag,[candle(i,d,i+1) for i,d,_,_,flags in feats if flags[flag]]
 if valid:
  events=study.signals(x,v)
  for kind in ('breakout','pullback','reentry','fade'):
   yield 'VWBB/'+kind,fixed([(i,d) for i,d,k in events if k==kind and v[i]>0])
  if n<=90 or times[0].tz_convert(NY).strftime('%H:%M')=='02:00':
   ev=vw.signals(x,times,v,refs)
   for scope in ('running','fixed','both'):
    if scope!='running' and not any(end<=times[-2] for end,_ in refs.values()):continue
    for style in ('break','fade','reject','all','trend'):
     for wait in (0,1):
      out=[]
      for i,label,h,_,d,kind in ev:
       if scope!='both' and (scope=='running')!=(label=='running'):continue
       if style not in (kind,'all') and not (style=='trend' and kind!='fade'):continue
       k=i+wait
       if d*(x[k,3]-h)>0:out.append(candle(i,d,k,t=75))
      yield f'VW-{scope}/{style}-{wait}',out
      if (scope,style,wait)==('running','fade',1):yield '06D/delayed',[candle(i,d,i+1,1,75) for i,_,d,*_ in out]
def process(s):
 out=Path(sys.argv[2])/s
 try:f,tz,digest=read(s)
 except Exception as e:
  print(s,str(e),flush=True);return
 proxy=''
 if s.endswith('=X'):
  proxy=dict(EUR='6E',GBP='6B',AUD='6A',NZD='6N',CHF='6S',CAD='6C',JPY='6J').get(s[:3] if s[:3]!='USD' else s[3:6],'')
  if proxy:f['volume']=read(proxy+'=F')[0].volume.reindex(f.index)
 if 'volume' not in f:f['volume']=np.nan
 long=s.endswith(('=F','=X','-USD'))
 if long:tz=NY
 f.index=f.index.tz_convert(tz)
 groups=dict(list(f.groupby(f.index.strftime('%Y-%m-%d'))))
 data=[]
 for day in DATES:
  if day not in groups:continue
  g=groups[day]
  if long:g=g.between_time('02:00','15:55')
  elif tz.startswith('America'):g=g.tz_convert(NY).between_time('09:30','15:55')
  if len(g)<25:continue
  # Skip gaps, restart all indicators after each interruption.
  cuts=np.flatnonzero(np.diff(g.index.asi8)!=pd.Timedelta(minutes=5).value//(10**(9-{'s':0,'ms':3,'us':6,'ns':9}[g.index.unit])))+1
  bounds=[0,*cuts,len(g)]
  parts=[g.iloc[i:j] for i,j in zip(bounds,bounds[1:]) if j-i>=25]
  if not parts:continue
  scale=10000/parts[0].open.iloc[0]
  refs={};levels={}
  if long or tz.startswith('America'):
   for name,(zone,time,count) in SESSIONS.items():
    idx=pd.date_range(day+' '+time,tz=zone,periods=count,freq='5min')
    loc=f.index.get_indexer(idx)
    if min(loc)<0:continue
    levels[name]=(f.low.values[loc].min()*scale,f.high.values[loc].max()*scale)
    refs[name]=(idx[-1]+pd.Timedelta(minutes=5),levels[name][1])
  # First qualifying continuous block only, no hindsight selection by length.
  block=parts[0]
  frame=block[OH]*scale
  x=frame.values
  def record(name,x,events):
   p,n=replay(x,events,3);q,_=replay(x,events,6)
   data.append((day,name,p,n,q))
  for name,ev in generate(frame,block.volume.values,refs):record(name,x,ev)
  if long or tz.startswith('America'):
   idx=pd.date_range(day+' 09:30',tz=NY,periods=30,freq='5min')
   loc=f.index.get_indexer(idx)
   if min(loc)>=0:
    us=f[OH].values[loc]*10000/f.open.values[loc[0]]
    ok=len(levels)==4
    lv={k:tuple(v*10000/f.open.values[loc[0]]/scale for v in levels[k]) if k in levels else (np.nan,np.nan) for k in ('London','Europe','Asia')}
    hits={k:[(i,i+1,d,25,17.5,False)] for k,i,d,_ in walk.signals(lv,us)}
    for k in walk.FAMILIES:
     if ok or k in ('opening','fade'):record('NY/'+k,us,hits.get(k,[]))
 out.write_text(json.dumps([digest,proxy,data]))
 print(s,len(data),flush=True)
if __name__=='__main__':
 with ProcessPoolExecutor(7) as pool:list(pool.map(process,dict.fromkeys([*SYMBOLS.values(),'6N=F'])))
