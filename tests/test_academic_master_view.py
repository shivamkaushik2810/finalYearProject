"""Academic Master page: loaders return lists for an admin, and non-admins are refused."""
from streamlit.testing.v1 import AppTest

from src.analytics import access
from src.screens import academic_master_view as view

TABLES = ("am_courses", "am_branches", "am_academic_years", "am_sections", "am_sessions",
          "am_subjects", "am_teachers", "am_teacher_eligibility", "am_faculty_assignments",
          "am_subject_sections", "am_audit_logs")


def test_every_loader_returns_a_list_for_admin(fake_db, monkeypatch):
    monkeypatch.setattr(access.st, "session_state", {"admin_data": {"id": 1}})
    for table in TABLES:
        fake_db.tables.setdefault(table, [])
    for key, loader in view.LOADERS.items():
        assert isinstance(loader(), list), key


def test_page_refuses_non_admin(fake_db):
    def _page():
        from src.screens.academic_master_view import show_academic_master_view
        show_academic_master_view()

    at = AppTest.from_function(_page, default_timeout=30)
    at.run()
    assert [e.value for e in at.error] == ["Administrator access required."]
