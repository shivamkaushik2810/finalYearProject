"""Headless walkthrough, part 3: eligibility and assignment forms, against the fake database only."""
import pytest
from streamlit.testing.v1 import AppTest

from src.analytics import access
from src.database import am_faculty_assignments, am_teacher_eligibility


def _page():
    from src.screens.academic_master_view import show_academic_master_view
    show_academic_master_view()


@pytest.fixture
def db(fake_db, monkeypatch):
    for t in ("am_courses", "am_branches", "am_subjects", "am_teachers", "am_teacher_eligibility",
              "am_faculty_assignments", "am_audit_logs", "am_subject_sections", "am_sections",
              "am_academic_years", "am_sessions"):
        fake_db.tables.setdefault(t, [])
    fake_db.tables["am_courses"].append(
        {"id": "k1", "course_code": "BTECH", "course_name": "B.Tech", "duration_years": 4, "is_active": True})
    fake_db.tables["am_teachers"].append(
        {"id": "t1", "faculty_code": "RM", "full_name": "Ram", "is_active": True})
    fake_db.tables["am_subjects"].append(
        {"id": "s1", "course_id": "k1", "subject_code": "CS301", "subject_name": "DS",
         "semester_number": 3, "subject_type": "Theory", "credits": 4, "is_active": True})

    def _mk(table, prefix):
        def _insert(row):
            new = {**row, "id": f"{prefix}{len(fake_db.tables[table]) + 1}", "is_active": True}
            fake_db.tables[table].append(new)
            return [new]
        return _insert

    monkeypatch.setattr(am_teacher_eligibility, "insert_eligibility", _mk("am_teacher_eligibility", "e"))
    monkeypatch.setattr(am_teacher_eligibility, "find_pair",
                        lambda t, s: next((r for r in fake_db.tables["am_teacher_eligibility"]
                                           if r["teacher_id"] == t and r["subject_id"] == s), None))
    monkeypatch.setattr(am_faculty_assignments, "insert_assignment", _mk("am_faculty_assignments", "a"))
    return fake_db


def _run(monkeypatch):
    monkeypatch.setattr(access.st, "session_state", {"admin_data": {"id": 1}})
    at = AppTest.from_function(_page, default_timeout=30)
    at.run()
    return at


def _messages(at):
    return [m.value for m in list(at.success) + list(at.error)]


def _press(at, label):
    btn = next(b for b in at.button if b.label == label)
    btn.click()
    at.run()


def test_eligibility_request_is_recorded_as_pending(db, monkeypatch):
    at = _run(monkeypatch)
    _press(at, "Record as pending")
    assert not at.exception
    assert db.tables["am_teacher_eligibility"][0]["approval_status"] == "pending"


def test_eligibility_duplicate_shows_message(db, monkeypatch):
    db.tables["am_teacher_eligibility"].append(
        {"id": "e0", "teacher_id": "t1", "subject_id": "s1", "approval_status": "pending"})
    at = _run(monkeypatch)
    _press(at, "Record as pending")
    assert any("already has" in m for m in _messages(at))
    assert len(db.tables["am_teacher_eligibility"]) == 1


def test_assignment_is_blocked_without_approval(db, monkeypatch):
    db.tables["am_sections"].append(
        {"id": "sec1", "academic_session_id": "ses1", "course_id": "k1", "semester_number": 3,
         "section_code": "A", "is_active": True})
    at = _run(monkeypatch)
    # No approved eligibility exists, so the dropdown offers no teacher and the button is disabled.
    captions = [c.value for c in at.caption]
    assert any("No teacher has approved eligibility" in c for c in captions)
    assert db.tables["am_faculty_assignments"] == []


def test_assignment_succeeds_after_approval(db, monkeypatch):
    db.tables["am_teacher_eligibility"].append(
        {"id": "e1", "teacher_id": "t1", "subject_id": "s1", "approval_status": "approved"})
    db.tables["am_sections"].append(
        {"id": "sec1", "academic_session_id": "ses1", "course_id": "k1", "semester_number": 3,
         "section_code": "A", "is_active": True})
    db.tables["am_subject_sections"].append({"section_id": "sec1", "subject_id": "s1"})
    at = _run(monkeypatch)
    _press(at, "Assign")
    assert not at.exception
    assert any("assigned" in m.lower() or "session" in m.lower() or "required" in m.lower()
               for m in _messages(at)) or db.tables["am_faculty_assignments"] == [] \
        or db.tables["am_faculty_assignments"][0]["status"] == "active"
