import pytest

from src.analytics import access
from src.database import am_teacher_eligibility as repo
from src.screens import academic_master_eligibility_form as form


@pytest.fixture(autouse=True)
def _setup(fake_db, monkeypatch):
    fake_db.tables["am_teachers"] = [{"id": "t1", "is_active": True}]
    fake_db.tables["am_subjects"] = [{"id": "s1", "is_active": True}]
    fake_db.tables["am_teacher_eligibility"] = []
    fake_db.tables["am_audit_logs"] = []
    monkeypatch.setattr(access.st, "session_state", {"admin_data": {"id": 1}})

    def _insert(row):
        new = {**row, "id": f"e{len(fake_db.tables['am_teacher_eligibility']) + 1}"}
        fake_db.tables["am_teacher_eligibility"].append(new)
        return [new]

    monkeypatch.setattr(repo, "insert_eligibility", _insert)
    monkeypatch.setattr(repo, "find_pair",
                        lambda t, s: next((r for r in fake_db.tables["am_teacher_eligibility"]
                                           if r["teacher_id"] == t and r["subject_id"] == s), None))


def test_request_is_recorded_as_pending(fake_db):
    ok, msg = form.run_request("t1", "s1")
    assert ok and msg == "Eligibility request recorded as pending."
    assert fake_db.tables["am_teacher_eligibility"][0]["approval_status"] == "pending"


def test_approve_then_revoke(fake_db):
    form.run_request("t1", "s1")
    eid = fake_db.tables["am_teacher_eligibility"][0]["id"]
    ok, msg = form.run_set_status(eid, "approved")
    assert ok and msg == "Status set to approved."
    ok, _ = form.run_set_status(eid, "revoked")
    assert ok and fake_db.tables["am_teacher_eligibility"][0]["approval_status"] == "revoked"


def test_duplicate_pair_message(fake_db):
    form.run_request("t1", "s1")
    ok, msg = form.run_request("t1", "s1")
    assert not ok and "already has" in msg


def test_inactive_teacher_message(fake_db):
    fake_db.tables["am_teachers"][0]["is_active"] = False
    ok, msg = form.run_request("t1", "s1")
    assert not ok and "inactive teacher" in msg


def test_invalid_status_message(fake_db):
    form.run_request("t1", "s1")
    eid = fake_db.tables["am_teacher_eligibility"][0]["id"]
    ok, msg = form.run_set_status(eid, "maybe")
    assert not ok and "Status must be" in msg


def test_non_admin_gets_message(fake_db, monkeypatch):
    monkeypatch.setattr(access.st, "session_state", {})
    ok, msg = form.run_request("t1", "s1")
    assert not ok and msg == "Administrator access required."


def test_pair_label_uses_names_and_status():
    row = {"teacher_id": "t1", "subject_id": "s1", "approval_status": "approved"}
    label = form.pair_label(row, {"t1": "RM - Ram"}, {"s1": "CS301 - DS"})
    assert label == "RM - Ram / CS301 - DS [approved]"
