import unittest
from unittest.mock import patch
import pandas as pd
import numpy as np
from api.main import simulate,compile_idea,Idea,guest_summary
from api.price_action import analyze
from core.execution_profile import MissingInputs,allowed
from core.backtester_adapter import _resolve_bar_exit,Position
from types import SimpleNamespace
import json

def candles():
    n=500
    p=100+np.sin(np.arange(n)*.33)*5
    return pd.DataFrame(dict(open=p,high=p+2,low=p-2,close=p+.5,volume=100),index=pd.date_range("2025-01-01",periods=n,freq="h",tz="UTC"))

class Execution(unittest.TestCase):
    def simulate(self,market='NAS100',**kw):
        idea=Idea(name='Smoke',market=market,timeframe="1h",years=1,spread=0,slippage=0,commission=0,holdout=30,
          text=kw.pop('text','Long: close > open; Stop: 1 point; Target: 3R; Risk: 0.5%; Account: 25000').replace('1 point;', '1 points;'),**kw)
        def load(m,*a):
            f=candles()
            if m=="GBPUSD": f.close=1.25
            return f
        with patch("api.main.load_ohlcv",side_effect=load):
            r=simulate(idea,compile_idea(idea))
            json.dumps(r,allow_nan=False)
            return r["trade_records"]
    def test_sizing(self):
        for s,m in (("MNQ",2),("NQ",20),("ES",50),("MES",5),("MCL",100)):
            t=self.simulate(s)[0]
            self.assertEqual(t["size"],125//m)
            self.assertEqual(t["pnl"],-m*(125//m))
        self.assertEqual(self.simulate("CL"),[])
    def test_fx(self):
        self.assertAlmostEqual(self.simulate("EURGBP")[0]["size"],100)
        t=self.simulate("USDJPY")[0]
        self.assertAlmostEqual(t["size"],125*t["initial_stop"])
        self.assertAlmostEqual(t["pnl"],-125)
    def test_cooldown(self):
        r=self.simulate(cooldown=2)
        self.assertEqual(pd.Timestamp(r[1]["entry_time"])-pd.Timestamp(r[0]["exit_time"]),pd.Timedelta(hours=3))
    def test_open_hours(self):
        ts=pd.to_datetime(["2025-03-07T14:30Z","2025-03-10T13:30Z","2025-03-10T20:00Z","2025-03-09T14:00Z"])
        self.assertEqual(list(allowed(ts,"New York")),[True,True,False,False])
        t=self.simulate(session="London")
        self.assertTrue(all(8<=pd.Timestamp(i["entry_time"]).hour<17 for i in t))
    def test_gaps(self):
        for side,sign in [("long",1),("short",-1)]:
            p=SimpleNamespace(direction=side,sl=100-sign,tp=100+sign)
            for k,expected in [(2,("TP",p.tp)),(-2,("SL",100-2*sign)),(0,("SL",p.sl))]:
                self.assertEqual(_resolve_bar_exit(p,dict(open=100+k*sign,low=96,high=104)),expected)
    def test_standard(self):
        f=candles()
        s=analyze(f,"standard")
        pd.testing.assert_frame_equal(s.iloc[:200],analyze(f.iloc[:200],"standard"))
    def test_guest(self):
        with patch("api.main.load_ohlcv",return_value=candles()):
            for i,s in enumerate(("NAS100","EURUSD","XAUUSD","MNQ")):
                r=guest_summary(i,s,1,0)
                json.dumps(r,allow_nan=False)
                self.assertEqual(len(r["metrics"]),3)
    def test_volume_and_conversion(self):
        from core.execution_profile import prepare,profile
        cfg=SimpleNamespace(raw={"execution_v2":dict(session="Any"),"flex_v1":{"long":[[["volume",">",0]]]}})
        f=candles()
        f.iloc[3,4]=0
        with self.assertRaises(MissingInputs):
            prepare(f,cfg,1,None)
        cfg.raw={"execution_v2":dict(session="Any",**profile("EURGBP"))}
        cfg.timeframe="1h"
        with self.assertRaises(MissingInputs):
            prepare(f,cfg,1,lambda *args:f.iloc[1:])
    def test_older_zone_survives(self):
        f=candles()[["open","high","low","close"]].iloc[:80].copy()
        f.iloc[:]=[100,101,99,100]
        f.iloc[18]=[100,105,100,104]
        f.iloc[19:22]=[104,104.1,103.9,104]
        f.iloc[22]=[104,110,104,109]
        f.iloc[23:]=[109,110,108,109]
        f.iloc[24]=[109,110,104,109]
        s=analyze(f,"standard")
        self.assertTrue(s["demand rejection"].iloc[24])
        self.assertEqual(s["demand low"].iloc[68],99)
        self.assertTrue(pd.isna(s["demand low"].iloc[69]))
        self.assertTrue(pd.isna(analyze(f,"strict")["demand low"].iloc[25]))
