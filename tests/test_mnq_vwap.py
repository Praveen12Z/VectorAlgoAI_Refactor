import unittest
import pandas as pd
import numpy as np
from scripts.mnq_vwap import signals, simulate, score
from scripts.mnq_band_iteration import features, replay


class VwapTests(unittest.TestCase):
    def setUp(self):
        self.x=np.tile([100.,102.,99.,100.],(40,1))
        self.events=[(i,"London",101,99,-1,"fade") for i in range(1,38,2)]

    def test_limit_no_six_trade_cap(self):
        self.x[:,1]=101
        self.x[:,2]=90
        d,t=simulate({"a":(self.x,self.events)},"both","fade",0,10)
        self.assertEqual(len(t),8)
        self.assertEqual(t.net.sum(),120)
        self.assertEqual(score(d)["five_six"],0)

    def test_stop_limit(self):
        self.x[2::2,1]=200
        self.x[1::2,1]=140
        d,t=simulate({"a":(self.x,self.events)},"both","fade",0,10)
        self.assertEqual(t.net.sum(),-300)

    def test_no_future_session(self):
        times=pd.date_range("2026-10-12 02:00",periods=40,freq="5min",tz="America/New_York")
        v=np.ones(40)
        r=signals(self.x,times,v,{"Asia":(times[10],101)})
        self.assertTrue(r)
        self.assertTrue(all(i>=10 for i,name,*rest in r if name=="Asia"))

    def test_feature_prefix(self):
        x=np.tile([100.,101.,99.,100.],(50,1))
        x[19]=[100,100,94,95]
        x[20]=[95,111,95,110]
        x[21]=[110,116,108,115]
        v=np.ones(50)
        self.assertEqual(features(x,v)[0],features(x[:23],v[:23])[0])

    def test_budget_clips_stop(self):
        self.x[2,2]=10
        self.x[3,2]=10
        signals=[(1,1,100,0,{"squeeze":True})]
        d,t=replay({"a":(self.x,signals)},"clip_squeeze")
        self.assertEqual(t.net.sum(),-120)
