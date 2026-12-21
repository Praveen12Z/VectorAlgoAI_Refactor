from types import SimpleNamespace
import os
import pandas as pd
import numpy as np
import pytest

from core import data_loader as loader
from core.backtester_adapter import ExecutionCostModel, run_backtest_v2
from core.history_store import read_archive, fingerprint
from core.ledger_audit import reconcile
from core.research_diagnostics import explain, sample_plan
from core.validation_engine import _comparison_status

COST = ExecutionCostModel(0.25, 0.125, 1)


def candles(n=5):
    return pd.DataFrame(dict(open=100.,high=101.,low=99.,close=100.,volume=100,
                             trigger=[1]+[0]*(n-1),dist=2.),
                        index=pd.date_range("2024-01-01",tz="UTC",periods=n,freq="15min"))


def config(side="long"):
    return SimpleNamespace(raw=dict(
        entry={side:[dict(left="trigger",op="==",right=1)]},
        exit={side:[dict(type="atr_sl",atr_col="dist",multiple=1),
                    dict(type="fill_rr_tp",multiple=2)]},
        risk=dict(capital=10000,risk_per_trade_pct=1),
        execution_v2=dict(model="contracts",tick=.25,multiplier=2)))


@pytest.mark.parametrize("side",["long","short"])
@pytest.mark.parametrize("case",["stop","target","both","gap_stop","gap_win","timeout"])
def test_hand_calculated_fills(side,case):
    f=candles()
    direction=1 if side=="long" else -1
    # Signal close 100, next open 110. Only the signal bar has the intended stop basis.
    f.iloc[1:,0:4]=[110.,111.,109.,110.]
    f.iloc[1:,6]=30.
    if case in ("stop","both"):
        f.loc[f.index[1],"low" if direction==1 else "high"]=110-2*direction
    if case in ("target","both"):
        f.loc[f.index[1],"high" if direction==1 else "low"]=110+4*direction
    if case.startswith("gap"):
        f.iloc[2,0:4]=110+direction*(-5 if case=="gap_stop" else 7)
    m,_,_,trades=run_backtest_v2(f,config(side),COST)
    t=trades.iloc[0]
    # $100 budget, $4 stop + $2 round trip per contract = 16 contracts.
    points={"stop":-2,"both":-2,"target":4,"gap_stop":-5,"gap_win":4,"timeout":0}[case]
    expected=32*points-32
    assert (t.entry_time,t.entry_price,t["size"],t.risk_amount)==(f.index[1],110,16,96)
    assert (t.exit_price,t.trading_cost,t.pnl)==(110+direction*points,32,expected)
    assert t.rr==pytest.approx(expected/96)
    assert m["total_return_pct"]==pytest.approx(expected/100)
    assert m["max_drawdown_pct"]==pytest.approx(min(0,expected/100,-.32 if case.startswith("gap") else 0))
    assert m["ledger_audit"]["status"]=="reconciled"


def test_corrupt_ledger():
    f=candles()
    m,_,_,trades=run_backtest_v2(f,config(),COST)
    trades.loc[0,"trading_cost"]+=1
    with pytest.raises(ValueError,match="fees"):
        reconcile(f,trades,COST,m,10000)


def test_conflict_and_size():
    cfg=config()
    cfg.raw["entry"]["short"]=cfg.raw["entry"]["long"]
    m,_,_,trades=run_backtest_v2(candles(),cfg,COST)
    assert trades.empty and explain(m,trades)["blockers"]=={"conflicting_signals":1}
    m,_,_,trades=run_backtest_v2(candles(),config(),ExecutionCostModel(100))
    assert trades.empty and explain(m,trades)["blockers"]=={"size":1}


def test_turnover_and_shortfall():
    m,_,_,trades=run_backtest_v2(candles(),config(),COST)
    d=explain(m,trades)
    assert d["outcomes"][0]["loss_sum"]==-32
    assert any("Costs turned 1" in s for s in d["notes"])
    assert sample_plan(10,4,700,300)["estimated_fresh_holdout_bars"]==2100
    assert sample_plan(0,0,100,30)["estimated_fresh_holdout_bars"] is None


def test_history_and_expiry(tmp_path,monkeypatch):
    f=candles().iloc[:,:5]
    monkeypatch.setattr(loader,"DATA_DIR",str(tmp_path))
    monkeypatch.delenv("VA_HISTORY_DIR",raising=False)
    calls=[]
    def download(*args):
        calls.append(1)
        return f.copy()
    monkeypatch.setattr(loader,"_fetch_yfinance",download)
    for _ in range(2):
        assert fingerprint(loader.load_ohlcv("MNQ","15m"))==fingerprint(f)
    assert len(calls)==1
    os.utime(next(tmp_path.glob("*.csv")),(1,1))
    loader.load_ohlcv("MNQ","15m")
    assert len(calls)==2


