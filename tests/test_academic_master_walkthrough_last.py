"""Headless walkthrough, part 3: eligibility and assignment forms, against the fake database only."""
import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from src.analytics import access
from src.database import am_courses, am_faculty_assignments, am_subjects, am_teacher_eligibility, am_teachers

TABLES = ("am_courses", "am_branches", "am_subjects", "am_teachers", "am_teacher_eligibility",
          "am_faculty_assignments", "am_audit_logs", "am_subject_sections", "am_sections",
          "am_academic_years", "am_sessions")


def _page():
    from src.screens.academic_master_view import show_academic_master_view
    show_academic_master_view()


@pytest.fixture(autouse=True)
def _fresh_cache():
    st.cache_data.clear()
    yield
    st.cache_data.clear()


@pytest.fixture
def db(fake_db, monkeypatch):
    for t in TABLES:
        fake_db.tables.setdefault(t, [])
    fake_db.tables["am_courses"].append(
        {"id": "k1", "course_code": "BTECH", "course_name": "B.Tech", "duration_years": 4, "is_active": True})
    fake_db.tables["am_teachers"].append(
        {"id": "t1", "faculty_code": "RM", "full_name": "Ram Mehta", "is_active": True,
         "employment_status": "regular"})
    fake_db.tables["am_subjects"].append(
        {"id": "s1", "course_id": "k1", "subject_code": "CS301", "subject_name": "Data Structures",
         "semester_number": 3, "subject_type": "Theory", "credits": 4, "is_active": True})
    fake_db.tables["am_sections"].append(
        {"id": "sec1", "section_code": "3A", "semester_number": 3, "is_active": True,
         "academic_session_id": "ses1", "course_id": "k1"})
    fake_db.tables["am_subject_sections"].append({"section_id": "sec1", "subject_id": "s1"})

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
    monkeypatch.setenv("AM_WRITES_ENABLED", "1")
    monkeypatch.setattr(access.st, "session_state", {"admin_data": {"id": 1}})
    at = AppTest.from_function(_page, default_timeout=30)
    at.run()
    return at


def _open_add(at, section):
    at.button(key=f"nav_{section}").click()
    at.run()
    at.button(key=f"add_{section}").click()
    at.run()


def _press(at, label):
    matches = [b for b in at.button if b.label == label]
    matches[-1].click()
    at.run()


def _messages(at):
    return [m.value for m in list(at.success) + list(at.error)]


def test_eligibility_request_is_recorded_as_pending(db, monkeypatch):
    at = _run(monkeypatch)
    _open_add(at, "eligibility")
    _press(at, "Record as pending")
    assert not at.exception
    assert db.tables["am_teacher_eligibility"][0]["approval_status"] == "pending"


def test_eligibility_duplicate_shows_message(db, monkeypatch):
    db.tables["am_teacher_eligibility"].append(
        {"id": "e0", "teacher_id": "t1", "subject_id": "s1", "approval_status": "pending"})
    at = _run(monkeypatch)
    _open_add(at, "eligibility")
    _press(at, "Record as pending")
    assert not at.exception
    assert len(db.tables["am_teacher_eligibility"]) == 1
    assert _messages(at), "a duplicate request should show a message"


def test_assignment_is_blocked_without_approval(db, monkeypatch):
    at = _run(monkeypatch)
    _open_add(at, "assignments")
    captions = [c.value for c in at.caption]
    assert any("No teacher has approved eligibility" in c for c in captions)
    assert db.tables["am_faculty_assignments"] == []


def test_assignment_succeeds_after_approval(db, monkeypatch):
    db.tables["am_teacher_eligibility"].append(
        {"id": "e1", "teacher_id": "t1", "subject_id": "s1", "approval_status": "approved"})
    at = _run(monkeypatch)
    _open_add(at, "assignments")
    _press(at, "Assign")
    assert not at.exception
    assert "Teacher assigned." in _messages(at)
    rows = db.tables["am_faculty_assignments"]
    assert len(rows) == 1
    assert rows[0]["teacher_id"] == "t1" and rows[0]["status"] == "active"
