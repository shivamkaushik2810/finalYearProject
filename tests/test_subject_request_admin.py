import pytest

from src.analytics import access
from src.services import subject_request_admin_service as svc
from src.services.subject_request_service import RequestError

SECTION = "11111111-1111-1111-1111-111111111111"


@pytest.fixture(autouse=True)
def admin(monkeypatch, fake_db):
    monkeypatch.setattr(access.st, "session_state", {"admin_data": {"id": "admin-1"}})
    fake_db.tables["subject_requests"] = [
        {"id": 1, "status": "pending", "requested_by": "t1", "subject_code": "CS101"},
        {"id": 2, "status": "approved", "requested_by": "t1", "subject_code": "CS102"},
    ]
    fake_db.rpcs["approve_subject_request"] = lambda p: {"ok": True}
    fake_db.rpcs["reject_subject_request"] = lambda p: {"ok": True}
    return fake_db


def test_non_admin_cannot_approve_or_reject(monkeypatch, fake_db):
    monkeypatch.setattr(access.st, "session_state", {})
    with pytest.raises(PermissionError):
        svc.approve_request(1, SECTION, 5, "Theory", None, 4)
    with pytest.raises(PermissionError):
        svc.reject_request(1, "Wrong course entirely")
    assert fake_db.rpc_calls == []


def test_list_pending_returns_only_pending(fake_db):
    assert [r["id"] for r in svc.list_pending()] == [1]


def test_approve_sends_actor_section_and_numbers(fake_db):
    svc.approve_request(1, SECTION, "5", "Theory", "4", 3)
    name, params = fake_db.rpc_calls[-1]
    assert name == "approve_subject_request"
    assert params["p_actor"] == "admin-1"
    assert params["p_section_id"] == SECTION
    assert params["p_semester"] == 5 and params["p_weekly_periods"] == 3
    assert params["p_credits"] == 4.0


@pytest.mark.parametrize("over", [
    {"semester": "13"}, {"weekly_periods": "31"}, {"subject_type": "Art"},
    {"section_id": ""}, {"credits": "-1"}, {"semester": "x"},
])
def test_bad_input_never_reaches_the_database(fake_db, over):
    args = dict(request_id=1, section_id=SECTION, semester=5, subject_type="Theory",
                credits=None, weekly_periods=3)
    args.update(over)
    with pytest.raises(RequestError):
        svc.approve_request(**args)
    assert fake_db.rpc_calls == []


def test_database_refusal_is_shown_to_admin(fake_db):
    def refuse(p):
        raise RuntimeError("Semester 3 does not match the section (semester 5)")
    fake_db.rpcs["approve_subject_request"] = refuse
    with pytest.raises(RequestError, match="does not match"):
        svc.approve_request(1, SECTION, 3, "Theory", None, 3)


def test_duplicate_is_explained(fake_db):
    def dup(p):
        raise RuntimeError("duplicate key value violates unique constraint")
    fake_db.rpcs["approve_subject_request"] = dup
    with pytest.raises(RequestError, match="already exists"):
        svc.approve_request(1, SECTION, 5, "Theory", None, 3)


def test_unknown_database_error_is_generic(fake_db):
    def boom(p):
        raise RuntimeError("connection reset by peer 10.0.0.4")
    fake_db.rpcs["approve_subject_request"] = boom
    with pytest.raises(RequestError) as info:
        svc.approve_request(1, SECTION, 5, "Theory", None, 3)
    assert "10.0.0.4" not in str(info.value)


def test_reject_needs_a_reason(fake_db):
    with pytest.raises(RequestError):
        svc.reject_request(1, "no")
    assert fake_db.rpc_calls == []


def test_reject_calls_the_function_with_actor(fake_db):
    svc.reject_request(1, "Wrong course for this class")
    name, params = fake_db.rpc_calls[-1]
    assert name == "reject_subject_request"
    assert params["p_actor"] == "admin-1" and params["p_request_id"] == 1