def test_long_archive(tmp_path,monkeypatch):
    monkeypatch.setenv("VA_HISTORY_DIR",str(tmp_path))
    monkeypatch.setattr(loader,"DATA_DIR",str(tmp_path))
    f=candles(7000).iloc[:,:5]
    f.to_csv(tmp_path/"MNQ_15m.csv",index_label="timestamp")
    bars=loader.load_ohlcv("MNQ","15m",1)
    assert len(bars)==7000 and bars.index[-1]-bars.index[0]>pd.Timedelta(days=60)
    assert "archive" in bars.attrs["price_source"]
    assert loader.describe_coverage(bars,"MNQ","15m",1)["history_sha256"]==fingerprint(f)


@pytest.mark.parametrize("issue",["duplicate","missing","impossible","naive","reversed","overlap"])
def test_bad_archive(tmp_path,issue):
    f=candles()
    if issue=="duplicate": f=pd.concat([f,f])
    if issue=="missing": f.iloc[0,0]=np.nan
    if issue=="impossible": f.iloc[0,1]=90
    if issue=="naive": f.index=f.index.tz_localize(None)
    if issue=="reversed": f=f.iloc[::-1]
    if issue=="overlap": f.index=pd.date_range("2024",periods=5,freq="5min",tz="UTC")
    f.to_csv(tmp_path/"test.csv",index_label="timestamp")
    with pytest.raises(ValueError):
        read_archive(tmp_path/"test.csv","15m",1)


def test_unbounded_profit_factor_is_not_evidence():
    m=dict(num_trades=40,profit_factor=float("inf"),total_return_pct=1,max_drawdown_pct=0)
    assert not _comparison_status(m,m,True)["passed"]


def test_incremental_history():
    from core.history_store import extend_intraday
    f=candles(20)
    old=f.iloc[:12]
    recent=f.iloc[8:].copy()
    recent.iloc[0,4]=543
    result=extend_intraday(old,recent)
    assert len(result)==20 and result.volume.iloc[8]==543
    assert len(extend_intraday(old,f.iloc[14:]))==6
    assert len(extend_intraday(old,recent*2))==12
    with pytest.raises(ValueError,match="regressed"):
        extend_intraday(old,f.iloc[:9])


def test_future_features_disqualify_repair(monkeypatch):
    from test_repair import run_fixture
    import api.main as main
    actual=main.apply_flexible
    def leaky(frame,cfg,*args):
        output=actual(frame,cfg,*args)
        output["future"]=len(frame)
        return output
    monkeypatch.setattr(main,"apply_flexible",leaky)
    report=run_fixture()["regime_analysis"]["repair_v1"]
    assert "look-ahead" in report["conclusion"]
    assert report["holdout_candidates"]==0 and "patch" not in report


def test_repair_never_upgrades_to_execution():
    from test_repair import run_fixture
    report=run_fixture()["regime_analysis"]["repair_v1"]
    assert report["holdout_candidates"]==1 and report["prefix_verified"]
    assert report["attempted_variants"]==len(report["trials"])
    assert report["automation_allowed"] is False


def test_missed_early_stop_is_detected():
    f=candles()
    m,_,_,trades=run_backtest_v2(f,config(),COST)
    f.iloc[2,2]=90
    with pytest.raises(ValueError,match="candle path"):
        reconcile(f,trades,COST,m,10000)


def test_one_missing_price_is_not_silently_removed():
    f=candles()
    f.iloc[0,2]=float("nan")
    with pytest.raises(ValueError,match="Missing price"):
        loader._standardize_ohlcv(f)


def test_gap_snapshot_can_explain_capped_fill():
    from api.replay import snapshot
    f=candles()
    f.iloc[2,:4]=110
    cfg=config()
    _,_,_,trades=run_backtest_v2(f,cfg,COST)
    result=snapshot(f,cfg,trades.to_dict("records"))
    assert result["trades"][0]["capped_target_gap"]
    assert result["trades"][0]["exit"]==2


def test_cache_refresh_fails_closed(tmp_path,monkeypatch):
    monkeypatch.setattr(loader,"DATA_DIR",str(tmp_path))
    monkeypatch.delenv("VA_HISTORY_DIR",raising=False)
    path=loader._cache_path("MNQ","15m","60d")
    loader._write_cache(path,candles())
    os.utime(path,(1,1))
    monkeypatch.setattr(loader,"_fetch_yfinance",lambda *a:pd.DataFrame())
    with pytest.raises(RuntimeError,match="No Yahoo"):
        loader.load_ohlcv("MNQ","15m")
