import unittest
import numpy as np
import pandas as pd
import yaml
from api.flexible import compile_rules, features
from core.strategy_config import parse_strategy_yaml
from core.strategy_contract import contract_gate_issues, approve_strategy_contract
from core.backtester_adapter import ExecutionCostModel
from core.validation_engine import run_chronological_validation
from core.indicators import apply_all_indicators
from core.regime_analyzer import analyze_regime_shift

BASE = """Long: EMA9 crosses above EMA21 AND RSI14 > 50
Short: EMA9 crosses below EMA21 AND RSI14 < 50
Exit long: close < SMA10
Exit short: close > SMA10
Stop: 1.5 ATR14
Target: 2R
Hold: 8 bars
Account: 25000
Risk: 0.5%"""


class FlexTest(unittest.TestCase):
    def config(self, text=BASE):
        d = compile_rules(text, "NAS100", "1h")
        self.assertFalse(contract_gate_issues(d))
        approved = approve_strategy_contract(d, assumptions_accepted=True)
        self.assertFalse(contract_gate_issues(approved, True))
        return parse_strategy_yaml(yaml.safe_dump(approved))

    def test_runs(self):
        x = 100 + np.sin(np.arange(600) * 0.25) * 5
        df = pd.DataFrame(
            dict(open=x, close=x, low=x - 1, high=x + 1, volume=100),
            index=pd.date_range("2020", periods=600, freq="h", tz="UTC"),
        )
        cfg = self.config()
        f = features(apply_all_indicators(df, cfg), cfg)
        v = run_chronological_validation(f, cfg, ExecutionCostModel(0.01, 0.01, 0))
        analyze_regime_shift(f, cfg, v)
        trades = v["full"]["trades"]
        self.assertEqual(set(trades.direction), {"long", "short"})
        self.assertTrue((trades.entry_time > trades.signal_time).all())
        self.assertGreater(v["holdout"]["metrics"]["num_trades"], 0)
        prefix = features(df.iloc[:300], cfg)
        pd.testing.assert_series_equal(prefix.trigger_long, f.trigger_long.iloc[:300])
        both = self.config(
            "Long: close > 0 OR high > highest20; Short: close > 0; Stop: 2 points; Target: 2R; Risk: 1%; Account: 10000"
        )
        self.assertFalse(features(df, both).trigger_long.any())

    def test_reject(self):
        for text in [
            BASE + ";only before news",
            BASE + ";risk: 1%",
            BASE.replace("EMA9", "unknown"),
            BASE.replace("2R", "0R"),
            BASE.replace("EMA9", "EMA9999"),
        ]:
            with self.assertRaises(ValueError):
                self.config(text)

    def test_fill_prices_replay_and_exit(self):
        from api.replay import snapshot

        x = np.arange(100.0, 300.0)
        df = pd.DataFrame(
            dict(open=x, close=x, low=x - 0.1, high=x + 0.1, volume=100),
            index=pd.date_range("2020", periods=200, freq="h", tz="UTC"),
        )
        cfg = self.config(
            "Short: close > prevclose; Exit: close > open OR high > close; Stop: 5 points; Target: 2R; Risk: 1%; Account: 10000"
        )
        f = features(df, cfg)
        v = run_chronological_validation(f, cfg, ExecutionCostModel(0.01, 0.01, 0))
        trades = v["full"]["trades"]
        row = trades.iloc[0]
        self.assertEqual(row.entry_price, 102)
        self.assertEqual(row.exit_price, 103)
        self.assertLess(row.pnl, 0)
        snap = snapshot(f, cfg, trades.to_dict("records"))
        self.assertIn("Short", snap["trades"][0]["why"][0])

    def test_indicator_grammar(self):
        x = 100 + np.sin(np.arange(200))
        df = pd.DataFrame(
            dict(open=x, close=x, low=x - 0.1, high=x + 0.1, volume=100),
            index=pd.date_range("2020", periods=200, freq="h", tz="UTC"),
        )
        for term in [
            "upper20",
            "lower20",
            "highest10",
            "lowest10",
            "volsma20",
            "macd",
            "signal",
            "roc10",
            "stoch14",
            "rsi(14)",
            "atr10",
        ]:
            cfg = self.config(
                "Long: "
                + term
                + " > 0; Stop: 2 ATR14; Target: 2R; Risk: 1%; Account: 10000"
            )
            self.assertTrue(features(df, cfg).trigger_long.any())
