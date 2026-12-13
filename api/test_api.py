from unittest.mock import Mock, patch

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from api import main as m
from core.strategy_catalog import CATALOG


@pytest.fixture
def env():
    db = Mock(url="https://project.supabase.co", public_headers={})
    db.subscription.return_value.grants_access = False
    db.free_slots.return_value = ("trial-run-1", "trial-run-2")
    m.app.dependency_overrides[m.client] = lambda: db
    with TestClient(m.app) as c:
        assert c.post("/review", json={}).status_code == 401
        m.app.dependency_overrides[m.account] = lambda: m.AuthSession(
            "token", "", "owner", ""
        )
        yield c, db
    m.app.dependency_overrides.clear()


def idea(i=0):
    a = CATALOG[i]
    return {
        "name": a["name"],
        "text": a["prompt"],
        "market": a["market"],
        "timeframe": a["timeframe"],
        "years": 2,
        "spread": 1,
        "slippage": 0.5,
        "commission": 0,
        "holdout": 30,
    }


def approved(c, i=0):
    a = idea(i)
    r = c.post("/review", json=a)
    assert r.status_code == 200, r.text
    return {"idea": a, "approved": True, "review": r.json()["review"]}


def prices():
    idx = pd.date_range("2021-01-01", periods=800, freq="D", tz="UTC")
    x = 1000 + np.random.default_rng(42).normal(0.2, 5, len(idx)).cumsum()
    return pd.DataFrame(
        {"open": x, "high": x + 6, "low": x - 6, "close": x + 1, "volume": 200},
        index=idx,
    )


@pytest.mark.parametrize("i", range(4))
def test_engine(env, i):
    c, _db = env
    body = approved(c, i)
    with (
        patch.object(m, "load_ohlcv", return_value=prices()),
        patch.object(m.requests, "post") as save,
    ):
        r = c.post("/run", json=body)
        assert r.status_code == 200, r.text
        result, receipt = save.call_args.kwargs["json"]
        assert result["user_id"] == receipt["user_id"] == "owner"
        assert set(result) == set(receipt)
        assert receipt["record_hash"] == "trial-run-1"
        assert result["data_bars"] == 800
        assert "num_trades" in r.json()["full_metrics"]
        assert result["execution_assumptions"]["holdout_pct"] == 30


def test_gates(env):
    c, db = env
    body = approved(c)
    assert c.post("/run", json=dict(body, approved=False)).status_code == 422
    assert c.post("/review", json=dict(idea(), user_id="other")).status_code == 422
    assert c.post("/review", json=dict(idea(), market="UNKNOWN")).status_code == 422
    with patch.object(m, "simulate") as sim:
        assert (
            c.post("/run", json={**body, "idea": dict(idea(), spread=2)}).status_code
            == 409
        )
        db.free_slots.return_value = ("trial-run-2",)
        assert c.post("/run", json=body).status_code == 409
        db.free_slots.return_value = ()
        assert c.post("/run", json=body).status_code == 402
        sim.assert_not_called()


def test_no_charge_on_data_failure(env):
    c, _ = env
    with (
        patch.object(m, "load_ohlcv", side_effect=RuntimeError()),
        patch.object(m.requests, "post") as save,
    ):
        assert c.post("/run", json=approved(c)).status_code == 422
        save.assert_not_called()


def test_conflict_and_subscription(env):
    c, db = env
    with (
        patch.object(m, "load_ohlcv", return_value=prices()),
        patch.object(m.requests, "post") as save,
    ):
        save.return_value.status_code = 409
        with patch.object(m.requests, "get") as lookup:
            lookup.return_value.json.return_value = []
            assert c.post("/run", json=approved(c)).status_code == 409
        save.assert_called_once()
        save.return_value.status_code = 201
        db.subscription.return_value.grants_access = True
        assert c.post("/run", json=approved(c)).status_code == 200
        assert len(save.call_args.kwargs["json"]) == 1


