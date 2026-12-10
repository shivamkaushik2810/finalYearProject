import pytest
from src.services import subject_request_service as _svc


@pytest.fixture(autouse=True)
def _am_setup(monkeypatch):
    # The request workflow is under test here, not the Academic Master lookup.
    monkeypatch.setattr(_svc, "registration_choices",
                        lambda course, year: (["CSE"], ["1", "2", "3", "4"], ["A", "B"]))


import pytest

from src.services import subject_request_service as svc
from src.services.subject_request_service import RequestError

TEACHER = "76a9b99b-1e36-4084-aa58-8bdc43980f5a"


@pytest.fixture
def db(fake_db):
    fake_db.tables["subjects"] = []
    fake_db.tables["subject_requests"] = []
    return fake_db


def _submit(**over):
    args = dict(teacher_id=TEACHER, subject_code="cs101", subject_name="Intro CS",
                course_name="B.Tech", year="2", section="A")
    args.update(over)
    return svc.submit_request(**args)


def test_request_is_pending_and_code_is_uppercased(db):
    row = _submit()
    assert row["status"] == "pending"
    assert row["subject_code"] == "CS101"
    assert row["requested_by"] == TEACHER


def test_request_never_writes_to_subjects(db):
    _submit()
    assert db.tables["subjects"] == []


def test_live_subject_with_same_code_is_refused(db):
    db.tables["subjects"] = [{"subject_id": 1, "subject_code": "CS101",
                              "course": "B.Tech", "year": "2", "section": "A"}]
    with pytest.raises(RequestError, match="already exists"):
        _submit()


def test_second_pending_request_for_same_class_is_refused(db):
    _submit()
    with pytest.raises(RequestError, match="waiting for admin approval"):
        _submit()


def test_same_code_in_another_section_is_allowed(db):
    _submit()
    assert _submit(section="B")["status"] == "pending"


@pytest.mark.parametrize("over, message", [
    ({"teacher_id": ""}, "logged in"),
    ({"subject_code": "  "}, "Subject code is required"),
    ({"year": "5"}, "not set up"),
    ({"section": ""}, "Section is required"),
])
def test_invalid_input_is_refused_and_nothing_is_saved(db, over, message):
    with pytest.raises(RequestError, match=message):
        _submit(**over)
    assert db.tables["subject_requests"] == []