import pytest

from src.analytics import access
from src.database import am_teachers as repo
from src.services import am_teachers_service as svc
from src.services.am_courses_service import ValidationError

BRANCH = {"id": "b1", "is_active": True}


@pytest.fixture(autouse=True)
def _setup(fake_db, monkeypatch):
    fake_db.tables["am_branches"] = [dict(BRANCH)]
    fake_db.tables["am_teachers"] = []
    fake_db.tables["am_audit_logs"] = []
    monkeypatch.setattr(access.st, "session_state", {"admin_data": {"id": 1}})

    def _insert(row):
        # Test stand-in: the real database assigns the id on insert.
        new = {**row, "id": f"t{len(fake_db.tables['am_teachers']) + 1}", "is_active": True}
        fake_db.tables["am_teachers"].append(new)
        return [new]

    monkeypatch.setattr(repo, "insert_teacher", _insert)
    monkeypatch.setattr(repo, "get_branch",
                        lambda bid: next((b for b in fake_db.tables["am_branches"]
                                          if b["id"] == str(bid)), None))


def _ok(**over):
    row = {"faculty_code": "rm", "full_name": "Ram Mehta", "email": "rm@example.edu",
           "employment_status": "regular"}
    row.update(over)
    return row


def test_create_normalises_and_audits(fake_db):
    svc.create_teacher(_ok())
    stored = fake_db.tables["am_teachers"][0]
    assert stored["faculty_code"] == "RM"
    assert fake_db.tables["am_audit_logs"][-1]["action"] == "create"


def test_directory_never_stores_login_or_approval_fields(fake_db):
    svc.create_teacher(_ok(password="secret", status="approved"))
    stored = fake_db.tables["am_teachers"][0]
    assert "password" not in stored and "status" not in stored


@pytest.mark.parametrize("bad", [
    {"faculty_code": ""}, {"full_name": " "}, {"email": "not-an-email"},
    {"employment_status": "retired"},
])
def test_invalid_input_writes_nothing(fake_db, bad):
    with pytest.raises(ValidationError):
        svc.create_teacher(_ok(**bad))
    assert fake_db.tables["am_teachers"] == []


def test_duplicate_faculty_code_rejected(fake_db):
    svc.create_teacher(_ok())
    with pytest.raises(ValidationError):
        svc.create_teacher(_ok(faculty_code="Rm"))
    assert len(fake_db.tables["am_teachers"]) == 1


def test_login_can_be_linked_to_only_one_faculty_record(fake_db):
    svc.create_teacher(_ok(legacy_teacher_id="login-1"))
    with pytest.raises(ValidationError):
        svc.create_teacher(_ok(faculty_code="PS", legacy_teacher_id="login-1"))


def test_inactive_department_refused(fake_db):
    fake_db.tables["am_branches"][0]["is_active"] = False
    with pytest.raises(ValidationError):
        svc.create_teacher(_ok(department_branch_id="b1"))


def test_unknown_department_refused(fake_db):
    with pytest.raises(ValidationError):
        svc.create_teacher(_ok(department_branch_id="missing"))


def test_update_keeps_code_and_audits(fake_db):
    svc.create_teacher(_ok())
    tid = fake_db.tables["am_teachers"][0]["id"]
    svc.update_teacher(tid, {"full_name": "Ram K. Mehta", "faculty_code": "XX"})
    row = fake_db.tables["am_teachers"][0]
    assert row["full_name"] == "Ram K. Mehta" and row["faculty_code"] == "RM"
    assert fake_db.tables["am_audit_logs"][-1]["previous_data"]["full_name"] == "Ram Mehta"


def test_deactivate_is_soft_and_hidden(fake_db):
    svc.create_teacher(_ok())
    tid = fake_db.tables["am_teachers"][0]["id"]
    svc.set_teacher_active(tid, False)
    assert fake_db.tables["am_teachers"][0]["is_active"] is False
    assert svc.list_teachers(active_only=True) == []
    assert fake_db.tables["am_audit_logs"][-1]["action"] == "deactivate"


def test_non_admin_refused(fake_db, monkeypatch):
    monkeypatch.setattr(access.st, "session_state", {})
    with pytest.raises(PermissionError):
        svc.create_teacher(_ok())
    with pytest.raises(PermissionError):
        svc.list_teachers()
