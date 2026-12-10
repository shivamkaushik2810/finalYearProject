import pytest

from src.analytics import access
from src.services import am_branches_service as svc
from src.services.am_courses_service import ValidationError

COURSE = {"id": "k1", "course_code": "BTECH", "course_name": "B.Tech",
          "duration_years": 4, "is_active": True}


@pytest.fixture(autouse=True)
def _setup(fake_db, monkeypatch):
    from src.database import am_branches as repo
    fake_db.tables["am_courses"] = [dict(COURSE)]
    fake_db.tables["am_branches"] = []
    fake_db.tables["am_audit_logs"] = []
    monkeypatch.setattr(access.st, "session_state", {"admin_data": {"id": 1}})

    def _insert(row):
        # Test stand-in: the real database assigns the id on insert.
        new = {**row, "id": f"b{len(fake_db.tables['am_branches']) + 1}"}
        fake_db.tables["am_branches"].append(new)
        return [new]

    monkeypatch.setattr(repo, "insert_branch", _insert)


def _ok(**over):
    row = {"course_id": "k1", "branch_code": "cse", "branch_name": "Computer Science"}
    row.update(over)
    return row


def test_create_normalises_and_audits(fake_db):
    svc.create_branch(_ok())
    stored = fake_db.tables["am_branches"][0]
    assert stored["branch_code"] == "CSE"
    assert fake_db.tables["am_audit_logs"][0]["action"] == "create"


def test_same_code_allowed_in_another_course(fake_db):
    fake_db.tables["am_courses"].append(
        {"id": "k2", "course_code": "MTECH", "course_name": "M.Tech", "duration_years": 2, "is_active": True})
    svc.create_branch(_ok())
    svc.create_branch(_ok(course_id="k2"))
    assert len(fake_db.tables["am_branches"]) == 2


def test_duplicate_code_in_same_course_rejected(fake_db):
    svc.create_branch(_ok())
    with pytest.raises(ValidationError):
        svc.create_branch(_ok(branch_code="Cse"))
    assert len(fake_db.tables["am_branches"]) == 1


def test_inactive_course_refuses_new_branch(fake_db):
    fake_db.tables["am_courses"][0]["is_active"] = False
    with pytest.raises(ValidationError):
        svc.create_branch(_ok())
    assert fake_db.tables["am_branches"] == []


def test_unknown_course_refused(fake_db):
    with pytest.raises(ValidationError):
        svc.create_branch(_ok(course_id="missing"))


@pytest.mark.parametrize("bad", [
    {"branch_code": ""}, {"branch_code": "X" * 21}, {"branch_name": " "}, {"course_id": ""},
])
def test_invalid_input_writes_nothing(fake_db, bad):
    with pytest.raises(ValidationError):
        svc.create_branch(_ok(**bad))
    assert fake_db.tables["am_branches"] == []


def test_non_admin_refused(fake_db, monkeypatch):
    monkeypatch.setattr(access.st, "session_state", {})
    with pytest.raises(PermissionError):
        svc.create_branch(_ok())
    with pytest.raises(PermissionError):
        svc.list_branches()


def test_update_audits_previous_and_new(fake_db):
    svc.create_branch(_ok())
    bid = fake_db.tables["am_branches"][0]["id"]
    svc.update_branch(bid, {"branch_name": "Computer Science and Engineering"})
    audit = fake_db.tables["am_audit_logs"][-1]
    assert audit["action"] == "update"
    assert audit["previous_data"]["branch_name"] == "Computer Science"
    assert audit["updated_data"]["branch_name"] == "Computer Science and Engineering"


def test_deactivate_is_soft_and_hidden_from_active_list(fake_db):
    svc.create_branch(_ok())
    bid = fake_db.tables["am_branches"][0]["id"]
    svc.set_branch_active(bid, False)
    assert fake_db.tables["am_branches"][0]["is_active"] is False
    assert svc.list_branches(active_only=True) == []
    assert fake_db.tables["am_audit_logs"][-1]["action"] == "deactivate"


def test_cannot_reactivate_under_inactive_course(fake_db):
    svc.create_branch(_ok())
    bid = fake_db.tables["am_branches"][0]["id"]
    svc.set_branch_active(bid, False)
    fake_db.tables["am_courses"][0]["is_active"] = False
    with pytest.raises(ValidationError):
        svc.set_branch_active(bid, True)
