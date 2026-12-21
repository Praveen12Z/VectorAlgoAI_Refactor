from types import SimpleNamespace
import json

import numpy as np
import pandas as pd
import pytest
from fastapi import HTTPException

from api.main import Idea, compile_idea, simulate, unpack_replay
from api.robustness import holm, cscv, deflated, mean_p, portfolio, sequence, stats
from api.validation_lab import Check, frozen, history, paper, run_check, signature


@pytest.fixture(scope="module")
def fixture():
    rng = np.random.default_rng(42)
    idx = pd.date_range("2022-01-01", periods=3100, freq="4h", tz="UTC")
    close = 100 + np.cumsum(rng.normal(0, 0.27, len(idx)))
    x = pd.DataFrame(
        dict(open=close, high=close + 0.4, low=close - 0.4, close=close, volume=100),
        index=idx,
    )
    idea = Idea(
        name="sample",
        market="EURUSD",
        timeframe="4h",
        years=2,
        spread=0.001,
        slippage=0.001,
        commission=0,
        holdout=30,
        text="Long: close > SMA20; Stop: 1 ATR14; Target: 1.5R; Risk: 0.1%; Account: 25000",
    )
    with pytest.MonkeyPatch.context() as m:
        m.setattr("api.main.load_ohlcv", lambda *a: x)
        row = simulate(idea, compile_idea(idea))
    row["user_id"] = "test"
    return row, x


def invoke(row, action, **kw):
    db = SimpleNamespace(research_record=lambda u, k: row.copy())
    body = Check(record_hash=row["record_hash"], action=action, **kw)
    out = run_check(body, SimpleNamespace(user_id="test"), db, unpack_replay)
    json.dumps(out, allow_nan=False)
    return out


def test_holm_known_vector_and_bootstrap():
    assert holm([0.04, 0.01, 0.03, 1]) == pytest.approx([0.09, 0.04, 0.09, 1])
    assert mean_p(np.zeros(100)) == 1
    assert mean_p(np.arange(100, dtype=float)) < 0.01


def test_pbo_and_dsr():
    wave = np.tile([0.01, -0.01], 80)
    x = np.column_stack([wave - 0.001, wave + 0.001, wave])
    assert cscv(x) == dict(probability=0.0, splits=70, dropped=0)
    assert cscv(np.zeros((100, 5))) is None
    assert cscv(x[:79]) is None
    assert deflated(x, 3)["probability"] > deflated(x, 50)["probability"]
    assert deflated(x, 3)["winner"] == 1
    assert deflated(np.zeros((90, 3)), 3) is None
    change = np.repeat([0.002] * 4 + [-0.002] * 4, 20)
    assert cscv(np.column_stack([wave + change, wave - change]))["probability"] >= 0.45


def test_sequence_and_missing_sample():
    t = pd.DataFrame(dict(pnl=[1.0, -2.0, 3.0] * 20, risk_amount=[2.0] * 60))
    assert "dd50" not in sequence(t.iloc[:29], 100)
    s = sequence(t, 100)
    assert s == sequence(t, 100) and s["dd95"] >= s["dd50"] > 0
    assert s["draws"] == 2000 and s["low"] <= s["mean"] <= s["high"]
    assert stats([-0.2, 0.25])["drawdown"] == pytest.approx(20)


def test_portfolio_alignment_and_weight_drift():
    a = pd.Series(
        [0.0] * 32, index=pd.date_range("2024-01-01", periods=32).strftime("%Y-%m-%d")
    )
    b = a.copy()
    a.iloc[1:3] = [0.1, -0.1]
    result = portfolio([a, b], [0.6, 0.4])
    assert result["net"] == pytest.approx(-0.6)
    assert result["correlation"][0][1] is None
    with pytest.raises(ValueError):
        portfolio([a, b], [0.3, 0.3])
    with pytest.raises(ValueError):
        portfolio([a, b.iloc[:15]], [0.5, 0.5])


