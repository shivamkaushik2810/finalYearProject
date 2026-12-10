"""Integration-level checks using the in-memory fake database."""
from datetime import date, timedelta
from src.services import leave_service as ls
from src.database.attendance_status import eligible
from src.services.attendance_summary import summarize


def test_excused_status_and_cancelled_are_excluded_consistently():
    rows = [
        {"subject_id": 1, "timestamp": "2026-11-09T10:00:00", "is_present": True, "status": "present"},
        {"subject_id": 1, "timestamp": "2026-11-10T10:00:00", "is_present": False, "status": "absent"},
        {"subject_id": 1, "timestamp": "2026-11-11T10:00:00", "is_present": False, "status": "excused"},
        {"subject_id": 1, "timestamp": "2026-11-12T10:00:00", "is_present": False, "status": "cancelled"},
    ]
    assert summarize(rows)["pct"] == 50.0
    assert len(eligible(rows)) == 2


def test_leave_approval_excuses_only_in_range(fake_db):
    t = date.today()
    fake_db.tables["subjects"] = [{"subject_id": "10", "teacher_id": 7, "name": "M", "subject_code": "M1"}]
    fake_db.tables["subject_students"] = [{"student_id": "5", "subject_id": "10"}]
    fake_db.tables["leave_requests"] = [{
        "id": "L1", "student_id": "5", "subject_id": "10", "kind": "leave",
        "start_date": str(t + timedelta(days=2)), "end_date": str(t + timedelta(days=3)),
        "reason": "fever and rest", "status": "pending", "document_path": None}]
    fake_db.tables["attendance_logs"] = [
        {"student_id": "5", "subject_id": "10", "is_present": False,
         "timestamp": f"{t + timedelta(days=2)}T10:00:00"},
        {"student_id": "5", "subject_id": "10", "is_present": False,
         "timestamp": f"{t + timedelta(days=9)}T10:00:00"},
    ]
    assert ls.review_leave("L1", 7, True)[0] is True
    inside, outside = fake_db.tables["attendance_logs"]
    assert inside.get("is_excused") is True
    assert outside.get("is_excused") is not True