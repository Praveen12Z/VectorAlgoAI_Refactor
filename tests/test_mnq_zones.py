import unittest
import numpy as np
from scripts.mnq_zones import session, metrics
import pandas as pd


class ZoneTests(unittest.TestCase):
    def setUp(self):
        self.x=np.tile([100.,160.,99.,100.],(24,1))
        self.sig={i:(1,80.,95.,0) for i in range(1,23)}

    def test_six_and_no_overlap(self):
        t=session(self.x,self.sig,5,5,120)
        self.assertEqual(len(t),6)
        self.assertEqual(t[0]["entry"],"02:10")
        self.assertTrue(all(a["exit_bar"]<b["signal"] for a,b in zip(t,t[1:])))

    def test_daily_cutoff(self):
        self.x[:,2]=40
        t=session(self.x,self.sig,25,30,90)
        self.assertEqual([a["net"] for a in t],[-53]*3)

    def test_zone_goal(self):
        t=session(self.x,self.sig,"zone",2,105)
        self.assertEqual([a["net"] for a in t],[81,24])
        self.assertEqual(t[-1]["running"],105)

    def test_joint_objective(self):
        d=pd.DataFrame(dict(net=[90,120,121,0],count=[5,6,6,0]))
        self.assertEqual(metrics(d)["both"],2)
