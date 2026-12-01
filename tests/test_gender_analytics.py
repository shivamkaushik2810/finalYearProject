from src.services.gender_analytics import (
    MIN_GROUP, coverage, gender_breakdown, normalise_gender,
)


def _students(gender, n, start=1):
    return [{"student_id": start + i, "gender": gender} for i in range(n)]


def test_normalise_gender_accepts_only_known_values():
    assert normalise_gender("Female") == "female"
    assert normalise_gender("  male ") == "male"
    assert normalise_gender("prefer not to say") == "prefer_not_to_say"
    assert normalise_gender("robot") is None
    assert normalise_gender(None) is None
    assert normalise_gender("") is None


def test_min_group_is_five():
    assert MIN_GROUP == 5


def test_weighted_attendance_and_defaulters():
    students = _students("female", 5)                       # ids 1..5
    pairs = [{"student_id": i, "total": 10, "present": 10} for i in range(1, 5)]
    pairs.append({"student_id": 5, "total": 10, "present": 0})
    r = gender_breakdown(students, pairs)[0]
    assert r["label"] == "Female"
    assert r["shown"] is True
    assert r["students"] == 5
    assert r["pct"] == 80.0                                  # 40 of 50 classes
    assert r["defaulters"] == 1


def test_small_group_is_hidden_completely():
    rows = gender_breakdown(_students("male", 4, start=10), [])
    r = rows[0]
    assert r["shown"] is False
    assert r["students"] is None and r["pct"] is None and r["defaulters"] is None


def test_missing_gender_goes_to_not_recorded():
    students = [{"student_id": 30 + i, "gender": None} for i in range(5)]
    r = gender_breakdown(students, [])[0]
    assert r["label"] == "Not recorded"
    assert r["shown"] is True


def test_several_subjects_per_student_are_summed():
    students = _students("female", 5)
    pairs = [{"student_id": 1, "total": 5, "present": 5},
             {"student_id": 1, "total": 5, "present": 0}]
    r = gender_breakdown(students, pairs)[0]
    assert r["pct"] == 50.0
    assert r["defaulters"] == 1


def test_present_is_capped_at_total():
    students = _students("female", 5)
    pairs = [{"student_id": 1, "total": 4, "present": 9}]
    r = gender_breakdown(students, pairs)[0]
    assert r["pct"] == 100.0
    assert r["defaulters"] == 0


def test_no_classes_gives_no_percentage_not_zero():
    r = gender_breakdown(_students("female", 5), [])[0]
    assert r["shown"] is True
    assert r["pct"] is None
    assert r["defaulters"] == 0


def test_duplicate_student_rows_counted_once():
    students = _students("female", 5) + _students("female", 1)
    r = gender_breakdown(students, [])[0]
    assert r["students"] == 5


def test_coverage_counts_recorded_values():
    students = [{"student_id": 1, "gender": "female"}, {"student_id": 2, "gender": None},
                {"student_id": 3, "gender": "x"}, {"student_id": 4, "gender": "male"}]
    c = coverage(students)
    assert c == {"total": 4, "recorded": 2, "pct": 50.0}


def test_empty_inputs():
    assert gender_breakdown([], []) == []
    assert coverage([]) == {"total": 0, "recorded": 0, "pct": 0.0}
