"""Headless walkthrough of the Academic master page against the fake database.
Uses Streamlit AppTest, so the real widgets and submit buttons are exercised.
Real Supabase is never contacted."""
import pytest
from streamlit.testing.v1 import AppTest

from src.analytics import access
from src.database import am_audit, am_branches, am_courses, am_subjects, am_teacher_eligibility
from src.database import am_teachers


def _page():
    from src.screens.academic_master_view import show_academic_master_view
    show_academic_master_view()


@pytest.fixture
def fake_tables(fake_db, monkeypatch):
    for t in ("am_courses", "am_branches", "am_subjects", "am_teachers", "am_teacher_eligibility",
              "am_faculty_assignments", "am_audit_logs", "am_subject_sections", "am_sections",
              "am_academic_years", "am_sessions"):
        fake_db.tables.setdefault(t, [])

    def _mk(table, prefix):
        def _insert(row):
            new = {**row, "id": f"{prefix}{len(fake_db.tables[table]) + 1}", "is_active": True}
            fake_db.tables[table].append(new)
            return [new]
        return _insert

    monkeypatch.setattr(am_courses, "insert_course", _mk("am_courses", "c"))
    monkeypatch.setattr(am_branches, "insert_branch", _mk("am_branches", "b"))
    monkeypatch.setattr(am_subjects, "insert_subject", _mk("am_subjects", "s"))
    monkeypatch.setattr(am_teachers, "insert_teacher", _mk("am_teachers", "t"))
    monkeypatch.setattr(am_teacher_eligibility, "insert_eligibility", _mk("am_teacher_eligibility", "e"))
    return fake_db


def _run(monkeypatch):
    monkeypatch.setattr(access.st, "session_state", {"admin_data": {"id": 1}})
    at = AppTest.from_function(_page, default_timeout=30)
    at.run()
    return at


def _messages(at):
    return [m.value for m in list(at.success) + list(at.error)]


def test_page_renders_without_exceptions(fake_tables, monkeypatch):
    at = _run(monkeypatch)
    assert not at.exception
    assert any(h.value == "Academic master" for h in at.header)


def test_course_form_creates_a_course(fake_tables, monkeypatch):
    at = _run(monkeypatch)
    at.text_input(key="am_course_new_code").input("TST9")
    at.text_input(key="am_course_new_name").input("Walkthrough course")
    at.button[0].click()  # first button on the page is the course form's submit
    at.run()
    assert not at.exception
    assert fake_tables.tables["am_courses"][0]["course_code"] == "TST9"


def test_course_form_shows_validation_message(fake_tables, monkeypatch):
    at = _run(monkeypatch)
    at.text_input(key="am_course_new_code").input("")
    at.text_input(key="am_course_new_name").input("Nothing")
    at.button[0].click()
    at.run()
    assert not at.exception
    assert any("Course code" in m for m in _messages(at))
    assert fake_tables.tables["am_courses"] == []


def test_nothing_is_written_on_page_load(fake_tables, monkeypatch):
    _run(monkeypatch)
    for t in ("am_courses", "am_branches", "am_subjects", "am_teachers", "am_teacher_eligibility"):
        assert fake_tables.tables[t] == [], t
