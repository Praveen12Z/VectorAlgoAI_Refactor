from unittest.mock import Mock
from core.auth import AuthSession, SupabaseAccessClient, FREE_TEST_KEYS


def test_free_slots_are_account_scoped_and_excluded_from_evidence():
    http = Mock()
    api = SupabaseAccessClient("https://example.test", "anon", http)
    session = AuthSession("access", "refresh", "member", "member@example.test")
    response = http.request.return_value
    response.status_code = 200
    receipt = [{"record_hash": FREE_TEST_KEYS[0]}]
    response.json.side_effect = [[], receipt, [], receipt,
                                 [{"record_hash": key} for key in FREE_TEST_KEYS], []]
    assert api.free_slots(session) == FREE_TEST_KEYS
    assert api.claim_free_test(session, FREE_TEST_KEYS[0])
    payload = http.request.call_args.kwargs
    assert payload["json"]["user_id"] == session.user_id
    assert payload["params"]["on_conflict"] == "user_id,record_hash"
    assert not api.claim_free_test(session, FREE_TEST_KEYS[0])
    assert api.free_slots(session) == FREE_TEST_KEYS[1:]
    assert not api.free_slots(session)
    api.research_records(session)
    assert http.request.call_args.kwargs["params"]["record_hash"].startswith("not.in.")


def test_quota_is_bound_to_login_and_consumed_only_on_release(monkeypatch):
    from components import paid_access as access
    session = AuthSession("a", "r", "one", "test@example.test")
    client = Mock()
    state = {"auth_session": session, "_test_access": ("one", FREE_TEST_KEYS)}
    monkeypatch.setattr(access.st, "session_state", state)
    monkeypatch.setattr(access, "_client", lambda: client)
    assert access.can_test() and access.can_test()
    client.claim_free_test.assert_not_called()
    assert access.release_test() and access.release_test()
    assert not access.can_test() and not access.release_test()
    assert client.claim_free_test.call_count == 2
    state["_test_access"] = ("one", "plan")
    assert access.release_test()
    assert client.claim_free_test.call_count == 2
    state["auth_session"] = AuthSession("a", "r", "two", "other@example.test")
    assert not access.release_test()
