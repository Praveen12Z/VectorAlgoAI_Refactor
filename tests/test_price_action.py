import unittest, json
import pandas as pd
import numpy as np
from api.price_action import analyze, scan
from api.flexible import compile_rules, features
from api.replay import snapshot
from core.strategy_config import parse_strategy_yaml
from core.strategy_contract import contract_gate_issues, approve_strategy_contract
from core.backtester_adapter import ExecutionCostModel
from core.validation_engine import run_chronological_validation
import yaml


def frame(n=80):
    return pd.DataFrame(
        dict(open=100.0, high=101.0, low=99.0, close=100.0),
        index=pd.date_range("2020", periods=n, freq="h", tz="UTC"),
    )


class PriceTests(unittest.TestCase):
    def test_supply_demand(self):
        for side in ("demand", "supply"):
            f = frame()
            f.iloc[15:18] = [100, 100.3, 99.7, 100]
            f.iloc[18] = [100, 105, 100, 104]
            f.iloc[19:21] = [103, 104, 100, 102]
            if side == "supply":
                f = 200 - f
                f[["high", "low"]] = f[["low", "high"]]
            s = analyze(f)
            self.assertTrue(s[side + " formed"].iloc[18])
            self.assertEqual(list(s[side + " rejection"].iloc[18:21]), [0, 1, 0])
            self.assertTrue(pd.isna(s[side + " low"].iloc[20]))

    def test_pivot_and_invalidation(self):
        f = frame()
        f.iloc[18] = [100, 101, 95, 100]
        f.iloc[21] = [100, 101, 94, 98]
        f.iloc[22] = [98, 99, 93, 94]
        s = analyze(f)
        self.assertEqual(list(s["support formed"].iloc[18:21]), [0, 0, 1])
        self.assertTrue(s["sweep low"].iloc[21])
        self.assertTrue(s["break down"].iloc[22])
        self.assertTrue(pd.isna(s["support low"].iloc[23]))

    def test_patterns_and_prefix(self):
        f = frame()
        f.iloc[19] = [101, 101, 98, 99]
        f.iloc[20] = [98, 103, 97, 102]
        s = analyze(f)
        self.assertTrue(s["bullish engulfing"].iloc[20])
        self.assertTrue(s["outside bar"].iloc[20])
        for end in (20, 21, 22, 23, 24, 38, 64):
            pd.testing.assert_frame_equal(analyze(f.iloc[:end]), s.iloc[:end])
        result = scan(f)
        self.assertEqual(result[-1]["time"], f.index[-2].isoformat())
        json.dumps(result, allow_nan=False)

    def test_engine(self):
        f = frame(600)
        x = 100 + 5 * np.sin(np.arange(len(f)) * 0.3)
        f["open"] = x
        f["close"] = np.roll(x, -1)
        f["high"] = f[["open", "close"]].max(axis=1) + 0.1
        f["low"] = f[["open", "close"]].min(axis=1) - 0.1
        d = compile_rules(
            "Long: three bullish bars AND close > open; Short: three bearish bars; Exit long: close < open; Stop: 2 points; Target: 2R; Risk: 0.5%; Account: 25000",
            "MNQ",
            "1h",
        )
        self.assertFalse(contract_gate_issues(d))
        cfg = parse_strategy_yaml(
            yaml.safe_dump(approve_strategy_contract(d, assumptions_accepted=True))
        )
        f = features(f, cfg)
        r = run_chronological_validation(f, cfg, ExecutionCostModel(0.01, 0.01, 0))
        trades = r["full"]["trades"]
        self.assertEqual(set(trades.direction), {"long", "short"})
        replay = snapshot(f, cfg, trades.to_dict("records"))
        self.assertTrue(
            all(
                t and any("Confirmed" in why for why in t["why"])
                for t in replay["trades"]
            )
        )
        self.assertTrue((trades.entry_time > trades.signal_time).all())
