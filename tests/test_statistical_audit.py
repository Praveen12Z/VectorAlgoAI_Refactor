import unittest
import json
import numpy as np
import pandas as pd
from api.statistical_audit import audit, design, outcomes, summarize, predict


class StatisticsTests(unittest.TestCase):
    def setUp(self):
        dates = pd.date_range('2026-01-01', periods=800, freq='5min', tz='UTC')
        close = 100+np.sin(np.arange(800)/11)
        self.x = pd.DataFrame(dict(close=close,high=close+1,low=close-1),index=dates)
        def segment(i):
            return dict(trades=pd.DataFrame(dict(signal_time=dates[i],entry_time=dates[i+1],
                exit_time=dates[i+2], direction="long", pnl=np.where(i%8==0, 3., -2.),risk_amount=2.)))
        self.val = dict(development=dict(segment(np.arange(40,520,4)),period=(None,None,520)),
                        holdout=segment(np.arange(520,760,4)))

    def test_constant_and_small(self):
        self.assertEqual(summarize(np.array([])),dict(n=0))
        self.assertNotIn('low',summarize(np.ones(29)))
        s=summarize(np.ones(30))
        self.assertEqual((s['low'],s['high'],s['draws']),(1,1,2000))
        self.assertEqual(summarize(np.array([10,-2,-2]))['without_best'],-2)

    def test_cost_adjusted_r_and_invalid_risk(self):
        d=self.val['development']['trades']
        self.assertEqual(outcomes(d)[:2].tolist(),[1.5,-1])
        d.loc[0,"risk_amount"]=0
        with self.assertRaises(ValueError):
            outcomes(d)

    def test_repeatable(self):
        s=audit(self.x,self.val)
        json.dumps(s,allow_nan=False)
        self.assertEqual(s,audit(self.x,self.val))
        self.assertEqual(s['models']['test'],60)
        self.assertAlmostEqual(s['models']['base_brier'],.25)
        self.assertAlmostEqual(s['models']['base_rmse'],1.25)

    def test_later_prices_cannot_change_past_features_or_predictions(self):
        d=self.val["development"]["trades"]
        h=self.val["holdout"]["trades"]
        train=design(self.x,d)
        hold=design(self.x,h)
        self.x.iloc[521:]*=9
        np.testing.assert_equal(train,design(self.x,d))
        revised=design(self.x,h)
        np.testing.assert_equal(hold[0],revised[0])
        for a,b in zip(predict(train,outcomes(d),hold),predict(train,outcomes(d),revised)):
            self.assertAlmostEqual(a[0],b[0])

    def test_purge_boundary_and_same_bar(self):
        d=self.val["development"]["trades"]
        d.loc[119,"exit_time"]=self.x.index[520]
        self.assertNotIn('models',audit(self.x,self.val))
        d.loc[119,"exit_time"]=self.x.index[519]
        d.loc[0,"signal_time"]=d.loc[0,"entry_time"]
        self.assertNotIn('models',audit(self.x,self.val))

    def test_single_class_or_tiny_sample(self):
        self.val["development"]["trades"]["pnl"]=1.
        self.assertNotIn("models",audit(self.x,self.val))
        self.val["holdout"]["trades"]=pd.DataFrame()
        self.assertNotIn("models",audit(self.x,self.val))

    def test_known_signal_improves_both_scores(self):
        d=np.tile([-1.,1.],60)
        p,r=predict(d[:,None],d,d[:30,None])
        self.assertLess(float(np.mean((p-(d[:30]>0))**2)),.25)
        self.assertLess(float(np.mean((r-d[:30])**2)),1.)
