from matrix import replay,np
from sessions import run
from pathlib import Path
import tempfile,sys
# Both boundaries block the next signal. A gap through the stop stays uncapped.
ev=[(0,1,1,75,75,False),(2,3,1,75,75,False)]
x=np.array([[100,100,100,100],[100,160,100,150],[150,150,150,150],[100,200,30,100]],float)
assert replay(x,ev,3)==(100,1)
x[1]=100,170,25,90
assert replay(x,ev,3)==(-100,1)
x[1]=100,110,100,103
x[2]=30,40,25,30
assert replay(x,ev,3)==(-143,1)
x[1]=100,130,100,110
x[2]=110,110,110,110
x[3]=100,160,99,150
assert replay(x,[(0,1,1,25,20,False),ev[1]],3)==(100,2)
if len(sys.argv)>2:
 old=Path(sys.argv[2])
 with tempfile.TemporaryDirectory() as dest:
  sys.argv[2]=dest
  for s in ('MNQ=F','EURUSD=X','AAPL'):
   run(s)
   assert (Path(dest)/s).read_bytes()==(old/s).read_bytes()
print('Replay controls passed')
