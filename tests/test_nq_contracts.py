import json
from types import SimpleNamespace
import pandas as pd
import pytest
from api import datasets,main
from api.nq_audit import attribution
from core.nq_contracts import construct,scheduled,segments
from core.history_store import read_archive

def minutes():
    friday=pd.date_range("2025-06-13 12:00",periods=300,freq="min",tz="America/New_York")
    sunday=pd.date_range("2025-06-15 18:00",periods=300,freq="min",tz="America/New_York")
    rows=[]
    for contract,price in [("NQM25",20000.),("NQU25",20220.)]:
        for ts in friday.append(sunday):
            rows.append(dict(timestamp=ts.isoformat(),contract=contract,open=price,
                             high=price+1,low=price-1,close=price+.25,volume=100))
    return pd.DataFrame(rows)


def test_roll_dst():
    idx=pd.to_datetime(["2025-03-16T22:00Z","2025-06-13T20:59Z","2025-06-15T22:00Z",
                        "2025-09-14T22:00Z","2025-12-14T23:00Z","2026-06-14T22:00Z"],utc=True)
    assert list(scheduled(idx))==["NQM25","NQM25","NQU25","NQZ25","NQH26","NQU26"]


@pytest.mark.parametrize("frame",["5m","15m","1h","4h"])
def test_construction(frame):
    df=construct(minutes(),frame)
    assert df.volume.sum()==60000
    assert df.high.sub(df.low).eq(2).all()
    assert df.iloc[0].open==20000 and df.iloc[-1].open==20220
    assert segments(df,lambda p:p.close.diff()).isna().sum()==2


def test_reject_bad_inputs():
    raw=minutes()
    for data in [raw.assign(contract="NQ=F"),raw.assign(contract="MNQH25"),
                 raw.assign(open=20000.1),pd.concat([raw,raw.head(1)]),
                 raw[raw.contract=="NQM25"],raw.drop(299)]:
        with pytest.raises(ValueError):
            construct(data,"5m")


def test_archive_replay_and_roll_liquidation(tmp_path,monkeypatch):
    path=tmp_path/"NQ_5m.csv"
    construct(minutes(),"5m").to_csv(path)
    df=read_archive(path,"5m",1)
    monkeypatch.setattr(main,"load_ohlcv",lambda *a: df)
    idea=main.Idea(name="roll",market="NQ",timeframe="5m",years=1,spread=.25,
        slippage=.25,commission=1,holdout=30,
        text="Long: close > 10000; Stop: 2 ATR14; Target: 2R; Risk: 1%; Account: 100000")
    row=main.simulate(idea,main.compile_idea(idea))
    trades=row["trade_records"]
    assert [t["contract"] for t in trades]==["NQM25","NQU25"]
    assert trades[0]["exit_reason"]=="contract_roll" and trades[0]["exit_price"]==20000.25
    assert trades[1]["entry_price"]==20220
    assert pd.Timestamp(trades[1]["signal_time"])>=df.index[60]
    assert row["full_metrics"]["ledger_audit"]["status"]=="reconciled"
    snap=json.loads(json.dumps(row["regime_analysis"]["replay_v1"]))
    assert datasets.restore(row,snap).contract.tolist()==df.contract.tolist()
    snap["contract"][0]="NQU25"
    with pytest.raises(ValueError,match="integrity"):
        datasets.restore(row,snap)


def test_diagnostic_windows_do_not_modify_prices():
    idx=pd.to_datetime(["2025-06-06","2025-06-10","2025-06-17","2025-09-10","2025-09-17"],utc=True)
    a=pd.DataFrame(dict(open=1000.,high=1001.,low=999.,close=1000.),index=idx)
    b=a.sub([708.5,480.,494.,261.,256.5],axis=0)
    before=a.copy()
    report=attribution(a,b)
    assert report["parallel"]==3 and report["roll_window"]==2
    pd.testing.assert_frame_equal(a,before)


def test_pinned_roll_cannot_be_bypassed_by_changed_contract_or_missing_leg():
    raw=minutes()
    with pytest.raises(ValueError,match="Incomplete NQ roll"):
        construct(raw.drop(299),"1h")
    with pytest.raises(ValueError,match="Ambiguous"):
        construct(raw.assign(timestamp=raw.timestamp.str[:19]),"1h")


def test_volume_boundary_attribution():
    idx=pd.date_range("2025-07-07",periods=3,freq="h",tz="UTC")
    a=pd.DataFrame(dict(open=1000.,high=1001.,low=999.,close=1000.,volume=[50,150,100]),index=idx)
    b=a.assign(volume=100)
    b.loc[idx[0],"open"]+=.25
    b.loc[idx[1],"close"]-=.25
    report=attribution(a,b)["periods"][0]
    assert report["parallel"]==1 and report["adjacent_volume_cancellation"]==2
