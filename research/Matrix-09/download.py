from core.market_catalog import SYMBOLS
from pathlib import Path
import concurrent.futures as cf,subprocess,json,sys,urllib.parse
def fetch(s):
 p=Path(sys.argv[1])/s
 if not p.exists() and s.endswith('=F') and p.with_name(s[:-2]).exists():
  p.write_bytes(p.with_name(s[:-2]).read_bytes())
 if not p.exists():
  u='https://query2.finance.yahoo.com/v8/finance/chart/'+urllib.parse.quote(s,safe="")+'?interval=5m&range=60d'
  subprocess.run(['curl','-sSL','--max-time','60','-A','Mozilla/5.0',u,'-o',str(p)])
 try:
  r=json.loads(p.read_bytes())['chart']['result'][0]
  print(s,len(r['timestamp']),flush=True)
 except Exception:print(s,'failed',flush=True)
with cf.ThreadPoolExecutor(8) as pool:list(pool.map(fetch,dict.fromkeys([*SYMBOLS.values(),'6N=F'])))