def test_duplicate_returns_only_owned_saved_reference(env):
    c, _ = env
    with (
        patch.object(m, "load_ohlcv", return_value=prices()),
        patch.object(m.requests, "post") as insert,
        patch.object(m.requests, "get") as lookup,
    ):
        insert.return_value.status_code = 409

        def match():
            row = insert.call_args.kwargs["json"][0]
            return [{"user_id": "owner", "record_hash": row["record_hash"]}]

        lookup.return_value.json.side_effect = match
        response = c.post("/run", json=approved(c))
        assert response.status_code == 200
        assert response.json() == {
            "record_hash": match()[0]["record_hash"],
            "reused": True,
        }
        params = lookup.call_args.kwargs["params"]
        assert (
            params["user_id"] == "eq.owner"
            and params["record_hash"] == "eq." + match()[0]["record_hash"]
        )
        insert.assert_called_once()
        lookup.return_value.json.side_effect = lambda: [
            dict(match()[0], user_id="foreign")
        ]
        assert c.post("/run", json=approved(c)).status_code == 409


def test_dashboard_origins():
    with TestClient(m.app) as c:
        for origin, expected in [
            ("https://app.vectoralgoai.com", 200),
            (m.os.getenv("WEB_ORIGIN", "http://localhost:3000"), 200),
            ("https://app.vectoralgoai.com.invalid", 400),
        ]:
            r = c.options(
                "/run",
                headers={
                    "Origin": origin,
                    "Access-Control-Request-Method": "POST",
                    "Access-Control-Request-Headers": "authorization,content-type",
                },
            )
            assert r.status_code == expected
            assert r.headers.get("access-control-allow-origin") == (
                origin if expected == 200 else None
            )
        assert (
            c.post(
                "/run", json={}, headers={"Origin": "https://app.vectoralgoai.com"}
            ).status_code
            == 401
        )


def test_replay(env):
    c, db = env
    body = approved(c)
    with (
        patch.object(m, "load_ohlcv", return_value=prices()),
        patch.object(m.requests, "post") as save,
    ):
        assert c.post("/run", json=body).status_code == 200
        row = save.call_args.kwargs["json"][0]
        db.research_record.return_value = row
        db.free_slots.reset_mock()
        data = {"record_hash": row["record_hash"]}
        r = c.post("/replay", json=data).json()
        assert (
            r["original"]
            and all(t and t["why"] for t in r["snapshot"]["trades"])
            and r["snapshot"]["trades"]
        )
        del row["regime_analysis"]["replay_v1"]
        assert c.post("/replay", json=data).json()["snapshot"] == r["snapshot"]
        row["trade_records"][0]["entry_price"] += 100
        assert c.post("/replay", json=data).json()["snapshot"]["trades"][0] is None
        row["user_id"] = "other"
        assert c.post("/replay", json=data).status_code == 404
        db.free_slots.assert_not_called()


def test_indicator_history(env):
    c, db = env
    args = {"market": "NAS100", "timeframe": "1h", "years": 2}
    with patch.object(m, "load_ohlcv", return_value=prices()) as load:
        assert (
            c.post("/indicator-history", json=dict(args, years=10)).status_code == 422
        )
        assert (
            c.post("/indicator-history", json=dict(args, market="../")).status_code
            == 422
        )
        load.assert_not_called()
        r = c.post("/indicator-history", json=args)
        assert r.status_code == 200 and len(r.json()["rows"]) == 800
        assert (
            r.json()["rows"][0][1:]
            == prices().iloc[0][["close", "open", "high", "low", "volume"]].tolist()
        )
        db.free_slots.assert_not_called()
        del m.app.dependency_overrides[m.account]
        assert c.post("/indicator-history", json=args).status_code == 401


def test_sandbox():
    m.guest_summary.cache_clear()
    with (
        TestClient(m.app) as c,
        patch.object(m, "load_ohlcv", return_value=prices()),
        patch.object(m, "save") as save,
    ):
        args = {"starter": 0, "market": "AAPL", "costs": 1}
        for change in (
            {"starter": -1},
            {"market": "OTHER"},
            {"text": "other"},
            {"costs": 3},
        ):
            assert c.post("/sandbox", json={**args, **change}).status_code == 422
        r = c.post("/sandbox", json=args)
        assert r.status_code == 200
        assert len(r.json()["metrics"]) == 3 and "trade_records" not in r.text
        save.assert_not_called()
    m.guest_summary.cache_clear()
