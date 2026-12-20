import unittest
import numpy as np
import pandas as pd
from run import replay, DATES, SPEC, ROOT


class SharedLimits(unittest.TestCase):
    def sample(self,side):
        markets={}
        for s,idx in [("GC",0),("CL",2)]:
            x=np.tile([100.,110.,90.,100.],(24,1))
            x[:,2 if side==1 else 1]=100.
            m=np.arange(24)*5+120
            ev=[(m[i],s,i,1) for i in range(idx,23,4)]
            markets[s]={d:(x,m,ev) for d in DATES[:2]}
        return replay(markets)

    def test_profit_and_reset(self):
        d,t=self.sample(1)
        self.assertEqual(list(d.net),[100,100])
        self.assertEqual(list(t.net),[32,32,32,4]*2)

    def test_loss_and_reset(self):
        d,t=self.sample(-1)
        self.assertEqual(list(d.net),[-100,-100])
        self.assertEqual(list(t.net),[-53,-47]*2)

    def test_trade_audit(self):
        t=pd.read_csv(ROOT/"trades.csv")
        d=pd.read_csv(ROOT/"days.csv").set_index("day")
        net=((t["fill"]-t.price)*t.feed_side/t.symbol.map(lambda s: SPEC[s][1])-3).round(2)
        np.testing.assert_allclose(t.net,net)
        np.testing.assert_allclose(t.day_net,t.groupby("day").net.cumsum(),atol=1e-8)
        np.testing.assert_allclose(d.net,t.groupby("day").net.sum().reindex(d.index,fill_value=0))
        assert (t.day_net-t.net).abs().max()<100
        assert (t.entry_min>t.groupby("day").exit_min.shift().fillna(-1)).all()
