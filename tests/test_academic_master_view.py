import inspect

import pytest

from src.analytics import access
from src.screens import academic_master_view as view


def test_every_view_returns_a_list_for_admin(fake_db, monkeypatch):
    monkeypatch.setattr(access.st, "session_state", {"admin_data": {"id": 1}})
    for table in ("am_courses", "am_branches", "am_academic_years", "am_sections",
                  "am_subjects", "am_teachers", "am_teacher_eligibility",
                  "am_faculty_assignments"):
        fake_db.tables.setdefault(table, [])
    for name, loader in view.VIEWS.items():
        assert isinstance(loader(), list), name


def test_views_refuse_non_admin(fake_db, monkeypatch):
    monkeypatch.setattr(access.st, "session_state", {})
    with pytest.raises(PermissionError):
        view.VIEWS["Courses"]()


def test_view_module_has_no_write_calls():
    src = inspect.getsource(view)
    for word in ("insert_", "update_", "create_", "set_", "assign(", "delete"):
        assert word not in src, f"read-only view must not call {word}"
