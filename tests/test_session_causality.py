from core.session_rejection import rejection_features
from core.backtester_adapter import run_backtest_v2,ExecutionCostModel
from types import SimpleNamespace
from api.replay import snapshot
import pandas as pd
dates=pd.date_range('2026-03-06 09:30',periods=26,freq='15min',tz='America/New_York').append(pd.date_range('2026-03-09 09:30',periods=26,freq='15min',tz='America/New_York'))
f=pd.DataFrame(dict(open=100.,high=101.,low=99.,close=100.,volume=100),index=dates)
f.iloc[26,1]=102.
cfg=SimpleNamespace(timeframe='15m',raw=dict(session_rejection=dict(buffer_points=.25),entry=dict(short=[dict(left='prior_session_rejection',op='==',right=1)]),exit=dict(short=[dict(type='signal_price_sl',column='rejection_stop'),dict(type='fill_rr_tp',multiple=2)]),risk=dict(capital=25000,risk_per_trade_pct=.5)))
import pytest

def run(bars):
    return run_backtest_v2(bars,cfg,ExecutionCostModel(.01,0,0))[3]

def test_no_afternoon_information_at_morning_entry():
    full = rejection_features(f, .25)
    for stop in range(27,53):
        earlier = rejection_features(f.iloc[:stop],.25)
        pd.testing.assert_series_equal(earlier.prior_session_rejection,full.prior_session_rejection.iloc[:stop])
    assert full.iloc[26].prior_session_rejection == 1
    assert run(f.iloc[:29]).iloc[0].entry_time == dates[27]

def test_prior_and_current_session_gaps():
    assert run(f.drop(dates[19])).empty
    assert run(f.drop(dates[27])).empty
    with pytest.raises(ValueError,match="Missing 15-minute"):
        run(f.drop(dates[36]))

def test_close_across_daylight_saving_transition():
    ledger = run(f)
    assert len(ledger)==1
    trade=ledger.iloc[0]
    assert trade.exit_reason=="session_close"
    assert trade.exit_time==pd.Timestamp("2026-03-09T20:00:00Z")
    snap=snapshot(f,cfg,ledger.to_dict("records"))
    assert snap["trades"][0]["exit"]==51
    assert pd.Timestamp(snap["bars"][51][0])==trade.exit_time-pd.Timedelta(minutes=15)
