import unittest
from types import SimpleNamespace
from unittest.mock import patch

import pandas as pd

from api.main import Idea, compile_idea
from api.pairs import combine, schedule, trend_filter
from api.repair import proposals, investigate
from core.backtester_adapter import ExecutionCostModel

RULES = ("Long: close > highest20 and RSI14 > 70 or close > EMA20; "
         "Short: RSI14 < 30; Stop: 1.5 ATR14; Target: 2R; Risk: 0.5%; Account: 25000")


class TestPairs(unittest.TestCase):
    def test_numeric_splices_preserve_risk_and_conflicts_are_rejected(self):
        a = {"text": RULES.replace("70", "65")}
        b = {"text": RULES.replace("2R", "1.5R")}
        self.assertEqual(combine(RULES, a, b)["text"], a["text"].replace("2R","1.5R"))
        self.assertIsNone(combine(RULES, a, {"text": RULES.replace("70","60")}))
        self.assertIsNone(combine(RULES, {"zones":"standard"}, {"zones":"early"}))
        self.assertIsNone(combine(RULES, {"session":"Tokyo"}, {"session":"London"}))
        self.assertIsNone(combine(RULES, {"cooldown":1}, {"cooldown":3}))

    def test_regime_preserves_each_or_branch_and_session_choice(self):
        idea=Idea(name="pairs",market="NAS100",timeframe="1h",years=1,holdout=30,
                  text=RULES,spread=1,slippage=.5,commission=0,repair=True,paired=True)
        choices=list(proposals(idea,compile_idea(idea)))
        self.assertEqual({p["session"] for _,p in choices if "session" in p},
                         {"London","New York","Tokyo"})
        changed=combine(RULES,{"text":trend_filter(RULES)},{"text":RULES.replace("70","65")})
        cfg=compile_idea(idea.model_copy(update=changed))["flex_v1"]
        self.assertEqual(len(cfg["long"]),2)
        for group in cfg["long"]:
            self.assertEqual(group[-1],["close",">","ema50"])
        self.assertEqual(cfg["short"][0][-1],["close","<","ema50"])
        self.assertIn("65",changed["text"])
        for update in ({"session":"London"},{"timeframe":"1d"},{"paired":False}):
            v=idea.model_copy(update=update)
            self.assertFalse(any("session" in p for _,p in proposals(v,compile_idea(v))))

    def test_schedule_is_bounded(self):
        changes=[("wait",{"cooldown":1}),("wait longer",{"cooldown":3}),
                 ("zone",{"zones":"early"}),("session",{"session":"London"}),
                 ("target",{"text":RULES.replace("2R","1.5R")})]
        pairs=schedule(RULES,changes)
        self.assertEqual(len(pairs),3)
        self.assertEqual(pairs[0][2],(0,2))

    def run_case(self,later,drawdown=-4,component_n=50):
        base=dict(num_trades=60,total_return_pct=-1,profit_factor=.8,max_drawdown_pct=-10,without_best=-2)
        single=dict(base,num_trades=component_n,total_return_pct=1,profit_factor=1.05,max_drawdown_pct=-5)
        pair=dict(base,total_return_pct=4,profit_factor=1.6,max_drawdown_pct=drawdown,without_best=3)
        v={"development":{"metrics":base,"period":[1,2,210]},"holdout":{"metrics":base}}
        f=pd.DataFrame({"bar":list(range(210))+[later]*90})
        def build(p,frame):
            return frame,p
        calls=[]
        def score(frame,p,costs,capture=None):
            if frame.index[0]==210:
                calls.append(p)
                return pair if frame.bar.iloc[0] else base
            return [base,single,pair][len(p)]
        with patch("api.repair.score",side_effect=score):
            result=investigate(SimpleNamespace(paired=True,text=RULES),f,v,
                   [("wait",{"cooldown":1}),("zone",{"zones":"early"})],
                   ExecutionCostModel(.01),build)
        return result,calls

    def test_only_frozen_pair_reaches_holdout_and_no_retry(self):
        good,g_calls=self.run_case(1)
        bad,b_calls=self.run_case(0)
        self.assertEqual(good["trials"],bad["trials"])
        self.assertEqual(good["selected_index"],2)
        self.assertEqual(good["selected"],bad["selected"])
        self.assertEqual(good["patch"],{"cooldown":1,"zones":"early"})
        self.assertEqual(g_calls,[good["patch"]]*2)
        self.assertEqual(b_calls,[good["patch"]])
        self.assertNotIn("patch",bad)
        self.assertEqual(good["trials"][2]["return_gain_pp"],3)

    def test_pair_must_beat_components_and_have_evidence(self):
        for args in ({"drawdown":-6},{"component_n":10}):
            result,calls=self.run_case(1,**args)
            self.assertFalse(calls)
            self.assertNotIn("selected",result)
