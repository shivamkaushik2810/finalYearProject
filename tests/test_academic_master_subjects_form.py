import pytest

from src.analytics import access
from src.database import am_subjects as repo
from src.screens import academic_master_subjects_form as form

COURSE = {"id": "k1", "course_code": "BTECH", "course_name": "B.Tech",
          "duration_years": 4, "is_active": True}
OTHER = {"id": "k2", "course_code": "MTECH", "course_name": "M.Tech",
         "duration_years": 2, "is_active": True}
BRANCH = {"id": "b1", "course_id": "k1", "branch_code": "CSE", "branch_name": "CSE", "is_active": True}


@pytest.fixture(autouse=True)
def _setup(fake_db, monkeypatch):
    fake_db.tables["am_courses"] = [dict(COURSE), dict(OTHER)]
    fake_db.tables["am_branches"] = [dict(BRANCH),
        {"id": "b2", "course_id": "k2", "branch_code": "MCS", "branch_name": "MCS", "is_active": True}]
    fake_db.tables["am_subjects"] = []
    fake_db.tables["am_audit_logs"] = []
    monkeypatch.setattr(access.st, "session_state", {"admin_data": {"id": 1}})

    def _insert(row):
        new = {**row, "id": f"s{len(fake_db.tables['am_subjects']) + 1}", "is_active": True}
        fake_db.tables["am_subjects"].append(new)
        return [new]

    monkeypatch.setattr(repo, "insert_subject", _insert)


def _ok(**over):
    row = {"course_id": "k1", "branch_id": "b1", "subject_code": "cs301",
           "subject_name": "Data Structures", "semester_number": 3,
           "subject_type": "Theory", "credits": 4}
    row.update(over)
    return row


def test_dependent_branch_list_is_limited_to_course_and_active():
    branches = [dict(BRANCH), {"id": "b2", "course_id": "k2", "is_active": True},
                {"id": "b3", "course_id": "k1", "is_active": False}]
    assert [b["id"] for b in form.branches_for_course(branches, "k1")] == ["b1"]


def test_create_success_stores_subject(fake_db):
    ok, msg = form.run_create_subject(_ok())
    assert ok and msg == "Subject created."
    assert fake_db.tables["am_subjects"][0]["subject_code"] == "CS301"


def test_common_subject_without_branch(fake_db):
    ok, _ = form.run_create_subject(_ok(branch_id=None, subject_code="MATH1"))
    assert ok and fake_db.tables["am_subjects"][0]["branch_id"] is None


def test_branch_from_other_course_message(fake_db):
    ok, msg = form.run_create_subject(_ok(branch_id="b2"))
    assert not ok and "different course" in msg


def test_semester_beyond_duration_message(fake_db):
    ok, msg = form.run_create_subject(_ok(semester_number=9))
    assert not ok and "beyond" in msg
    assert fake_db.tables["am_subjects"] == []


def test_invalid_type_message(fake_db):
    ok, msg = form.run_create_subject(_ok(subject_type="Seminar"))
    assert not ok and "Subject type" in msg


def test_inactive_branch_message(fake_db):
    fake_db.tables["am_branches"][0]["is_active"] = False
    ok, msg = form.run_create_subject(_ok())
    assert not ok and "inactive branch" in msg


def test_non_admin_gets_message(fake_db, monkeypatch):
    monkeypatch.setattr(access.st, "session_state", {})
    ok, msg = form.run_create_subject(_ok())
    assert not ok and msg == "Administrator access required."


def test_update_and_deactivate_round_trip(fake_db):
    form.run_create_subject(_ok())
    sid = fake_db.tables["am_subjects"][0]["id"]
    ok, _ = form.run_update_subject(sid, {"subject_name": "Advanced Data Structures"})
    assert ok
    ok, msg = form.run_set_subject_active(sid, False)
    assert ok and msg == "Subject deactivated."
    assert fake_db.tables["am_subjects"][0]["is_active"] is False
