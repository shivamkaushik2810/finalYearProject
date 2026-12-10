import pytest

from src.analytics import access
from src.database import am_branches as bra
from src.database import am_teachers as repo
from src.screens import academic_master_teachers_form as form


@pytest.fixture(autouse=True)
def _setup(fake_db, monkeypatch):
    fake_db.tables["am_branches"] = [{"id": "b1", "is_active": True, "branch_code": "CSE",
                                      "branch_name": "CSE", "course_id": "k1"}]
    fake_db.tables["am_teachers"] = []
    fake_db.tables["am_audit_logs"] = []
    monkeypatch.setattr(access.st, "session_state", {"admin_data": {"id": 1}})
    monkeypatch.setattr(repo, "get_branch",
                        lambda bid: next((b for b in fake_db.tables["am_branches"]
                                          if b["id"] == str(bid)), None))

    def _insert(row):
        new = {**row, "id": f"t{len(fake_db.tables['am_teachers']) + 1}", "is_active": True}
        fake_db.tables["am_teachers"].append(new)
        return [new]

    monkeypatch.setattr(repo, "insert_teacher", _insert)


def test_create_stores_directory_fields_only(fake_db):
    ok, msg = form.run_create_teacher({"faculty_code": "rm", "full_name": "Ram Mehta",
                                       "email": "", "employment_status": "regular"})
    assert ok and msg == "Faculty record created."
    row = fake_db.tables["am_teachers"][0]
    assert row["faculty_code"] == "RM"
    assert "password" not in row and "status" not in row


def test_validation_message_is_returned(fake_db):
    ok, msg = form.run_create_teacher({"faculty_code": "", "full_name": "X",
                                       "employment_status": "regular"})
    assert not ok and "Faculty code" in msg
    assert fake_db.tables["am_teachers"] == []


def test_duplicate_login_message_is_returned(fake_db):
    form.run_create_teacher({"faculty_code": "RM", "full_name": "Ram",
                             "employment_status": "regular", "legacy_teacher_id": "login-1"})
    ok, msg = form.run_create_teacher({"faculty_code": "PS", "full_name": "Priya",
                                       "employment_status": "regular", "legacy_teacher_id": "login-1"})
    assert not ok and "already linked" in msg


def test_unknown_department_message(fake_db):
    ok, msg = form.run_create_teacher({"faculty_code": "RM", "full_name": "Ram",
                                       "employment_status": "regular",
                                       "department_branch_id": "missing"})
    assert not ok and "Department not found" in msg


def test_non_admin_gets_message(fake_db, monkeypatch):
    monkeypatch.setattr(access.st, "session_state", {})
    ok, msg = form.run_create_teacher({"faculty_code": "RM", "full_name": "Ram",
                                       "employment_status": "regular"})
    assert not ok and msg == "Administrator access required."


def test_update_and_deactivate_round_trip(fake_db):
    form.run_create_teacher({"faculty_code": "RM", "full_name": "Ram", "employment_status": "regular"})
    tid = fake_db.tables["am_teachers"][0]["id"]
    ok, _ = form.run_update_teacher(tid, {"full_name": "Ram K. Mehta"})
    assert ok and fake_db.tables["am_teachers"][0]["full_name"] == "Ram K. Mehta"
    ok, msg = form.run_set_teacher_active(tid, False)
    assert ok and msg == "Faculty record deactivated."
    assert fake_db.tables["am_teachers"][0]["is_active"] is False
