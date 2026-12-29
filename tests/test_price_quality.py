import pandas as pd
import pytest
from api.price_action import candle_quality, scan
from api.main import daily_range, daily_reference
from fastapi import HTTPException


def sample():
    return pd.DataFrame(dict(open=10.,high=11.,low=9.,close=10.,volume=100.),
                        index=pd.date_range("2026-01-01",periods=122,freq="5min",tz="UTC"))


def test_alerts():
    df = sample()
    df.iloc[20,1] = 21  # exactly six times the median
    df.iloc[21,1] = 24
    df.iloc[22,:4] = 29
    original = df.copy()
    result = candle_quality(df)
    assert (result["flagged"],result["large_range"],result["flat"],result["gap"]) == (3,1,1,2)
    pd.testing.assert_frame_equal(df,original)


def test_scanner_day_seed():
    df = sample()
    df.iloc[3,1] = 14
    df.iloc[100,1] = 20
    assert scan(df)[0]["daySeed"] == [14.,9.]


def test_daily_reference(monkeypatch):
    import yfinance
    monkeypatch.setattr(yfinance.Ticker,"history",lambda *a,**kw: sample())
    daily_reference.cache_clear()
    assert daily_range("MNQ")["high"] == 11
    with pytest.raises(HTTPException):
        daily_range("unsupported")
    daily_reference.cache_clear()
