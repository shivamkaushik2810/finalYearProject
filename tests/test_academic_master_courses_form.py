import pytest

from src.analytics import access
from src.screens import academic_master_courses_form as form


@pytest.fixture(autouse=True)
def _setup(fake_db, monkeypatch):
    fake_db.tables["am_courses"] = []
    fake_db.tables["am_audit_logs"] = []
    monkeypatch.setattr(access.st, "session_state", {"admin_data": {"id": 1}})


def test_create_success_writes_one_course(fake_db):
    ok, msg = form.run_create({"course_code": "btech", "course_name": "B.Tech", "duration_years": 4})
    assert ok and msg == "Course created."
    assert fake_db.tables["am_courses"][0]["course_code"] == "BTECH"


def test_create_validation_message_is_returned_not_raised(fake_db):
    ok, msg = form.run_create({"course_code": "", "course_name": "B.Tech", "duration_years": 4})
    assert not ok and "Course code" in msg
    assert fake_db.tables["am_courses"] == []


def test_non_admin_gets_a_message(fake_db, monkeypatch):
    monkeypatch.setattr(access.st, "session_state", {})
    ok, msg = form.run_create({"course_code": "X", "course_name": "X", "duration_years": 1})
    assert not ok and msg == "Administrator access required."
    assert fake_db.tables["am_courses"] == []


def test_update_and_deactivate_round_trip(fake_db):
    fake_db.tables["am_courses"] = [
        {"id": "c1", "course_code": "BTECH", "course_name": "B.Tech", "duration_years": 4, "is_active": True}]
    ok, _ = form.run_update("c1", {"course_name": "Bachelor of Technology", "duration_years": 4})
    assert ok and fake_db.tables["am_courses"][0]["course_name"] == "Bachelor of Technology"
    ok, msg = form.run_set_active("c1", False)
    assert ok and msg == "Course deactivated."
    assert fake_db.tables["am_courses"][0]["is_active"] is False


def test_importing_the_form_module_writes_nothing(fake_db):
    import importlib
    importlib.reload(form)
    assert fake_db.tables["am_courses"] == []
