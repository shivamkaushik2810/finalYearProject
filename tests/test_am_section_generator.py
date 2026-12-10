import pytest

from src.services import am_section_generator as gen
from src.services.am_courses_service import ValidationError


def test_default_btech_plan_totals():
    items = gen.expand(gen.template_for("B.tech"))
    assert sum(len(i["codes"]) for i in items) == 26
    assert items[0]["codes"] == ["C1", "C2", "C3", "C4"]
    assert items[1]["codes"] == ["P1", "P2", "P3", "P4"]
    assert items[2]["codes"][:2] == ["2A", "2B"]
    assert items[4]["semester_number"] == 7


def test_prefix_off_keeps_full_codes():
    items = gen.expand([{"year_number": 1, "semester_number": 1,
                         "letters": "C1, C2", "use_year_prefix": False}])
    assert items[0]["codes"] == ["C1", "C2"]


def test_repeated_code_rejected():
    with pytest.raises(ValidationError):
        gen.expand([{"year_number": 2, "semester_number": 3,
                     "letters": "A, A", "use_year_prefix": True}])


def test_blank_letters_skipped():
    assert gen.expand([{"year_number": 2, "semester_number": 3,
                        "letters": "   ", "use_year_prefix": True}]) == []


def test_semester_out_of_range_rejected():
    with pytest.raises(ValidationError):
        gen.expand([{"year_number": 2, "semester_number": 13,
                     "letters": "A", "use_year_prefix": True}])


def test_classify_create_vs_exists():
    assert gen.classify(["2A", "2B"], {"2A"}) == [("2A", "Already exists"), ("2B", "Create")]


def test_classify_is_case_insensitive():
    assert gen.classify(["2A"], {"2a"}) == [("2A", "Already exists")]


def test_unknown_course_starts_blank():
    assert gen.expand(gen.template_for("MBA")) == []


def test_save_plan_contains_only_create_rows():
    rows = [
        {"year_number": 2, "semester_number": 3, "section_code": "2A", "status": "Already exists"},
        {"year_number": 2, "semester_number": 3, "section_code": "2B", "status": "Create"},
        {"year_number": 2, "semester_number": 3, "section_code": "2C", "status": "Create"},
    ]
    plan = gen.to_create_plan(rows)
    assert plan == [{"year_number": 2, "semester_number": 3,
                     "letters": "2B, 2C", "use_year_prefix": False}]


def test_save_plan_empty_when_everything_exists():
    rows = [{"year_number": 1, "semester_number": 1, "section_code": "C1", "status": "Already exists"}]
    assert gen.to_create_plan(rows) == []


def test_to_create_groups_by_course_and_branch():
    rows = [
        {"course_id": "c1", "branch_id": "b1", "year_number": 1, "semester_number": 1,
         "section_code": "C1", "status": "Create"},
        {"course_id": "c1", "branch_id": "b1", "year_number": 1, "semester_number": 1,
         "section_code": "C2", "status": "Already exists"},
        {"course_id": "c2", "branch_id": "b2", "year_number": 2, "semester_number": 3,
         "section_code": "2A", "status": "Create"},
    ]
    groups = gen.to_create_groups(rows)
    assert set(groups) == {("c1", "b1"), ("c2", "b2")}
    assert [r["section_code"] for r in groups[("c1", "b1")]] == ["C1"]