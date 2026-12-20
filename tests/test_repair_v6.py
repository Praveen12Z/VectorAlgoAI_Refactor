import unittest
from unittest.mock import patch
import pandas as pd
from api.main import Idea, compile_idea
from api.repair import investigate, proposals
from api.repair_evidence import drawdown_shuffle, research_check
from core.backtester_adapter import ExecutionCostModel
from core.data_loader import _safe_period, _yf_interval_for_timeframe
if __package__:
    from .test_repair import run_fixture
else:
    from test_repair import run_fixture


class RepairV6(unittest.TestCase):
    def test_atr_changes_are_reviewed(self):
        idea = Idea(name="Test",market="CL",timeframe="5m",years=1,holdout=30,paired=True,
                    text="Long: close > open; Stop: 1.5 ATR14; Target: 2R; Risk: 0.5%; Account: 50000",
                    spread=.01,slippage=.01,commission=5,repair=True)
        self.assertEqual(_safe_period("5m",1),"60d")
        self.assertEqual(_yf_interval_for_timeframe("5m"),"5m")
        variants = [p for k,p in proposals(idea,compile_idea(idea)) if k.startswith("ATR stop")]
        self.assertEqual(len(variants),2)
        for p in variants:
            cfg = compile_idea(idea.model_copy(update=p))
            self.assertEqual(cfg["risk"],compile_idea(idea)["risk"])
            self.assertEqual(cfg["execution_v2"]["multiplier"],1000)
            self.assertTrue(p["text"].endswith("ATR14; Target: 2R; Risk: 0.5%; Account: 50000"))

    def test_original_must_survive_stress(self):
        strong = dict(num_trades=60,profit_factor=2,total_return_pct=3,max_drawdown_pct=-4,without_best=2)
        ledger = pd.DataFrame(dict(pnl=[1.,-0.5]*30,trading_cost=.01,exit_reason="TP",
                              signal_time=1,exit_time=2))
        part = dict(metrics=strong,trades=ledger,period=[0,1,70])
        v = dict(development=part,holdout=part,passed=True)
        f = pd.DataFrame(index=pd.date_range("2020",periods=100,freq="h",tz="UTC"))
        with patch("api.repair.score",side_effect=[strong,dict(strong,without_best=-1)]) as score:
            r = investigate(None,f,v,[],ExecutionCostModel(.01),lambda p,f:(f,None))
        self.assertEqual([len(c.args[0]) for c in score.call_args_list],[70,30])
        self.assertIn("failed holdout",r["conclusion"])
        self.assertFalse(r["automation_allowed"])
        self.assertNotIn("patch",r)

    def test_shuffle_includes_initial_peak(self):
        self.assertEqual(drawdown_shuffle([-2,-5])["p95"],7)
        self.assertEqual(drawdown_shuffle([1,2,-3]),drawdown_shuffle([1,2,-3]))
        self.assertRaises(ValueError,drawdown_shuffle,[float("nan")])

    def test_screen_is_not_automation(self):
        a = run_fixture()["regime_analysis"]["repair_v1"]
        self.assertEqual(a["version"],6)
        self.assertEqual(a["research_status"],"more_evidence")
        self.assertIn("hour_utc",a["development_breakdown"])
        self.assertEqual(a["holdout_shuffle"]["runs"],10000)
        self.assertEqual(a["holdout_shuffle"]["trades"],a["holdout"]["num_trades"])
        self.assertFalse(a["automation_allowed"])

    def test_thresholds(self):
        r = {}
        m = dict(num_trades=250,profit_factor=1.31)
        f = pd.DataFrame(index=pd.date_range("2020",periods=800))
        trades = pd.DataFrame(dict(pnl=[2,-1]*125))
        research_check(r,f,m,m,trades)
        self.assertEqual(r["research_status"],"forward_test_only")
        research_check(r,f,m,dict(m,profit_factor=1.30),trades)
        self.assertEqual(r["research_status"],"more_evidence")
