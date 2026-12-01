import pytest

from src.analytics import access
from src.database import am_academic_years as repo
from src.services import am_years_service as svc
from src.services.am_courses_service import ValidationError

COURSE = {"id": "k1", "course_code": "BTECH", "course_name": "B.Tech",
          "duration_years": 4, "is_active": True}


@pytest.fixture(autouse=True)
def _setup(fake_db, monkeypatch):
    fake_db.tables["am_courses"] = [dict(COURSE)]
    fake_db.tables["am_academic_years"] = []
    fake_db.tables["am_audit_logs"] = []
    monkeypatch.setattr(access.st, "session_state", {"admin_data": {"id": 1}})

    def _insert(row):
        # Test stand-in: the real database assigns the id on insert.
        new = {**row, "id": f"y{len(fake_db.tables['am_academic_years']) + 1}"}
        fake_db.tables["am_academic_years"].append(new)
        return [new]

    monkeypatch.setattr(repo, "insert_year", _insert)


def _ok(**over):
    row = {"course_id": "k1", "year_number": 2, "year_name": "Second year"}
    row.update(over)
    return row


def test_create_stores_and_audits(fake_db):
    svc.create_year(_ok(year_name="  Second year  "))
    stored = fake_db.tables["am_academic_years"][0]
    assert stored["year_name"] == "Second year"
    assert fake_db.tables["am_audit_logs"][-1]["action"] == "create"


def test_year_beyond_course_duration_rejected(fake_db):
    with pytest.raises(ValidationError):
        svc.create_year(_ok(year_number=5))
    assert fake_db.tables["am_academic_years"] == []


@pytest.mark.parametrize("bad", [
    {"year_number": 0}, {"year_number": "two"}, {"year_name": " "}, {"course_id": ""},
])
def test_invalid_input_writes_nothing(fake_db, bad):
    with pytest.raises(ValidationError):
        svc.create_year(_ok(**bad))
    assert fake_db.tables["am_academic_years"] == []


def test_duplicate_number_in_same_course_rejected(fake_db):
    svc.create_year(_ok())
    with pytest.raises(ValidationError):
        svc.create_year(_ok(year_name="Another second"))
    assert len(fake_db.tables["am_academic_years"]) == 1


def test_same_number_allowed_in_another_course(fake_db):
    fake_db.tables["am_courses"].append(
        {"id": "k2", "course_code": "MTECH", "course_name": "M.Tech",
         "duration_years": 2, "is_active": True})
    svc.create_year(_ok())
    svc.create_year(_ok(course_id="k2"))
    assert len(fake_db.tables["am_academic_years"]) == 2


def test_inactive_course_refuses_new_year(fake_db):
    fake_db.tables["am_courses"][0]["is_active"] = False
    with pytest.raises(ValidationError):
        svc.create_year(_ok())
    assert fake_db.tables["am_academic_years"] == []


def test_non_admin_refused(fake_db, monkeypatch):
    monkeypatch.setattr(access.st, "session_state", {})
    with pytest.raises(PermissionError):
        svc.create_year(_ok())
    with pytest.raises(PermissionError):
        svc.list_years()


def test_update_changes_name_only_and_audits(fake_db):
    svc.create_year(_ok())
    yid = fake_db.tables["am_academic_years"][0]["id"]
    svc.update_year(yid, {"year_name": "Sophomore year", "year_number": 3})
    row = fake_db.tables["am_academic_years"][0]
    assert row["year_name"] == "Sophomore year"
    assert row["year_number"] == 2
    audit = fake_db.tables["am_audit_logs"][-1]
    assert audit["action"] == "update"
    assert audit["previous_data"]["year_name"] == "Second year"


def test_deactivate_is_soft_and_hidden_from_active_list(fake_db):
    svc.create_year(_ok())
    yid = fake_db.tables["am_academic_years"][0]["id"]
    svc.set_year_active(yid, False)
    assert fake_db.tables["am_academic_years"][0]["is_active"] is False
    assert svc.list_years(active_only=True) == []
    assert fake_db.tables["am_audit_logs"][-1]["action"] == "deactivate"


def test_cannot_reactivate_under_inactive_course(fake_db):
    svc.create_year(_ok())
    yid = fake_db.tables["am_academic_years"][0]["id"]
    svc.set_year_active(yid, False)
    fake_db.tables["am_courses"][0]["is_active"] = False
    with pytest.raises(ValidationError):
        svc.set_year_active(yid, True)
