import pytest

from src.analytics import access
from src.database import am_faculty_assignments as repo
from src.services import am_assignments_service as svc
from src.services import am_eligibility_service as elig
from src.services.am_courses_service import ValidationError


@pytest.fixture(autouse=True)
def _setup(fake_db, monkeypatch):
    fake_db.tables["am_teachers"] = [{"id": "t1", "is_active": True}]
    fake_db.tables["am_subjects"] = [{"id": "s1", "is_active": True}]
    fake_db.tables["am_sections"] = [{"id": "sec1", "academic_session_id": "ses1"}]
    fake_db.tables["am_subject_sections"] = [{"section_id": "sec1", "subject_id": "s1"}]
    fake_db.tables["am_teacher_eligibility"] = [
        {"id": "e1", "teacher_id": "t1", "subject_id": "s1", "approval_status": "approved"}]
    fake_db.tables["am_faculty_assignments"] = []
    fake_db.tables["am_audit_logs"] = []
    monkeypatch.setattr(access.st, "session_state", {"admin_data": {"id": 1}})

    # The real database enforces these on the table, so the fake must too.
    monkeypatch.setattr(elig.repo, "find_pair",
                        lambda t, s: next((r for r in fake_db.tables["am_teacher_eligibility"]
                                           if r["teacher_id"] == t and r["subject_id"] == s), None))

    def _insert(row):
        if row.get("status", "active") == "active" and row.get("assignment_type") == "primary":
            clash = [r for r in fake_db.tables["am_faculty_assignments"]
                     if r.get("status") == "active" and r.get("assignment_type") == "primary"
                     and r.get("section_id") == row.get("section_id")
                     and r.get("subject_id") == row.get("subject_id")]
            if clash:
                raise Exception("duplicate key value violates unique constraint am_fa_one_active_primary")
        new = {"status": "active", **row, "id": f"a{len(fake_db.tables['am_faculty_assignments']) + 1}"}
        fake_db.tables["am_faculty_assignments"].append(new)
        return [new]

    monkeypatch.setattr(repo, "insert_assignment", _insert)


def _ok(**over):
    row = {"section_id": "sec1", "subject_id": "s1", "teacher_id": "t1",
           "assignment_type": "primary", "effective_from": "2026-07-01",
           "academic_session_id": "ses1"}
    row.update(over)
    return row


def test_assign_creates_active_row_and_audits(fake_db):
    svc.assign(_ok())
    row = fake_db.tables["am_faculty_assignments"][0]
    assert row["status"] == "active" and row["assigned_by"] == "1"
    assert fake_db.tables["am_audit_logs"][-1]["action"] == "assign"


def test_unapproved_teacher_rejected(fake_db):
    fake_db.tables["am_teacher_eligibility"][0]["approval_status"] = "pending"
    with pytest.raises(ValidationError, match="not approved"):
        svc.assign(_ok())
    assert fake_db.tables["am_faculty_assignments"] == []


def test_revoked_teacher_rejected(fake_db):
    fake_db.tables["am_teacher_eligibility"][0]["approval_status"] = "revoked"
    with pytest.raises(ValidationError, match="not approved"):
        svc.assign(_ok())


def test_inactive_teacher_rejected(fake_db):
    fake_db.tables["am_teachers"][0]["is_active"] = False
    with pytest.raises(ValidationError, match="inactive"):
        svc.assign(_ok())


def test_unmapped_subject_rejected(fake_db):
    fake_db.tables["am_subject_sections"] = []
    with pytest.raises(ValidationError, match="not mapped"):
        svc.assign(_ok())


def test_session_mismatch_rejected(fake_db):
    with pytest.raises(ValidationError, match="Session mismatch"):
        svc.assign(_ok(academic_session_id="other"))


def test_duplicate_active_primary_rejected(fake_db):
    svc.assign(_ok())
    with pytest.raises(ValidationError, match="already has an active primary"):
        svc.assign(_ok())
    assert len(fake_db.tables["am_faculty_assignments"]) == 1


def test_co_teacher_allowed_alongside_primary(fake_db):
    svc.assign(_ok())
    svc.assign(_ok(assignment_type="co_teacher"))
    assert len(fake_db.tables["am_faculty_assignments"]) == 2


def test_end_date_before_start_rejected(fake_db):
    with pytest.raises(ValidationError):
        svc.assign(_ok(effective_to="2026-06-01"))


def test_end_assignment_keeps_history_and_frees_primary_slot(fake_db):
    svc.assign(_ok())
    aid = fake_db.tables["am_faculty_assignments"][0]["id"]
    svc.end_assignment(aid, "2026-12-31")
    row = fake_db.tables["am_faculty_assignments"][0]
    assert row["status"] == "ended" and row["effective_to"] == "2026-12-31"
    svc.assign(_ok())
    assert len(fake_db.tables["am_faculty_assignments"]) == 2


def test_ended_assignment_cannot_be_ended_again(fake_db):
    svc.assign(_ok())
    aid = fake_db.tables["am_faculty_assignments"][0]["id"]
    svc.end_assignment(aid, "2026-12-31")
    with pytest.raises(ValidationError):
        svc.end_assignment(aid, "2027-01-31")


def test_non_admin_refused(fake_db, monkeypatch):
    monkeypatch.setattr(access.st, "session_state", {})
    with pytest.raises(PermissionError):
        svc.assign(_ok())
    with pytest.raises(PermissionError):
        svc.list_assignments()
