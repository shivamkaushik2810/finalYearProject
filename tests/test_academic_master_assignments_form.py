import pytest

from src.analytics import access
from src.database import am_faculty_assignments as repo
from src.screens import academic_master_assignments_form as form


def test_dropdown_lists_only_approved_active_teachers_for_subject():
    rows = [
        {"teacher_id": "t1", "subject_id": "s1", "approval_status": "approved"},
        {"teacher_id": "t2", "subject_id": "s1", "approval_status": "pending"},
        {"teacher_id": "t3", "subject_id": "s1", "approval_status": "approved"},
        {"teacher_id": "t1", "subject_id": "s2", "approval_status": "approved"},
    ]
    got = form.approved_teachers_for(rows, "s1", {"t1", "t2"})
    assert got == ["t1"]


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
    monkeypatch.setattr(form.elig.repo, "find_pair",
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


def test_assign_success_message(fake_db):
    ok, msg = form.run_assign(_ok())
    assert ok and msg == "Teacher assigned."
    assert fake_db.tables["am_faculty_assignments"][0]["status"] == "active"


def test_unapproved_teacher_refused_even_if_request_bypasses_dropdown(fake_db):
    fake_db.tables["am_teacher_eligibility"][0]["approval_status"] = "pending"
    ok, msg = form.run_assign(_ok())
    assert not ok and "not approved" in msg
    assert fake_db.tables["am_faculty_assignments"] == []


def test_duplicate_primary_message(fake_db):
    form.run_assign(_ok())
    ok, msg = form.run_assign(_ok())
    assert not ok and "already has an active primary" in msg


def test_session_mismatch_message(fake_db):
    ok, msg = form.run_assign(_ok(academic_session_id="other"))
    assert not ok and "Session mismatch" in msg


def test_end_assignment_message(fake_db, monkeypatch):
    monkeypatch.setattr(form.svc.repo, "get_assignment",
                        lambda aid: next(r for r in fake_db.tables["am_faculty_assignments"]
                                         if r["id"] == aid))
    monkeypatch.setattr(form.svc.repo, "update_assignment",
                        lambda aid, v: [fake_db.tables["am_faculty_assignments"][0].update(v)])
    form.run_assign(_ok())
    aid = fake_db.tables["am_faculty_assignments"][0]["id"]
    ok, msg = form.run_end(aid, "2026-12-31")
    assert ok and "kept as history" in msg
    assert fake_db.tables["am_faculty_assignments"][0]["status"] == "ended"


def test_non_admin_gets_message(fake_db, monkeypatch):
    monkeypatch.setattr(access.st, "session_state", {})
    ok, msg = form.run_assign(_ok())
    assert not ok and msg == "Administrator access required."
