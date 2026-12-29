"""Release gates for position risk, intent, daily candles and price boundaries."""
from types import SimpleNamespace

import pandas as pd
import pytest
from fastapi import HTTPException

from api.main import Idea, compile_idea
from api.robustness import portfolio
from core.backtester_adapter import _build_exits, _resolve_bar_exit
from core.data_loader import _eur_days
from core.strategy_catalog import CATALOG


def compile_prompt(text):
    return compile_idea(Idea(name="Boundary", text=text, market="NAS100", timeframe="1h",
                            years=1, holdout=30, spread=1, slippage=.5, commission=0))


@pytest.mark.parametrize("value", [".5", "0,5", "0.5", ",5"])
def test_risk_both_syntaxes(value):
    prompt = CATALOG[0]["prompt"].replace("0.5%", value + "%")
    assert compile_prompt(prompt)["risk"]["risk_per_trade_pct"] == .5
    short = compile_prompt(f"Short: close < SMA20; Stop: 1 ATR14; Target: 2R; Risk: {value}%; Account: 25000")
    assert short["risk"]["risk_per_trade_pct"] == .5
    assert short["entry"]["short"] and not short["entry"]["long"]


@pytest.mark.parametrize("invalid", ["-0.5%", "0%", "101%", "0.5% or 1%", "1..2%", "0.5"])
def test_ambiguous_risk(invalid):
    with pytest.raises(HTTPException) as exc:
        compile_prompt(CATALOG[0]["prompt"].replace("0.5%", invalid))
    assert exc.value.status_code == 422


def test_reversed_ema_and_inclusive_rsi():
    prompt = CATALOG[0]["prompt"].replace("EMA20 is above EMA50","EMA50 is above EMA20")
    rules = compile_prompt(prompt.replace("above 50", "at or below 30"))["entry"]["long"]
    assert rules[0] == dict(left="ema20", op="<", right="ema50")
    assert rules[-1] == dict(left="rsi14", op="<=", right=30)


def test_no_near_miss_as_touch():
    cfg = SimpleNamespace(raw={"exit":{"long":[
        dict(type="atr_sl",atr_col="basis",multiple=1),
        dict(type="fill_rr_tp",multiple=2)]}})
    sl,tp,_ = _build_exits(dict(close=1.07921,basis=.0015),cfg,"long")
    assert (sl,tp)==(1.07771,1.08221)
    pos = SimpleNamespace(direction="long",sl=sl,tp=tp)
    bar = dict(open=1.07921, low=1.07772, high=1.08220)
    assert _resolve_bar_exit(pos,bar)==(None,None)
    assert _resolve_bar_exit(pos,dict(bar,high=tp))==("TP",tp)
    assert _resolve_bar_exit(pos,dict(bar,low=sl,high=tp))==("SL",sl)


def test_daily_boundaries_and_invalid_quotes():
    idx = pd.date_range("2026-07-01 10:00", periods=48, freq="h", tz="UTC")
    bars = pd.DataFrame(dict(open=1.,low=.9,high=1.2,close=1.1,volume=1),index=idx)
    result = _eur_days(bars,idx[-1])
    assert list(result.index) == [pd.Timestamp("2026-07-02")]
    assert result.iloc[0].volume == 24
    assert "hourly" in result.attrs["price_source"]
    bars.iloc[20,1] = 2.
    with pytest.raises(ValueError):
        _eur_days(bars,idx[-1])


def test_common_dates_after_initial_date():
    leg = pd.Series([.001]*31)
    assert portfolio([leg,leg],[.5,.5])["days"] == 30
    with pytest.raises(ValueError,match="30"):
        portfolio([leg,leg.drop(1)],[.5,.5])
