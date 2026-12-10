"""Gap-filling unit tests. Run: pytest -q tests/test_gap_units.py"""
import pytest

from src.services import attendance_stats as S
from src.services.email_rules import canonical_email, emails_conflict
from src.pipelines.grading import grade_for, grade_points
from src.services.face_embeddings import add_face_angle


def test_classes_needed_target_100_is_zero():
    assert S.classes_needed(5, 10, target=100) == 0


def test_classes_needed_no_classes_is_zero():
    assert S.classes_needed(0, 0) == 0


def test_canonical_gmail_dots_and_plus_tags():
    assert canonical_email("a.b+x@gmail.com") == canonical_email("ab@gmail.com")


def test_googlemail_maps_to_gmail():
    assert canonical_email("ab@googlemail.com") == "ab@gmail.com"


def test_emails_conflict_requires_both():
    assert emails_conflict("", "x@y.com") is False
    assert emails_conflict("a.b@gmail.com", "ab@gmail.com") is True


def test_grade_for_invalid_is_dash():
    assert grade_for("abc") == "-"
    assert grade_for(None) == "-"


def test_grade_points_invalid_is_zero():
    assert grade_points(None) == 0
    assert grade_points("x") == 0


class _Q:
    def __init__(self, db, name):
        self.db, self.name = db, name

    def select(self, *a, **k):
        return self

    def eq(self, *a):
        return self

    def execute(self):
        return type("R", (), {"data": self.db.tables.get(self.name, [])})()


@pytest.mark.parametrize("vec_len", [127, 129, 0])
def test_face_angle_rejects_wrong_dimension(fake_db, vec_len):
    fake_db.tables["students"] = [{"student_id": 1, "face_embedding": [0.0] * 128}]
    ok, msg, row = add_face_angle(1, [0.0] * vec_len)
    assert ok is False and "Invalid face embedding" in msg