def test_historical_replay(fixture):
    row, _ = fixture
    out = invoke(row, "stress")
    assert [c["factor"] for c in out["holdout"]["cases"]] == [1, 1.5, 2, 3]
    assert out["development"]["n"] == row["development_metrics"]["num_trades"]
    assert out["holdout"]["cases"][0]["net"] == pytest.approx(
        row["holdout_metrics"]["total_return_pct"]
    )
    bad = dict(row, holdout_metrics={"num_trades": -1})
    with pytest.raises(ValueError, match="baseline"):
        invoke(bad, "stress")


def test_grid_does_not_read_holdout_prices(fixture):
    row, _ = fixture
    g = invoke(row, "grid")
    assert len(g["cells"]) == 9 and len(g["folds"]) == 3
    assert all(
        f["through"]
        < f["start"]
        <= f["end"]
        < row["execution_assumptions"]["holdout_start"]
        for f in g["folds"]
    )
    assert all(c["adjusted"] >= c["p"] for c in g["cells"])
    from copy import deepcopy

    changed = deepcopy(row)
    changed["regime_analysis"]["replay_v1"]["bars"][-1][1:] = [1000] * 4
    assert invoke(changed, "grid") == g


def test_validation_identity(fixture):
    row, _ = fixture
    with pytest.raises(HTTPException):
        invoke(dict(row, user_id="other"), "grid")
    with pytest.raises(ValueError):
        invoke(row, "portfolio", others=[row["record_hash"]])
    with pytest.raises(ValueError):
        frozen(dict(row, evidence_engine_version="obsolete"))
    cfg, _ = frozen(row)
    orig = signature(cfg)
    cfg.raw["exit"]["long"][0]["multiple"] = 8
    assert orig != signature(cfg)
    with pytest.raises(ValueError):
        history(dict(row, regime_analysis={}), cfg, unpack_replay)


def test_forward_excludes_old_signals_and_unfinished_bars(fixture):
    row, x = fixture
    cfg, cost = frozen(row)
    start = x.index[1200] + pd.Timedelta("1min")
    result = paper(x, cfg, cost, start, x.index[-1])
    assert result["closed"] > 0
    assert result["latest"] == str(x.index[-2])
    assert all(
        t["signal_time"] > start and t["exit_reason"] != "time_exit"
        for t in result["trades"]
    )
    assert paper(x, cfg, cost, start, x.index[1202])["pending"]
    assert result == paper(x.iloc[:-1], cfg, cost, start, x.index[-1])
    with pytest.raises(ValueError):
        paper(x, cfg, cost, x.index[300], x.index[-1])


def test_forward_clock_cannot_be_reset(monkeypatch, fixture):
    row, x = fixture
    issued = []

    def request(method, url, **kwargs):
        if method == "POST":
            assert kwargs["json"] == {"record_hash": row["record_hash"]}
            issued.append({"started_at": str(x.index[1500])})
        return SimpleNamespace(json=lambda: issued)

    db = SimpleNamespace(
        _request=request,
        public_headers={},
        url="test",
        research_record=lambda *args: row,
    )
    user = SimpleNamespace(user_id="test", access_token="fixture")
    body = Check(record_hash=row["record_hash"], action="start")
    a = run_check(body, user, db, unpack_replay)
    assert a == run_check(body, user, db, unpack_replay) and len(issued) == 1


def test_grid_refuses_noncausal_features(fixture, monkeypatch):
    import api.validation_lab as lab

    row, _ = fixture
    original = lab.build
    monkeypatch.setattr(lab, "build", lambda x, c: original(x, c).assign(leak=len(x)))
    with pytest.raises(ValueError, match="Earlier features"):
        invoke(row, "grid")


def test_cross_market_rejects_repeated_market(fixture):
    row, _ = fixture
    key = "e" * 64
    db = SimpleNamespace(research_record=lambda u, k: dict(row, record_hash=k))
    body = Check(record_hash=row["record_hash"], action="markets", others=[key])
    with pytest.raises(ValueError, match="distinct markets"):
        run_check(body, SimpleNamespace(user_id="test"), db, unpack_replay)
