"""Headless walkthrough, part 2: branch, subject and faculty forms.
Drives the real Academic Master page with AppTest against the fake database only."""
import pytest
from streamlit.testing.v1 import AppTest

from src.analytics import access
from src.database import am_branches, am_faculty_assignments, am_subjects, am_teacher_eligibility
from src.database import am_teachers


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

    def _mk(table, prefix):
        def _insert(row):
            new = {**row, "id": f"{prefix}{len(fake_db.tables[table]) + 1}", "is_active": True}
            fake_db.tables[table].append(new)
            return [new]
        return _insert

    monkeypatch.setattr(am_branches, "insert_branch", _mk("am_branches", "b"))
    monkeypatch.setattr(am_subjects, "insert_subject", _mk("am_subjects", "s"))
    monkeypatch.setattr(am_teachers, "insert_teacher", _mk("am_teachers", "t"))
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


def _open(at, nav_key):
    """Select the section in the left menu, then open its Add drawer."""
    at.button(key=f"nav_{nav_key}").click()
    at.run()
    at.button(key=f"add_{nav_key}").click()
    at.run()


def _messages(at):
    return [m.value for m in list(at.success) + list(at.error)]


def _press(at, label):
    """The drawer's submit button shares its label with the top-of-page button,
    and the drawer renders last, so click the last match."""
    matches = [b for b in at.button if b.label == label]
    matches[-1].click()
    at.run()


def test_branch_form_creates_branch_under_selected_course(db, monkeypatch):
    at = _run(monkeypatch)
    _open(at, "branches")
    at.text_input(key="am_branch_new_code").input("CSE")
    at.text_input(key="am_branch_new_name").input("Computer Science")
    _press(at, "Add branch")
    assert not at.exception
    assert db.tables["am_branches"][0]["course_id"] == "k1"
    assert db.tables["am_branches"][0]["branch_code"] == "CSE"


def test_branch_form_shows_validation_message(db, monkeypatch):
    at = _run(monkeypatch)
    _open(at, "branches")
    at.text_input(key="am_branch_new_code").input("")
    at.text_input(key="am_branch_new_name").input("No code")
    _press(at, "Add branch")
    assert any("Branch code" in m for m in _messages(at))
    assert db.tables["am_branches"] == []


def test_subject_form_creates_subject_under_course(db, monkeypatch):
    at = _run(monkeypatch)
    _open(at, "subjects")
    at.text_input(key="am_subj_new_code").input("CS301")
    at.text_input(key="am_subj_new_name").input("Data Structures")
    at.number_input(key="am_subj_new_sem").set_value(3)
    _press(at, "Add subject")
    assert not at.exception
    assert db.tables["am_subjects"][0]["subject_code"] == "CS301"
    assert db.tables["am_subjects"][0]["course_id"] == "k1"


def test_subject_form_shows_semester_message(db, monkeypatch):
    at = _run(monkeypatch)
    _open(at, "subjects")
    at.text_input(key="am_subj_new_code").input("CS999")
    at.text_input(key="am_subj_new_name").input("Too deep")
    at.number_input(key="am_subj_new_sem").set_value(9)
    _press(at, "Add subject")
    assert any("beyond" in m for m in _messages(at))
    assert db.tables["am_subjects"] == []


def test_faculty_form_creates_directory_record(db, monkeypatch):
    at = _run(monkeypatch)
    _open(at, "faculty")
    at.text_input(key="am_t_new_code").input("RM")
    at.text_input(key="am_t_new_name").input("Ram Mehta")
    _press(at, "Add faculty record")
    assert not at.exception
    row = db.tables["am_teachers"][0]
    assert row["faculty_code"] == "RM" and "password" not in row


def test_faculty_form_shows_validation_message(db, monkeypatch):
    at = _run(monkeypatch)
    _open(at, "faculty")
    at.text_input(key="am_t_new_code").input("")
    at.text_input(key="am_t_new_name").input("Nobody")
    _press(at, "Add faculty record")
    assert any("Faculty code" in m for m in _messages(at))
    assert db.tables["am_teachers"] == []


def test_nothing_written_on_load_for_rest_of_page(db, monkeypatch):
    _run(monkeypatch)
    for t in ("am_branches", "am_subjects", "am_teachers", "am_teacher_eligibility",
              "am_faculty_assignments"):
        assert db.tables[t] == [], t
