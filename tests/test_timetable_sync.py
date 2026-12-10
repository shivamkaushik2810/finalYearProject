import pytest

from src.analytics import access
from src.services import timetable_sync as sync


@pytest.fixture(autouse=True)
def _setup(fake_db, monkeypatch):
    fake_db.tables["timetable_entries"] = [
        {"version_id": 20, "am_section_id": "s-uuid", "subject_code": "BCS601", "faculty_code": "RM"},
        {"version_id": 20, "am_section_id": "s-uuid", "subject_code": "BCS602", "faculty_code": "XX"},
        {"version_id": 99, "am_section_id": "s-uuid", "subject_code": "OTHER", "faculty_code": "RM"},
    ]
    fake_db.tables["sections"] = [{"id": 1, "code": "3D"}]
    fake_db.tables["am_sections"] = [{"id": "s-uuid", "section_code": "3D"}]
    fake_db.tables["am_subjects"] = [{"id": "sub-a", "subject_code": "BCS601"},
                                     {"id": "sub-b", "subject_code": "BCS602"}]
    fake_db.tables["am_teachers"] = [{"faculty_code": "RM", "is_active": True}]
    fake_db.tables["am_subject_sections"] = [{"section_id": "s-uuid", "subject_id": "sub-a"}]
    fake_db.tables["am_faculty_assignments"] = [
        {"section_id": "s-uuid", "subject_id": "sub-a", "status": "active"}]
    monkeypatch.setattr(access.st, "session_state", {"admin_data": {"id": 1}})


def test_reports_draft_pairs_missing_from_master(fake_db):
    report = sync.build_report(20)
    assert report["draft_pairs"] == 2
    assert report["not_in_master"] == [("3D", "BCS602")]
    assert report["no_active_assignment"] == [("3D", "BCS602")]


def test_reports_unknown_faculty_codes(fake_db):
    assert sync.build_report(20)["unknown_faculty"] == ["XX"]


def test_other_versions_are_not_compared(fake_db):
    report = sync.build_report(20)
    assert all(k[1] != "OTHER" for k in report["not_in_master"])


def test_sync_check_writes_nothing(fake_db):
    sync.build_report(20)
    assert fake_db.calls, "the check should have read something"
    assert all(op == "select" for _, op in fake_db.calls)


def test_requires_admin(fake_db, monkeypatch):
    monkeypatch.setattr(access.st, "session_state", {})
    with pytest.raises(PermissionError):
        sync.build_report(20)
