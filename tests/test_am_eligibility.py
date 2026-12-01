import pytest

from src.analytics import access
from src.database import am_teacher_eligibility as repo
from src.services import am_eligibility_service as svc
from src.services.am_courses_service import ValidationError


@pytest.fixture(autouse=True)
def _setup(fake_db, monkeypatch):
    fake_db.tables["am_teachers"] = [{"id": "t1", "is_active": True}, {"id": "t2", "is_active": True}]
    fake_db.tables["am_subjects"] = [{"id": "s1", "is_active": True}, {"id": "s2", "is_active": True}]
    fake_db.tables["am_teacher_eligibility"] = []
    fake_db.tables["am_audit_logs"] = []
    monkeypatch.setattr(access.st, "session_state", {"admin_data": {"id": 1}})

    def _insert(row):
        new = {**row, "id": f"e{len(fake_db.tables['am_teacher_eligibility']) + 1}"}
        fake_db.tables["am_teacher_eligibility"].append(new)
        return [new]

    monkeypatch.setattr(repo, "insert_eligibility", _insert)


def test_request_starts_pending_and_is_not_approved(fake_db):
    svc.request_eligibility("t1", "s1")
    row = fake_db.tables["am_teacher_eligibility"][0]
    assert row["approval_status"] == "pending"
    assert svc.is_approved("t1", "s1") is False


def test_approve_records_approver_and_allows_assignment(fake_db):
    svc.request_eligibility("t1", "s1")
    eid = fake_db.tables["am_teacher_eligibility"][0]["id"]
    svc.set_status(eid, "approved")
    row = fake_db.tables["am_teacher_eligibility"][0]
    assert row["approved_by"] == "1"
    assert svc.is_approved("t1", "s1") is True
    assert fake_db.tables["am_audit_logs"][-1]["action"] == "status:approved"


def test_revoke_removes_assignment_rights(fake_db):
    svc.request_eligibility("t1", "s1")
    eid = fake_db.tables["am_teacher_eligibility"][0]["id"]
    svc.set_status(eid, "approved")
    svc.set_status(eid, "revoked")
    assert svc.is_approved("t1", "s1") is False


def test_one_row_per_teacher_and_subject(fake_db):
    svc.request_eligibility("t1", "s1")
    with pytest.raises(ValidationError):
        svc.request_eligibility("t1", "s1")
    assert len(fake_db.tables["am_teacher_eligibility"]) == 1


def test_one_teacher_may_teach_many_subjects_and_many_teachers_one_subject(fake_db):
    svc.request_eligibility("t1", "s1")
    svc.request_eligibility("t1", "s2")
    svc.request_eligibility("t2", "s1")
    assert len(fake_db.tables["am_teacher_eligibility"]) == 3


def test_inactive_teacher_or_subject_refused(fake_db):
    fake_db.tables["am_teachers"][0]["is_active"] = False
    with pytest.raises(ValidationError):
        svc.request_eligibility("t1", "s1")
    fake_db.tables["am_teachers"][0]["is_active"] = True
    fake_db.tables["am_subjects"][0]["is_active"] = False
    with pytest.raises(ValidationError):
        svc.request_eligibility("t1", "s1")
    assert fake_db.tables["am_teacher_eligibility"] == []


def test_cannot_approve_when_teacher_became_inactive(fake_db):
    svc.request_eligibility("t1", "s1")
    eid = fake_db.tables["am_teacher_eligibility"][0]["id"]
    fake_db.tables["am_teachers"][0]["is_active"] = False
    with pytest.raises(ValidationError):
        svc.set_status(eid, "approved")
    assert fake_db.tables["am_teacher_eligibility"][0]["approval_status"] == "pending"


def test_invalid_status_rejected(fake_db):
    svc.request_eligibility("t1", "s1")
    eid = fake_db.tables["am_teacher_eligibility"][0]["id"]
    with pytest.raises(ValidationError):
        svc.set_status(eid, "maybe")


def test_non_admin_refused(fake_db, monkeypatch):
    monkeypatch.setattr(access.st, "session_state", {})
    with pytest.raises(PermissionError):
        svc.request_eligibility("t1", "s1")
    with pytest.raises(PermissionError):
        svc.list_eligibility()
