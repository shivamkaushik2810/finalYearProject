from types import SimpleNamespace as NS

from src.components.timetable_paper import cell_lines, kind_key, paper_timetable_html
from src.services.timetable_validator import DAYS


def entry(**kw):
    base = dict(section_code="3D", weekday=DAYS[0], period_no=1, block_len=1, kind="Theory",
                subject_code="CN", subject_name="Networks", faculty_code="RM", room="BCS 603")
    base.update(kw)
    return NS(**base)


def test_kind_mapping():
    assert kind_key("Theory") == "theory"
    assert kind_key("Lab") == "lab"
    assert kind_key("Training") == "training"
    assert kind_key("Activity") == "activity"
    assert kind_key("PT") == "pt"
    assert kind_key(None) == "theory"


def test_theory_shows_code_room_teacher():
    label, second, teacher, key = cell_lines(entry())
    assert (label, second, teacher, key) == ("TH", "CN (BCS 603)", "RM", "theory")


def test_training_shows_subject_name():
    label, second, _, key = cell_lines(entry(kind="Training", subject_name="Full Stack Java"))
    assert (label, second, key) == ("Training", "Full Stack Java", "training")


def test_lunch_once_with_full_rowspan():
    out = paper_timetable_html([], "3D")
    assert out.count(f'rowspan="{len(DAYS)}"') == 1


def test_block_spans_its_periods():
    out = paper_timetable_html([entry(kind="Training", period_no=4, block_len=2)], "3D")
    assert 'colspan="2"' in out


def test_block_never_crosses_lunch():
    out = paper_timetable_html([entry(period_no=5, block_len=3)], "3D")
    assert 'colspan="3"' not in out and 'colspan="4"' not in out


def test_other_sections_are_ignored():
    out = paper_timetable_html([entry(section_code="3C", subject_code="ZZZ")], "3D")
    assert "ZZZ" not in out


def test_user_text_is_escaped():
    out = paper_timetable_html([entry(subject_code="<script>x</script>")], "3D")
    assert "<script>" not in out and "&lt;script&gt;" in out
