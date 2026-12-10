import pytest

from src.analytics import access
from src.services import am_courses_service as svc


@pytest.fixture(autouse=True)
def _setup(fake_db, monkeypatch):
    fake_db.tables["am_courses"] = []
    fake_db.tables["am_audit_logs"] = []
    monkeypatch.setattr(access.st, "session_state", {"admin_data": {"id": 1}})


def _ok(**over):
    row = {"course_code": "btech", "course_name": "B.Tech", "duration_years": 4}
    row.update(over)
    return row


def test_create_normalises_code_and_writes_audit(fake_db):
    svc.create_course(_ok())
    assert fake_db.tables["am_courses"][0]["course_code"] == "BTECH"
    audit = fake_db.tables["am_audit_logs"][0]
    assert audit["action"] == "create" and audit["actor"] == "1"


@pytest.mark.parametrize("bad", [
    {"course_code": ""}, {"course_code": "X" * 21}, {"course_name": " "},
    {"duration_years": 0}, {"duration_years": 7}, {"duration_years": "four"},
])
def test_invalid_input_is_rejected_and_nothing_written(fake_db, bad):
    with pytest.raises(svc.ValidationError):
        svc.create_course(_ok(**bad))
    assert fake_db.tables["am_courses"] == []
    assert fake_db.tables["am_audit_logs"] == []


def test_duplicate_code_is_rejected_case_insensitively(fake_db):
    svc.create_course(_ok())
    with pytest.raises(svc.ValidationError):
        svc.create_course(_ok(course_code="BTech"))
    assert len(fake_db.tables["am_courses"]) == 1


def test_non_admin_is_refused(fake_db, monkeypatch):
    monkeypatch.setattr(access.st, "session_state", {})
    with pytest.raises(PermissionError):
        svc.create_course(_ok())
    with pytest.raises(PermissionError):
        svc.list_courses()
    assert fake_db.tables["am_courses"] == []


def test_update_records_previous_and_new_values(fake_db):
    fake_db.tables["am_courses"] = [
        {"id": "c1", "course_code": "BTECH", "course_name": "B.Tech",
         "duration_years": 4, "is_active": True}]
    svc.update_course("c1", {"course_name": "Bachelor of Technology"})
    audit = fake_db.tables["am_audit_logs"][0]
    assert audit["action"] == "update"
    assert audit["previous_data"]["course_name"] == "B.Tech"
    assert audit["updated_data"]["course_name"] == "Bachelor of Technology"


def test_update_cannot_take_another_courses_code(fake_db):
    fake_db.tables["am_courses"] = [
        {"id": "c1", "course_code": "BTECH", "course_name": "B.Tech", "duration_years": 4, "is_active": True},
        {"id": "c2", "course_code": "MTECH", "course_name": "M.Tech", "duration_years": 2, "is_active": True}]
    with pytest.raises(svc.ValidationError):
        svc.update_course("c2", {"course_code": "BTECH"})


def test_deactivate_is_soft_and_audited(fake_db):
    fake_db.tables["am_courses"] = [
        {"id": "c1", "course_code": "BTECH", "course_name": "B.Tech", "duration_years": 4, "is_active": True}]
    svc.set_course_active("c1", False)
    assert fake_db.tables["am_courses"][0]["is_active"] is False
    assert fake_db.tables["am_audit_logs"][0]["action"] == "deactivate"
    assert svc.list_courses(active_only=True) == []
