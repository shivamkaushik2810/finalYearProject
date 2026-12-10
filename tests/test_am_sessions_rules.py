from datetime import date

import pytest

from src.services import am_sessions_service as s
from src.services.am_courses_service import ValidationError


@pytest.mark.parametrize("code", ["2027-28", "2026-27"])
def test_valid_codes(code):
    assert s.validate_session_code(code) == code


@pytest.mark.parametrize("code", ["2027-27", "2027-2028", "27-28", "", None])
def test_invalid_codes(code):
    with pytest.raises(ValidationError):
        s.validate_session_code(code)


def test_end_must_be_after_start():
    with pytest.raises(ValidationError):
        s.validate_dates(date(2027, 7, 1), date(2027, 7, 1))
    with pytest.raises(ValidationError):
        s.validate_dates(None, date(2028, 6, 30))


def test_adjacent_sessions_do_not_overlap():
    others = [{"session_code": "2026-27", "start": date(2026, 7, 1), "end": date(2027, 6, 30)}]
    assert s.find_overlap(date(2027, 7, 1), date(2028, 6, 30), others) is None


def test_touching_on_same_day_overlaps():
    others = [{"session_code": "2026-27", "start": date(2026, 7, 1), "end": date(2027, 6, 30)}]
    assert s.find_overlap(date(2027, 6, 30), date(2028, 6, 30), others)["session_code"] == "2026-27"


def test_rows_with_missing_dates_are_ignored():
    others = [{"session_code": "X", "start": None, "end": None}]
    assert s.find_overlap(date(2027, 1, 1), date(2027, 2, 1), others) is None


def test_status_labels():
    today = date(2027, 12, 7)
    assert s.session_status(True, date(2027, 7, 1), date(2028, 6, 30), today) == "Current"
    assert s.session_status(False, date(2028, 7, 1), date(2029, 6, 30), today) == "Upcoming"
    assert s.session_status(False, date(2025, 7, 1), date(2026, 6, 30), today) == "Completed"
    assert s.session_status(False, date(2027, 7, 1), date(2028, 6, 30), today) == "In period (not current)"