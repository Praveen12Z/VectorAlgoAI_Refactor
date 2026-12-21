import base64
import gzip
import json
from hashlib import sha256
from pathlib import Path
import pytest
from api.intraday import INDEX,load_snapshot,catalog,MissingInputs
from api.main import Idea,compile_idea,simulate

def test_both_manifest_copies_are_identical():
    assert INDEX == json.loads(Path("web/app/intraday.json").read_text())
    assert len(INDEX)==20
    for series,m in INDEX.items():
        assert m["windows"]["2"]>0
        assert max(m["windows"].values())<=165000

def test_snapshot_binding(monkeypatch):
    raw=gzip.compress(b"timestamp,open,high,low,close,volume\n2024-01-01T10:00:00Z,10,12,9,10,5\n2024-01-01T10:15:00Z,10,12,9,10,5\n")
    data=base64.b64encode(raw)
    monkeypatch.setitem(INDEX,"MNQ_15m",dict(source='test',notice='fixture',end="2024-01-01",rows=2,windows={"1":2},sha256=sha256(raw).hexdigest(),bytes=len(raw)))
    assert len(load_snapshot('MNQ','15m',1,data))==2
    with pytest.raises(MissingInputs):load_snapshot('NQ','15m',1,data)
    with pytest.raises(MissingInputs):load_snapshot('MNQ','15m',1,base64.b64encode(raw[:-1]+b'!'))

@pytest.mark.parametrize('market,tf,y',[('MNQ','5m',5),('NAS100','15m',2),('NQ','1d',1),('XAUUSD','15m',10)])
def test_wrong_feed_never_falls_back(market,tf,y):
    with pytest.raises(MissingInputs):catalog(market,tf,y)

def test_missing_pack():
    with pytest.raises(MissingInputs,match="verified"):
        load_snapshot("MNQ","15m",2)

def test_archive_replay_roundtrip():
    from api.main import pack_replay, unpack_replay, HTTPException
    saved = {"bars":[["2025-01-03T11:00:00Z",100,110,92,95]]}
    assert unpack_replay(pack_replay(saved)) == saved
    with pytest.raises(HTTPException):
        unpack_replay(pack_replay(saved)[:-4])
