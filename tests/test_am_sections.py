import pytest

from src.analytics import access
from src.database import am_sections as repo
from src.services import am_sections_service as svc
from src.services.am_courses_service import ValidationError

COURSE = {"id": "k1", "course_code": "BTECH", "course_name": "B.Tech",
          "duration_years": 4, "is_active": True}
OTHER = {"id": "k2", "course_code": "MTECH", "course_name": "M.Tech",
         "duration_years": 2, "is_active": True}
BRANCH = {"id": "b1", "course_id": "k1", "branch_code": "CSE", "branch_name": "CSE", "is_active": True}
OTHER_BRANCH = {"id": "b2", "course_id": "k2", "branch_code": "CSE", "branch_name": "CSE", "is_active": True}
YEAR = {"id": "y1", "course_id": "k1", "year_number": 2, "year_name": "Second", "is_active": True}
OTHER_YEAR = {"id": "y2", "course_id": "k2", "year_number": 1, "year_name": "First", "is_active": True}
SESSION = {"id": "s1", "session_code": "2026-27", "start_date": "2026-07-01",
           "end_date": "2027-06-30", "is_active": True}


@pytest.fixture(autouse=True)
def _setup(fake_db, monkeypatch):
    fake_db.tables["am_courses"] = [dict(COURSE), dict(OTHER)]
    fake_db.tables["am_branches"] = [dict(BRANCH), dict(OTHER_BRANCH)]
    fake_db.tables["am_academic_years"] = [dict(YEAR), dict(OTHER_YEAR)]
    fake_db.tables["am_sessions"] = [dict(SESSION)]
    fake_db.tables["am_sections"] = []
    fake_db.tables["am_audit_logs"] = []
    monkeypatch.setattr(access.st, "session_state", {"admin_data": {"id": 1}})

    def _insert(row):
        # Test stand-in: the real database assigns the id on insert.
        new = {**row, "id": f"sec{len(fake_db.tables['am_sections']) + 1}"}
        fake_db.tables["am_sections"].append(new)
        return [new]

    monkeypatch.setattr(repo, "insert_section", _insert)


def _ok(**over):
    row = {"course_id": "k1", "branch_id": "b1", "academic_year_id": "y1",
           "academic_session_id": "s1", "section_code": "a", "semester_number": 3, "capacity": 60}
    row.update(over)
    return row


def test_create_normalises_and_audits(fake_db):
    svc.create_section(_ok())
    stored = fake_db.tables["am_sections"][0]
    assert stored["section_code"] == "A"
    assert fake_db.tables["am_audit_logs"][-1]["action"] == "create"


def test_semester_beyond_course_duration_rejected(fake_db):
    with pytest.raises(ValidationError):
        svc.create_section(_ok(semester_number=9))   # 4-year course has 8 semesters
    assert fake_db.tables["am_sections"] == []


@pytest.mark.parametrize("bad", [
    {"section_code": ""}, {"section_code": "X" * 11}, {"semester_number": 0},
    {"semester_number": "three"}, {"capacity": 0}, {"course_id": ""},
])
def test_invalid_input_writes_nothing(fake_db, bad):
    with pytest.raises(ValidationError):
        svc.create_section(_ok(**bad))
    assert fake_db.tables["am_sections"] == []


def test_capacity_may_be_blank(fake_db):
    svc.create_section(_ok(capacity=None))
    assert fake_db.tables["am_sections"][0]["capacity"] is None


def test_branch_from_other_course_rejected(fake_db):
    with pytest.raises(ValidationError):
        svc.create_section(_ok(branch_id="b2"))


def test_year_from_other_course_rejected(fake_db):
    with pytest.raises(ValidationError):
        svc.create_section(_ok(academic_year_id="y2"))


def test_inactive_session_refused(fake_db):
    fake_db.tables["am_sessions"][0]["is_active"] = False
    with pytest.raises(ValidationError):
        svc.create_section(_ok())
    assert fake_db.tables["am_sections"] == []


def test_inactive_course_branch_or_year_refused(fake_db):
    fake_db.tables["am_courses"][0]["is_active"] = False
    with pytest.raises(ValidationError):
        svc.create_section(_ok())
    fake_db.tables["am_courses"][0]["is_active"] = True
    fake_db.tables["am_branches"][0]["is_active"] = False
    with pytest.raises(ValidationError):
        svc.create_section(_ok())
    fake_db.tables["am_branches"][0]["is_active"] = True
    fake_db.tables["am_academic_years"][0]["is_active"] = False
    with pytest.raises(ValidationError):
        svc.create_section(_ok())
    assert fake_db.tables["am_sections"] == []


def test_duplicate_in_same_session_branch_year_rejected(fake_db):
    svc.create_section(_ok())
    with pytest.raises(ValidationError):
        svc.create_section(_ok(section_code="A"))
    assert len(fake_db.tables["am_sections"]) == 1


def test_same_code_allowed_in_another_session(fake_db):
    fake_db.tables["am_sessions"].append(
        {"id": "s2", "session_code": "2027-28", "start_date": "2027-07-01",
         "end_date": "2028-06-30", "is_active": True})
    svc.create_section(_ok())
    svc.create_section(_ok(academic_session_id="s2"))
    assert len(fake_db.tables["am_sections"]) == 2


def test_non_admin_refused(fake_db, monkeypatch):
    monkeypatch.setattr(access.st, "session_state", {})
    with pytest.raises(PermissionError):
        svc.create_section(_ok())
    with pytest.raises(PermissionError):
        svc.list_sections()


def test_update_changes_name_and_capacity_only(fake_db):
    svc.create_section(_ok())
    sid = fake_db.tables["am_sections"][0]["id"]
    svc.update_section(sid, {"section_name": "Morning", "capacity": 45, "semester_number": 5})
    row = fake_db.tables["am_sections"][0]
    assert row["section_name"] == "Morning" and row["capacity"] == 45
    assert row["semester_number"] == 3
    audit = fake_db.tables["am_audit_logs"][-1]
    assert audit["action"] == "update"
    assert audit["previous_data"]["capacity"] == 60


def test_deactivate_is_soft_and_hidden(fake_db):
    svc.create_section(_ok())
    sid = fake_db.tables["am_sections"][0]["id"]
    svc.set_section_active(sid, False)
    assert fake_db.tables["am_sections"][0]["is_active"] is False
    assert svc.list_sections(active_only=True) == []
    assert fake_db.tables["am_audit_logs"][-1]["action"] == "deactivate"


def test_cannot_reactivate_when_session_is_inactive(fake_db):
    svc.create_section(_ok())
    sid = fake_db.tables["am_sections"][0]["id"]
    svc.set_section_active(sid, False)
    fake_db.tables["am_sessions"][0]["is_active"] = False
    with pytest.raises(ValidationError):
        svc.set_section_active(sid, True)
