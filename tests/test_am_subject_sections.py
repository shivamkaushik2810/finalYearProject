import pytest

from src.analytics import access
from src.database import am_subject_sections as repo
from src.services import am_subject_sections_service as svc
from src.services.am_courses_service import ValidationError

SECTION = {"id": "sec1", "course_id": "k1", "semester_number": 3, "is_active": True}
SUB_OK = {"id": "sub1", "course_id": "k1", "semester_number": 3, "is_active": True}
SUB_SEM4 = {"id": "sub2", "course_id": "k1", "semester_number": 4, "is_active": True}
SUB_OTHER_COURSE = {"id": "sub3", "course_id": "k2", "semester_number": 3, "is_active": True}


@pytest.fixture(autouse=True)
def _setup(fake_db, monkeypatch):
    fake_db.tables["am_sections"] = [dict(SECTION)]
    fake_db.tables["am_subjects"] = [dict(SUB_OK), dict(SUB_SEM4), dict(SUB_OTHER_COURSE)]
    fake_db.tables["am_subject_sections"] = []
    fake_db.tables["am_audit_logs"] = []
    monkeypatch.setattr(access.st, "session_state", {"admin_data": {"id": 1}})

    def _insert(row):
        # Test stand-in: the real database assigns the id on insert.
        new = {**row, "id": f"m{len(fake_db.tables['am_subject_sections']) + 1}"}
        fake_db.tables["am_subject_sections"].append(new)
        return [new]

    monkeypatch.setattr(repo, "insert_mapping", _insert)


def _ok(**over):
    row = {"section_id": "sec1", "subject_id": "sub1", "weekly_periods": 4}
    row.update(over)
    return row


def test_map_stores_and_audits(fake_db):
    svc.map_subject(_ok())
    assert fake_db.tables["am_subject_sections"][0]["weekly_periods"] == 4
    assert fake_db.tables["am_audit_logs"][-1]["action"] == "create"


def test_semester_mismatch_rejected(fake_db):
    with pytest.raises(ValidationError, match="Semester mismatch"):
        svc.map_subject(_ok(subject_id="sub2"))
    assert fake_db.tables["am_subject_sections"] == []


def test_course_mismatch_rejected(fake_db):
    with pytest.raises(ValidationError, match="Course mismatch"):
        svc.map_subject(_ok(subject_id="sub3"))
    assert fake_db.tables["am_subject_sections"] == []


def test_inactive_subject_or_section_refused(fake_db):
    fake_db.tables["am_subjects"][0]["is_active"] = False
    with pytest.raises(ValidationError):
        svc.map_subject(_ok())
    fake_db.tables["am_subjects"][0]["is_active"] = True
    fake_db.tables["am_sections"][0]["is_active"] = False
    with pytest.raises(ValidationError):
        svc.map_subject(_ok())
    assert fake_db.tables["am_subject_sections"] == []


@pytest.mark.parametrize("bad", [
    {"weekly_periods": -1}, {"weekly_periods": 31}, {"weekly_periods": "four"},
    {"section_id": ""}, {"subject_id": ""},
])
def test_invalid_input_writes_nothing(fake_db, bad):
    with pytest.raises(ValidationError):
        svc.map_subject(_ok(**bad))
    assert fake_db.tables["am_subject_sections"] == []


def test_duplicate_mapping_rejected(fake_db):
    svc.map_subject(_ok())
    with pytest.raises(ValidationError):
        svc.map_subject(_ok(weekly_periods=2))
    assert len(fake_db.tables["am_subject_sections"]) == 1


def test_update_changes_periods_only(fake_db):
    svc.map_subject(_ok())
    mid = fake_db.tables["am_subject_sections"][0]["id"]
    svc.update_mapping(mid, {"weekly_periods": 5, "subject_id": "sub2"})
    row = fake_db.tables["am_subject_sections"][0]
    assert row["weekly_periods"] == 5 and row["subject_id"] == "sub1"
    assert fake_db.tables["am_audit_logs"][-1]["action"] == "update"


def test_unmap_deletes_and_audits(fake_db):
    svc.map_subject(_ok())
    mid = fake_db.tables["am_subject_sections"][0]["id"]
    svc.unmap_subject(mid)
    assert fake_db.tables["am_subject_sections"] == []
    assert fake_db.tables["am_audit_logs"][-1]["action"] == "delete"


def test_non_admin_refused(fake_db, monkeypatch):
    monkeypatch.setattr(access.st, "session_state", {})
    with pytest.raises(PermissionError):
        svc.map_subject(_ok())
    with pytest.raises(PermissionError):
        svc.list_mappings()
