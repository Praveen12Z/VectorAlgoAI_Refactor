from matrix import *
from core.market_catalog import GROUPS
from collections import defaultdict
from scripts.mnq_sessions import drawdown
import csv
folder=Path(sys.argv[3])
folder.mkdir(exist_ok=True)
labels=defaultdict(list)
for group,entries in GROUPS.items():
 for name,s in entries.items():labels[s].append((group,name))
labels['6N=F'].append(('Rates & currencies','6N'))
allrows={}
manifest=[]
names=set()
with (folder/'Daily.csv').open('w') as stream:
 w=csv.writer(stream)
 w.writerow(['source','day','strategy','net','trades','double_cost_net'])
 for s in labels:
  file=Path(sys.argv[1])/s
  session=Path(sys.argv[2])/s
  digest,proxy,rows=json.loads(file.read_text()) if file.exists() else ('','',[])
  if session.exists():rows.extend(json.loads(session.read_text()))
  groups=defaultdict(list)
  for row in rows:
   day,name,p,n,q=row
   assert max(p,q)<=100 and day in DATES and (n>0 or p==0)
   w.writerow([s,*row])
   groups[name].append((day,p,n,q))
   names.add(name)
  allrows[s]=groups
  manifest.append(dict(source=s,labels=' / '.join(k for _,k in labels[s]),volume_proxy=proxy,days=len(set(a[0] for a in rows)),sha256=digest))
pd.DataFrame(manifest).to_csv(folder/'Sources.csv',index=False)
results=[]
for s,groups in allrows.items():
 for name in sorted(names):
  row=dict(source=s,strategy=name)
  if name not in groups:
   row['status']='feed missing' if not groups else ('missing session' if name.startswith(('NY/','session-')) else 'volume or window unavailable')
  else:
   a=sorted(groups[name])
   d,p,n,q=zip(*a)
   assert len(set(d))==len(a)
   p,n,q=map(np.array,(p,n,q))
   h=np.array(d)>=DATES[35]
   row.update(status='traded' if n.sum() else 'no trades',days=len(a),trades=n.sum(),active=(n>0).sum(),target=(p==100).sum(),stop=(p<=-100).sum(),breach=(p< -100).sum(),worst=p.min(),net=p.sum(),mean_day=p.mean(),daily_dd=drawdown(p),double_net=q.sum(),early_days=sum(~h),early_trades=sum(n[~h]),early_net=sum(p[~h]),early_double=sum(q[~h]),late_days=sum(h),late_trades=sum(n[h]),late_net=sum(p[h]),late_double=sum(q[h]))
  results.append(row)
df=pd.DataFrame(results).round(2)
df['enough']=(df.early_trades>=30)&(df.late_trades>=15)&(df.early_days>=25)&(df.late_days>=10)
df['positive']=df.net>0
df['screen']=df.enough&(df[['early_net','late_net','early_double','late_double']]>0).all(axis=1)
df['traded']=df.status=='traded'
df['tested']=df.days.notna()
df['every_day']=(df.days==50)&(df.target==50)
mapping=pd.DataFrame([(s,g,k) for s,v in labels.items() for g,k in v],columns=['source','group','asset'])
full=mapping.merge(df)
full.to_csv(folder/'Matrix.csv',index=False)
df=mapping.drop_duplicates('source').merge(df)
df[df.screen].sort_values('early_double',ascending=False).to_csv(folder/'Shortlist.csv',index=False)
for key in ('strategy','group','asset'):
 a=df.groupby(key).agg(pairs=('tested','size'),tested=('tested','sum'),traded=('traded','sum'),positive=('positive','sum'),adequate=('enough','sum'),screen=('screen','sum'),every_day=('every_day','sum'))
 a['median_net_traded']=df[df.traded].groupby(key).net.median()
 a.round(2).sort_values('screen',ascending=False).to_csv(folder/(key+'.csv'))
print(len(names),len(labels),len(mapping),len(df),len(full))
print(df[['tested','traded','positive','enough','screen','every_day']].sum())
print(df.status.value_counts())
print(df[df.screen].sort_values('early_double',ascending=False).head(8).to_string(index=False))
print(df[df.traded].sort_values('target',ascending=False).head(2).to_string(index=False))
# Select using only the early window, then report how often that rule held up.
leaders=df[(df.early_days>=25)&(df.early_trades>=30)&(df.early_net>0)&(df.early_double>0)].sort_values(['early_double','strategy'],ascending=[False,True]).drop_duplicates('source')
leaders.to_csv(folder/'EarlyLeaders.csv',index=False)
print('early selections',len(leaders),'adequate later',leaders.enough.sum(),'passed',leaders.screen.sum(),'later positive',(leaders.late_net>0).sum(),'median later',leaders.late_net.median())
print('breaches',df.breach.sum(), 'most targets',df.target.max(),'positive late stressed', (leaders.late_double>0).sum())
daily=pd.read_csv(folder/'Daily.csv')
keys=['source','strategy']
t=daily.groupby(keys).agg(net=('net','sum'),trades=('trades','sum'),double_net=('double_cost_net','sum'),stressworst=('double_cost_net','min')).round(2)
r=df[df.tested].set_index(keys).sort_index()
assert len(r)==len(t) and (r[['net','trades','double_net']]==t.iloc[:,:3]).all().all()
clean=r.screen & (r.worst>=-100) & (t.stressworst>=-100)
r[clean].sort_values('early_double',ascending=False).to_csv(folder/'NoOverruns.csv')
