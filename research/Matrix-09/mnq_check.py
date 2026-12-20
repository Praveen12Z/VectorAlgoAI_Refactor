"""Contract check for the screened MNQ sweep."""
from sessions import ms,replay_session
import sys,pandas as pd
out=[]
for first,path in [(True,sys.argv[1]),(False,sys.argv[2])]:
 good,skipped=ms.days(ms.prices(path,first),first)
 for day,(levels,x) in good.items():
  args=(day,levels,x,'sweep','all',37.5,52.5,'base')
  p,n=replay_session(*args,3)
  out.append([day,'Sep' if first else 'Dec',p,n,replay_session(*args,6)[0]])
 print(path,len(good),len(skipped))
a=pd.DataFrame(out,columns=['date','contract','net','trades','double_cost_net'])
a.to_csv(sys.argv[3],index=False)
print(a.assign(target=a.net==100,stop=a.net<=-100).groupby('contract').sum(numeric_only=True))
print(a.net.sum(),a.net.mean(),ms.drawdown(a.net.values))
