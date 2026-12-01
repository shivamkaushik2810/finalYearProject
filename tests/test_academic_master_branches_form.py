import pytest

from src.analytics import access
from src.database import am_branches as repo
from src.screens import academic_master_branches_form as form

COURSE = {"id": "k1", "course_code": "BTECH", "course_name": "B.Tech",
          "duration_years": 4, "is_active": True}


@pytest.fixture(autouse=True)
def _setup(fake_db, monkeypatch):
    fake_db.tables["am_courses"] = [dict(COURSE)]
    fake_db.tables["am_branches"] = []
    fake_db.tables["am_audit_logs"] = []
    monkeypatch.setattr(access.st, "session_state", {"admin_data": {"id": 1}})

    def _insert(row):
        new = {**row, "id": f"b{len(fake_db.tables['am_branches']) + 1}", "is_active": True}
        fake_db.tables["am_branches"].append(new)
        return [new]

    monkeypatch.setattr(repo, "insert_branch", _insert)


def test_dependent_dropdown_shows_only_the_chosen_courses_branches():
    rows = [{"id": "b1", "course_id": "k1"}, {"id": "b2", "course_id": "k2"}]
    assert [b["id"] for b in form.branches_for_course(rows, "k1")] == ["b1"]


def test_create_stores_normalised_branch(fake_db):
    ok, msg = form.run_create_branch({"course_id": "k1", "branch_code": "cse",
                                      "branch_name": "Computer Science"})
    assert ok and msg == "Branch created."
    assert fake_db.tables["am_branches"][0]["branch_code"] == "CSE"


def test_create_validation_message_is_returned(fake_db):
    ok, msg = form.run_create_branch({"course_id": "k1", "branch_code": "",
                                      "branch_name": "CS"})
    assert not ok and "Branch code" in msg
    assert fake_db.tables["am_branches"] == []


def test_inactive_course_message_is_returned(fake_db):
    fake_db.tables["am_courses"][0]["is_active"] = False
    ok, msg = form.run_create_branch({"course_id": "k1", "branch_code": "CSE",
                                      "branch_name": "CS"})
    assert not ok and "inactive course" in msg


def test_non_admin_gets_a_message(fake_db, monkeypatch):
    monkeypatch.setattr(access.st, "session_state", {})
    ok, msg = form.run_create_branch({"course_id": "k1", "branch_code": "CSE",
                                      "branch_name": "CS"})
    assert not ok and msg == "Administrator access required."


def test_update_and_deactivate_round_trip(fake_db):
    form.run_create_branch({"course_id": "k1", "branch_code": "CSE", "branch_name": "CS"})
    bid = fake_db.tables["am_branches"][0]["id"]
    ok, _ = form.run_update_branch(bid, {"branch_name": "Computer Science and Engineering"})
    assert ok
    assert fake_db.tables["am_branches"][0]["branch_name"] == "Computer Science and Engineering"
    ok, msg = form.run_set_branch_active(bid, False)
    assert ok and msg == "Branch deactivated."
    assert fake_db.tables["am_branches"][0]["is_active"] is False


def test_reactivate_message(fake_db):
    form.run_create_branch({"course_id": "k1", "branch_code": "CSE", "branch_name": "CS"})
    bid = fake_db.tables["am_branches"][0]["id"]
    form.run_set_branch_active(bid, False)
    ok, msg = form.run_set_branch_active(bid, True)
    assert ok and msg == "Branch reactivated."
