import pytest

from src.analytics import access
from src.database import am_subjects as repo
from src.services import am_subjects_service as svc
from src.services.am_courses_service import ValidationError

COURSE = {"id": "k1", "course_code": "BTECH", "course_name": "B.Tech",
          "duration_years": 4, "is_active": True}
OTHER = {"id": "k2", "course_code": "MTECH", "course_name": "M.Tech",
         "duration_years": 2, "is_active": True}
BRANCH = {"id": "b1", "course_id": "k1", "branch_code": "CSE", "branch_name": "CSE", "is_active": True}
OTHER_BRANCH = {"id": "b2", "course_id": "k2", "branch_code": "CSE", "branch_name": "CSE", "is_active": True}


@pytest.fixture(autouse=True)
def _setup(fake_db, monkeypatch):
    fake_db.tables["am_courses"] = [dict(COURSE), dict(OTHER)]
    fake_db.tables["am_branches"] = [dict(BRANCH), dict(OTHER_BRANCH)]
    fake_db.tables["am_subjects"] = []
    fake_db.tables["am_audit_logs"] = []
    monkeypatch.setattr(access.st, "session_state", {"admin_data": {"id": 1}})

    def _insert(row):
        # Test stand-in: the real database assigns the id on insert.
        new = {**row, "id": f"sub{len(fake_db.tables['am_subjects']) + 1}"}
        fake_db.tables["am_subjects"].append(new)
        return [new]

    monkeypatch.setattr(repo, "insert_subject", _insert)


def _ok(**over):
    row = {"course_id": "k1", "branch_id": "b1", "subject_code": "cs301",
           "subject_name": "Data Structures", "semester_number": 3,
           "subject_type": "Theory", "credits": 4}
    row.update(over)
    return row


def test_create_normalises_and_audits(fake_db):
    svc.create_subject(_ok())
    stored = fake_db.tables["am_subjects"][0]
    assert stored["subject_code"] == "CS301"
    assert fake_db.tables["am_audit_logs"][-1]["action"] == "create"


def test_common_subject_without_branch_allowed(fake_db):
    svc.create_subject(_ok(branch_id=None, subject_code="MATH1"))
    assert fake_db.tables["am_subjects"][0]["branch_id"] is None


def test_branch_from_other_course_rejected(fake_db):
    with pytest.raises(ValidationError):
        svc.create_subject(_ok(branch_id="b2"))
    assert fake_db.tables["am_subjects"] == []


def test_semester_beyond_duration_rejected(fake_db):
    with pytest.raises(ValidationError):
        svc.create_subject(_ok(semester_number=9))


@pytest.mark.parametrize("bad", [
    {"subject_code": ""}, {"subject_name": " "}, {"semester_number": 0},
    {"semester_number": "x"}, {"subject_type": "Seminar"}, {"credits": -1},
    {"credits": "four"}, {"course_id": ""},
])
def test_invalid_input_writes_nothing(fake_db, bad):
    with pytest.raises(ValidationError):
        svc.create_subject(_ok(**bad))
    assert fake_db.tables["am_subjects"] == []


def test_duplicate_code_in_same_course_rejected(fake_db):
    svc.create_subject(_ok())
    with pytest.raises(ValidationError):
        svc.create_subject(_ok(subject_code="Cs301"))
    assert len(fake_db.tables["am_subjects"]) == 1


def test_same_code_allowed_in_another_course(fake_db):
    svc.create_subject(_ok())
    svc.create_subject(_ok(course_id="k2", branch_id="b2"))
    assert len(fake_db.tables["am_subjects"]) == 2


def test_inactive_course_refused(fake_db):
    fake_db.tables["am_courses"][0]["is_active"] = False
    with pytest.raises(ValidationError):
        svc.create_subject(_ok())


def test_inactive_branch_refused(fake_db):
    fake_db.tables["am_branches"][0]["is_active"] = False
    with pytest.raises(ValidationError):
        svc.create_subject(_ok())


def test_non_admin_refused(fake_db, monkeypatch):
    monkeypatch.setattr(access.st, "session_state", {})
    with pytest.raises(PermissionError):
        svc.create_subject(_ok())
    with pytest.raises(PermissionError):
        svc.list_subjects()


def test_update_keeps_code_and_audits(fake_db):
    svc.create_subject(_ok())
    sid = fake_db.tables["am_subjects"][0]["id"]
    svc.update_subject(sid, {"subject_name": "Advanced Data Structures", "subject_code": "XX999"})
    row = fake_db.tables["am_subjects"][0]
    assert row["subject_name"] == "Advanced Data Structures"
    assert row["subject_code"] == "CS301"
    assert fake_db.tables["am_audit_logs"][-1]["previous_data"]["subject_name"] == "Data Structures"


def test_deactivate_is_soft_and_hidden(fake_db):
    svc.create_subject(_ok())
    sid = fake_db.tables["am_subjects"][0]["id"]
    svc.set_subject_active(sid, False)
    assert fake_db.tables["am_subjects"][0]["is_active"] is False
    assert svc.list_subjects(active_only=True) == []
    assert fake_db.tables["am_audit_logs"][-1]["action"] == "deactivate"


def test_cannot_reactivate_under_inactive_course(fake_db):
    svc.create_subject(_ok())
    sid = fake_db.tables["am_subjects"][0]["id"]
    svc.set_subject_active(sid, False)
    fake_db.tables["am_courses"][0]["is_active"] = False
    with pytest.raises(ValidationError):
        svc.set_subject_active(sid, True)
