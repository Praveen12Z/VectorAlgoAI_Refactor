import json
from hashlib import sha256
from types import SimpleNamespace
import pandas as pd
import pytest
from fastapi import HTTPException
from api import futures_check as fc, main

ID="b"*64

@pytest.fixture
def bars(monkeypatch):
    monkeypatch.delenv("VA_FUTURES_REFERENCE_DIR",raising=False)
    return pd.DataFrame(dict(open=100.,high=101.,low=99.,close=100.,volume=100),
        index=pd.date_range("2026-03-16",freq="5min",tz="UTC",periods=60))


def test_exact_times_marks_gaps_and_trades(bars):
    other=bars.iloc[1:].drop(bars.index[10]).copy()
    other.loc[bars.index[22],"high"]+=.25
    other.loc[bars.index[23],fc.OHLC]+=10
    other.index=other.index.tz_convert("America/Chicago")
    trades=pd.DataFrame(dict(signal_time=bars.index[[0,9,21,30]],exit_time=bars.index[[2,11,24,32]]))
    report,_,complete=fc.compare(bars,other,"5m",trades,False)
    assert not complete and not report["verified"]
    assert report["reference_missing"]==1 and report["outside"]==1
    assert report["exposed_trade_numbers"]==[3] and report["uncovered_trades"]==2
    assert report["different"]==2 and report["uniform_offsets"]==1
    assert report["max_ticks"]==40 and report["field_differences"]["high"]==2
    rev,_,_=fc.compare(other,bars,"5m",[],False)
    assert rev["primary_missing"]==1


def test_unconfirmed_never_passes(bars,monkeypatch):
    monkeypatch.setattr(fc,"historical",lambda n:bars)
    r=fc.verify(bars,"MNQ","5m",ID,[])
    assert r["matched"]==len(bars) and r["status"]=="contract unconfirmed"
    metrics=dict(grade="A",oos_passed=True,data_coverage=dict(source="primary"))
    validation={"status":"HOLD-OUT PASSED","passed":True,"full":{"metrics":metrics}}
    fc.gate(validation,r)
    assert not validation["passed"] and not metrics["oos_passed"]
    assert metrics["grade"]=="UNVERIFIED" and r["original_grade"]=="A"


def test_old_source_does_not_verify_current_history(bars,monkeypatch):
    bars.index+=pd.Timedelta(days=260)
    monkeypatch.setattr(fc,"historical",lambda n:pytest.fail("unnecessary network call"))
    r=fc.verify(bars,"NQ","5m",ID,[])
    assert r["status"]=="no overlap" and not r["verified"]
    assert "0/60" in fc.summary(r)


def test_reference_failure(bars,monkeypatch):
    def offline(name):
        raise TimeoutError()
    monkeypatch.setattr(fc,"historical",offline)
    assert fc.verify(bars,"MNQ","5m",ID,[])["status"]=="unavailable"
    with pytest.raises(ValueError):
        fc.parse(b"changed",ID)


def test_managed_rolls_replay_and_wrong_symbol(bars,monkeypatch,tmp_path):
    monkeypatch.setenv("VA_FUTURES_REFERENCE_DIR",str(tmp_path))
    other=bars.assign(contract=["MNQH26"]*12+["MNQM26"]*48)
    other["primary_contract"]=other.contract
    original=bars.copy()
    def save():
        raw=other.to_csv(index_label="datetime").encode()
        (tmp_path/"MNQ_5m.csv").write_bytes(raw)
        meta=dict(provider="Databento",market="MNQ",timeframe="5m",independent=True,
                  closed_only=True,sha256=sha256(raw).hexdigest(),
                  same_session_and_rolls=True,reviewed_dataset_id=ID)
        (tmp_path/"MNQ_5m.json").write_text(json.dumps(meta))
    save()
    assert fc.verify(bars,"MNQ","5m",ID,[])["verified"]
    assert not fc.verify(bars,"MNQ","5m","c"*64,[])["verified"]
    other.iloc[12,1]+=1
    save()
    r=fc.verify(bars,"MNQ","5m",ID,[],lambda df:{"test":df.high.max()})
    assert r["rolls"]==r["disputed_roll_bars"]==1 and not r["verified"]
    assert r["reference_performance"]["test"]==102
    pd.testing.assert_frame_equal(original,bars)
    other.iloc[12,1]-=1
    other.loc[other.index[12],"primary_contract"]="MNQH26"
    save()
    mismatch=fc.verify(bars,"MNQ","5m",ID,[],lambda df:pytest.fail("wrong delivery month"))
    assert mismatch["contract_mismatches"]==1 and not mismatch["verified"]
    other["contract"]="NQH26"
    save()
    assert fc.verify(bars,"MNQ","5m",ID,[])["status"]=="unavailable"


def test_four_complete_hours_only(bars,monkeypatch):
    hours=bars.copy()
    hours.index=pd.date_range("2026-03-16",freq="h",tz="UTC",periods=60)
    monkeypatch.setattr(fc,"historical",lambda n:hours.drop(hours.index[5]))
    r=fc.verify(hours.iloc[::4],"NQ","4h",ID,[])
    assert r["matched"]==14 and r["reference_missing"]==1


def test_futures_simulation_and_owner_check(bars,monkeypatch):
    monkeypatch.setattr(fc,"historical",lambda n:bars)
    monkeypatch.setattr(main,"load_ohlcv",lambda *a:bars)
    idea=main.Idea(name="futures check",market="MNQ",timeframe="5m",years=1,spread=.25,
        slippage=.25,commission=1,holdout=30,
        text="Long: close > SMA20; Stop: 1 ATR14; Target: 1.5R; Risk: 1%; Account: 100000")
    row=main.simulate(idea,main.compile_idea(idea))
    row["user_id"]="owner"
    db=SimpleNamespace(research_record=lambda u,k:row)
    key=main.Replay(record_hash=row["record_hash"])
    with pytest.raises(HTTPException):
        main.recheck_futures(key,SimpleNamespace(user_id="other"),db)
    report=main.recheck_futures(key,SimpleNamespace(user_id="owner"),db)
    assert report["matched"]==60 and not report["verified"]
    assert row["full_metrics"]["data_coverage"]["futures_verification"]["matched"]==60
    json.dumps(row,allow_nan=False)
