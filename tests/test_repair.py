import unittest
from unittest.mock import patch
import numpy as np
import pandas as pd
from api.main import Idea, compile_idea, simulate
from api.repair import proposals

def run_fixture(mode="recover",enable=True,n=400):
    # Synthetic candles designed to hit a 1.5R target but miss 2R.
    i=np.arange(n)
    good=(i%5<3)
    if mode=="reject":
        good[i>=int(.7*n)]=False
    if mode=="bad":
        good[:]=False
    prices=pd.DataFrame(dict(open=100.,high=np.where(good,101.7,100.3),
        low=np.where(good,99.9,98.9),close=100.1,volume=100),
        index=pd.date_range("2025",periods=n,freq="h",tz="UTC"))
    idea=Idea(name="Fixture",market="NAS100",timeframe="1h",years=1,holdout=30,
              text="Long: close > open; Stop: 1 points; Target: 2R; Risk: 0.1%; Account: 25000",
              spread=.01,commission=0,slippage=0,repair=enable)
    with patch("api.main.load_ohlcv",return_value=prices) as loader:
        result=simulate(idea,compile_idea(idea))
        loader.assert_called_once()
    return result

class TestRepair(unittest.TestCase):
    def test_candidate(self):
        r=run_fixture()
        report=r["regime_analysis"]["repair_v1"]
        self.assertEqual(len(report["trials"]),4)
        self.assertIn("1.5R",report["patch"]["text"])
        self.assertGreater(report["stress"]["total_return_pct"],0)
        base=run_fixture(enable=False)
        self.assertNotIn("repair_v1",base["regime_analysis"])
        self.assertEqual(base["trade_records"],r["trade_records"])
        self.assertNotEqual(base["record_hash"],r["record_hash"])
    def test_later_data_cannot_choose_candidate(self):
        a,b=[run_fixture(m)["regime_analysis"]["repair_v1"] for m in ("recover","reject")]
        self.assertEqual(a["trials"],b["trials"])
        self.assertEqual(a["selected"],b["selected"])
        self.assertNotIn("patch",b)
        self.assertNotIn("stress",b)
    def test_no_candidate(self):
        r=run_fixture("bad")["regime_analysis"]["repair_v1"]
        self.assertNotIn("selected",r)
        self.assertEqual(len(r["trials"]),4)
    def test_sparse(self):
        r=run_fixture(n=40)["regime_analysis"]["repair_v1"]
        self.assertEqual(r["trials"],[])
        self.assertIn("Too few",r["conclusion"])
    def test_strong_original_and_stress_failure(self):
        from api.repair import investigate
        from core.backtester_adapter import ExecutionCostModel
        strong=dict(num_trades=60,profit_factor=1.5,total_return_pct=3,max_drawdown_pct=-5)
        weak=dict(strong,profit_factor=.8,total_return_pct=-1,max_drawdown_pct=-8)
        costs=ExecutionCostModel(.01)
        validation={"development":{"metrics":strong,"period":[1,2,70]},"holdout":{"metrics":weak}}
        frame=pd.DataFrame({"n":range(100)})
        build=lambda p,f:(f,None)
        self.assertEqual(investigate(None,frame,validation,[("wait",{})],costs,build)["trials"],[])
        validation["development"]["metrics"]=weak
        with patch("api.repair.score",side_effect=[strong,strong,weak]) as score:
            r=investigate(None,frame,validation,[("wait",{"cooldown":1})],costs,build)
            self.assertEqual([len(c.args[0]) for c in score.call_args_list],[70,30,30])
            self.assertEqual(score.call_args_list[-1].args[2].spread_points,.02)
            self.assertNotIn("patch",r)
            self.assertIn("double costs",r["conclusion"])
