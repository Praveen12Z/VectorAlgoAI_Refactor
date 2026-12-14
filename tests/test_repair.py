import unittest
from unittest.mock import patch
import numpy as np
import pandas as pd
from api.main import Idea, compile_idea, simulate
from api.repair import proposals

def run_fixture(mode="recover",enable=True,n=400,paired=False):
    # Synthetic candles designed to hit a 1.5R target but miss 2R.
    i=np.arange(n)
    good=(i%5<3)
    if mode=="reject":
        good[i>=int(.7*n)]=False
    if mode=="bad":
        good[:]=False
    prices=pd.DataFrame(dict(open=100.,high=np.where(good,101.7,100.3),
        low=np.where(good,99.9,98.9),close=100.1,volume=100),
        index=pd.date_range("2025",periods=n,freq="D" if paired else "h",tz="UTC"))
    idea=Idea(name="Fixture",market="NAS100",timeframe="1d" if paired else "1h",years=1,holdout=30,
              text="Long: close > open; Stop: 1 points; Target: 2R; Risk: 0.1%; Account: 25000",
              spread=.01,commission=0,slippage=0,repair=enable,paired=paired)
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
        strong=dict(without_best=1,num_trades=60,profit_factor=1.5,total_return_pct=3,max_drawdown_pct=-5)
        weak=dict(strong,profit_factor=.8,total_return_pct=-1,max_drawdown_pct=-8)
        costs=ExecutionCostModel(.01)
        validation={"development":{"metrics":strong,"period":[1,2,70]},"holdout":{"metrics":weak}}
        frame=pd.DataFrame({"n":range(100)})
        build=lambda p,f:(f,None)
        self.assertEqual(investigate(None,frame,validation,[("wait",{})],costs,build)["trials"],[])
        validation["development"]["metrics"]=weak
        with patch("api.repair.score",side_effect=[strong]+[weak]*3+[strong]*5+[weak]) as score:
            r=investigate(None,frame,validation,[("wait",{"cooldown":1})],costs,build)
            self.assertEqual([len(c.args[0]) for c in score.call_args_list],[70,23,23,24,23,23,24,70,30,30])
            self.assertEqual(score.call_args_list[-1].args[2].spread_points,.02)
            self.assertNotIn("patch",r)
            self.assertIn("double costs",r["conclusion"])
    def test_isolated_windfall_and_sparse_windows(self):
        from api.repair import stability
        def m(n,x):
            return dict(num_trades=n,total_return_pct=x)
        base=[m(15,-1)]*3
        self.assertIsNone(stability(base,[m(15,100),m(15,-2),m(15,-3)])[1])
        self.assertIsNone(stability(base,[m(15,1),m(15,1),m(9,1)])[1])
        self.assertEqual(stability(base,[m(15,1),m(15,1),m(15,-1)])[1],2)

    def test_concentration_and_sparse_original(self):
        from api.repair import investigate
        from core.backtester_adapter import ExecutionCostModel
        strong=dict(without_best=10,num_trades=60,profit_factor=1.5,total_return_pct=3,max_drawdown_pct=-5)
        weak=dict(strong,profit_factor=.8,total_return_pct=-1,max_drawdown_pct=-8)
        v={"development":{"metrics":weak,"period":[1,2,70]},"holdout":{"metrics":dict(weak,num_trades=3)}}
        args=(None,pd.DataFrame({"n":range(100)}),v,[("wait",{"cooldown":1})],ExecutionCostModel(.01),lambda p,f:(f,None))
        with patch("api.repair.score",return_value=dict(strong,without_best=-1)):
            r=investigate(*args)
            self.assertNotIn("selected",r)
            self.assertIn("One trade",r["trials"][0]["reason"])
        with patch("api.repair.score",side_effect=[strong]+[weak]*3+[strong]*5):
            r=investigate(*args)
            self.assertNotIn("patch",r)
            self.assertIn("fair comparison",r["conclusion"])

    def test_zone_funnel(self):
        from api.price_action import analyze
        f=pd.DataFrame(dict(open=100.,high=101.,low=99.,close=100.),index=pd.date_range("2025",periods=60,freq="h"))
        f.iloc[19]=[100,106,100,105]
        s=analyze(f,"standard")
        self.assertTrue((s["_zone_ready"]>=s["_zone_base"]).all())
        self.assertTrue((s["_zone_base"]>=s["supply formed"]+s["demand formed"]).all())
        self.assertEqual(s["demand formed"].iloc[19],1)
        self.assertEqual(s["_zone_base"].iloc[20],0)

    def test_calendar_weeks_include_inactive_gaps(self):
        from api.repair import week_count
        f = pd.DataFrame(index=pd.to_datetime(["2025-01-05","2025-01-13"],utc=True))
        self.assertEqual(week_count(f),3)

    def test_entry_changes_do_not_alter_exit_or_risk(self):
        from api.repair import entry_changes
        suffix = "; Exit: RSI14 < 35; Risk: 0.5%; Stop: 1 ATR14"
        changes = list(entry_changes("Long: RSI14 > 70 and close > highest20"+suffix))
        self.assertEqual([x["text"] for _,x in changes], [
            "Long: RSI14 > 65 and close > highest20"+suffix,
            "Long: RSI14 > 70 and close > highest15"+suffix])

    def test_sparse_development_only(self):
        from api.repair import investigate
        from core.backtester_adapter import ExecutionCostModel
        frame = pd.DataFrame({"n":range(100)},index=pd.date_range("2025",periods=100,freq="h"))
        v = {"development":{"metrics":{"num_trades":4},"period":[1,2,70]}}
        metric = dict(num_trades=40,profit_factor=2,total_return_pct=2,max_drawdown_pct=-5,without_best=3)
        with patch("api.repair.score",return_value=metric) as score:
            r=investigate(None,frame,v,[("test",{})],ExecutionCostModel(.01),lambda p,f:(f,None))
        self.assertEqual(len(score.call_args.args[0]),70)
        self.assertTrue(r["exploratory"])
        self.assertEqual(len(r["trials"]),1)
        self.assertFalse({"selected","holdout","patch"} & r.keys())

    def test_weekly_goal_blocks_candidate(self):
        from api.repair import select
        metric = dict(num_trades=40,profit_factor=2,total_return_pct=2,max_drawdown_pct=-5,without_best=3)
        with patch("api.repair.score",return_value=metric):
            trials,selected,_=select(pd.DataFrame(),{},[("test",{})],None,lambda p,f:(f,None),41)
        self.assertIsNone(selected)
        self.assertIn("weekly",trials[0]["reason"])

    def test_early_zone_changes_only_breakout_threshold(self):
        from api.price_action import analyze
        f=pd.DataFrame(dict(open=100.,high=101.,low=99.,close=100.),index=pd.date_range("2025",periods=60,freq="h"))
        f.iloc[19]=[100,102.5,100,102.25]
        early=analyze(f,"early")
        self.assertEqual(early["demand formed"].iloc[19],1)
        self.assertEqual(analyze(f,"standard")["demand formed"].iloc[19],0)
        pd.testing.assert_frame_equal(early.iloc[:21],analyze(f.iloc[:21],"early"))

    def test_sparse_report_integration(self):
        r = run_fixture(n=80)["regime_analysis"]["repair_v1"]
        self.assertTrue(r["exploratory"])
        self.assertTrue(any("55 bars passed alone" in s for s in r["diagnosis"]))
        self.assertEqual(len(r["trials"]),4)
        self.assertNotIn("holdout",r)

    def test_next_open_session_and_final_bar(self):
        from api.repair import opportunities
        frame = pd.DataFrame(dict(trigger_long=[1,1,1,1],trigger_short=[0]*4),
                             index=pd.date_range("2025-01-06 13:30",periods=4,freq="h",tz="UTC"))
        self.assertEqual(opportunities(frame,"New York"),{(0,"long"),(1,"long"),(2,"long")})
        frame.index = frame.index - pd.Timedelta(hours=1)
        self.assertEqual(opportunities(frame,"New York"),{(1,"long"),(2,"long")})

    def test_screen_skips_unchanged_and_checks_late_options(self):
        from api.repair import prioritize
        from types import SimpleNamespace
        base=pd.DataFrame(dict(trigger_long=[0]*12,trigger_short=[0]*12),
                          index=pd.date_range("2025",periods=12,freq="h",tz="UTC"))
        def build(change,frame):
            frame.loc[frame.index[:change["n"]],"trigger_long"]=1
            return frame,None
        options=[(str(n),{"n":n}) for n in range(8)]
        selected,notes=prioritize(SimpleNamespace(session="Any"),{"metrics":{"num_trades":0}},
                                  base,base,options,build,10)
        self.assertEqual([x[0] for x in selected],["7","6","5","4","3"])
        self.assertTrue(any("10 trades short" in note for note in notes))
        self.assertFalse(base.trigger_long.any())

    def test_growth_cannot_override_drawdown_or_net_return(self):
        from api.repair import select
        base=dict(num_trades=40,profit_factor=1.05,total_return_pct=2,max_drawdown_pct=-5)
        for values in [dict(total_return_pct=1),dict(total_return_pct=3,max_drawdown_pct=-6)]:
            candidate={**base,"num_trades":120,"profit_factor":1.5,**values}
            with patch("api.repair.score",return_value=candidate):
                trials,best,_=select(pd.DataFrame(),base,[("more",{})],None,lambda p,f:(f,None),100)
            self.assertIsNone(best)
            self.assertEqual(trials[0]["reason"],"Lower return or deeper drawdown")

    def test_intraday_screen_is_invariant_to_future_bars(self):
        from api.repair import investigate
        from core.backtester_adapter import ExecutionCostModel
        from types import SimpleNamespace
        idx=pd.date_range("2025",periods=100,freq="h",tz="UTC")
        v={"development":{"metrics":{"num_trades":3},"period":[1,2,70]}}
        reports=[]
        for future in [0,1]:
            prices=pd.DataFrame(dict(trigger_long=[0]*70+[future]*30,trigger_short=[0]*100),index=idx)
            def build(change,frame):
                self.assertEqual(len(frame),70)
                frame.iloc[10,0]=1
                return frame,None
            idea=SimpleNamespace(text="Long: close > open",session="Any",min_weekly=5)
            with patch("api.repair.score",return_value={"num_trades":4}):
                r=investigate(idea,prices,v,[("entry",{})],ExecutionCostModel(.01),build,prices)
            reports.append((r["trials"],r["diagnosis"]))
            self.assertEqual(r["trials"][0]["shortfall"],1)
        self.assertEqual(*reports)

    def test_pair_acceptance_and_rejection_on_synthetic_prices(self):
        normal = run_fixture(paired=True)
        changed = run_fixture("reject", paired=True)
        original = run_fixture(enable=False, paired=True)
        self.assertEqual(normal["trade_records"], original["trade_records"])
        r, rejected = [record["regime_analysis"]["repair_v1"] for record in (normal, changed)]
        self.assertEqual(r["selected"],rejected["selected"])
        self.assertEqual(r["trials"],rejected["trials"])
        self.assertEqual(r["patch"]["cooldown"],1)
        self.assertIn("Target: 1.5R",r["patch"]["text"])
        self.assertGreater(r["stress"]["total_return_pct"],0)
        self.assertNotIn("patch",rejected)
        self.assertNotIn("stress",rejected)
