from src.services import faculty_codes as fc


def _rows(monkeypatch, rows):
    monkeypatch.setattr(fc, "active_faculty", lambda: rows)


def test_each_teacher_gets_their_own_code(monkeypatch):
    rows = [
        {"code": "HU", "name": "HU", "teacher_id": "t-1", "admin_id": None},
        {"code": "PS", "name": "PS", "teacher_id": "t-2", "admin_id": None},
    ]
    _rows(monkeypatch, rows)
    assert fc.code_for_teacher("t-1") == "HU"
    assert fc.code_for_teacher("t-2") == "PS"


def test_unlinked_teacher_gets_no_code(monkeypatch):
    _rows(monkeypatch, [{"code": "HU", "name": "HU", "teacher_id": "t-1", "admin_id": None}])
    assert fc.code_for_teacher("t-9") is None
    assert fc.code_for_teacher(None) is None


def test_timetable_only_faculty_has_no_teacher(monkeypatch):
    _rows(monkeypatch, [{"code": "VK", "name": "VK", "teacher_id": None, "admin_id": None}])
    assert fc.teacher_for_code("VK") is None


def test_blank_name_falls_back_to_code(monkeypatch):
    _rows(monkeypatch, [{"code": "SN", "name": "   ", "teacher_id": None, "admin_id": None}])
    assert fc.code_names() == {"SN": "SN"}
