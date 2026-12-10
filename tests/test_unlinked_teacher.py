from src.services import faculty_availability_rules as r


def test_unlinked_teacher_has_no_free_periods():
    assert r.free_periods(None, 1, None, [], [], []) == []


def test_unlinked_teacher_is_not_eligible():
    reasons = r.eligibility_reasons(
        code=None, subject_code="BCS 603", weekday=1, period=3, on_date=None,
        entries=[], quals={"BCS 603": {"level": "primary", "is_active": True}},
        rules=[], absences=[], limits={"max_daily": 6, "max_weekly": 24},
        teacher_status="approved")
    assert reasons
    assert any("no timetable code is linked" in m for m in reasons)
