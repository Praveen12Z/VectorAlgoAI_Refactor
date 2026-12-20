import unittest
import numpy as np
import pandas as pd
from study import session,signals,ROOT


class Limits(unittest.TestCase):
    def setUp(self):
        self.x=np.tile([100.,150.,99.,100.],(24,1))
        self.events=[(i,1,"breakout") for i in range(0,22,2)]

    def test_target_and_reset(self):
        for day in range(2):
            t=session(self.x,self.events,"breakout",50,35)
            self.assertEqual([r["net"] for r in t],[67,53])

    def test_loss(self):
        self.x[:,2]=40
        t=session(self.x,self.events,"breakout",50,35)
        self.assertEqual([r["net"] for r in t],[-103,-103,-94])

    def test_gap(self):
        self.x[1]=[100,101,99,100]
        self.x[2]=[20,21,19,20]
        t=session(self.x,self.events,"breakout",50,35)
        self.assertEqual(t[0]["net"],-163)

    def test_signal_prefix(self):
        x=np.tile([100.,101.,99.,100.],(70,1))
        x[52]=[100,121,99,120]
        self.assertIn((52,1,"breakout"),signals(x,np.ones(70)))
        self.assertEqual(signals(x[:55],np.ones(55)),[e for e in signals(x,np.ones(70)) if e[0]<54])

    def test_ledgers(self):
        for prefix in ("","sparse_"):
            t=pd.read_csv(ROOT/(prefix+"trades.csv"))
            d=pd.read_csv(ROOT/(prefix+"daily.csv")).set_index("day")
            self.assertTrue((t.signal<t.entry).all())
            self.assertTrue((2*t.side*(t["fill"]-t.price)-3==t.net).all())
            self.assertTrue((t.groupby("day").net.cumsum()==t.running).all())
            self.assertTrue((t.running-t.net).between(-300,120,inclusive="neither").all())
            self.assertTrue((t.groupby("day").net.sum().reindex(d.index,fill_value=0)==d.net).all())
