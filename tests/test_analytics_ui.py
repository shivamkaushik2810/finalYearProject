import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from seed_data import seed


def _app():
    from src.components.student_analytics_ui import student_analytics_tab
    student_analytics_tab()


def _at():
    return AppTest.from_function(_app, default_timeout=60)


def seed_academic_master(fake_db):
    """Academic Master rows that the analytics screen reads (sessions, sections, courses, years).
    Students 1 and 2 are in section A, student 3 in section B, student 4 has no section."""
    fake_db.tables["am_sessions"] = [
        {"id": "sess-1", "session_code": "2026-27", "is_current": True, "start_date": "2026-07-01"}]
    fake_db.tables["am_sections"] = [
        {"id": "sec-A", "section_code": "A", "academic_session_id": "sess-1"},
        {"id": "sec-B", "section_code": "B", "academic_session_id": "sess-1"}]
    fake_db.tables["am_courses"] = [
        {"id": "c-btech", "course_code": "BTECH", "course_name": "B.Tech", "is_active": True}]
    fake_db.tables["am_academic_years"] = [
        {"id": "y3", "course_id": "c-btech", "year_number": 3, "year_name": "Third Year", "is_active": True}]
    place = {1: "sec-A", 2: "sec-A", 3: "sec-B"}
    for stu in fake_db.tables["students"]:
        if stu["student_id"] in place:
            stu["section_id"] = place[stu["student_id"]]
            stu["course_id"] = "c-btech"
            stu["year_id"] = "y3"


@pytest.fixture(autouse=True)
def _clean():
    st.cache_data.clear()
    yield
    st.cache_data.clear()


@pytest.fixture
def admin_app(fake_db):
    st.cache_data.clear()
    st.cache_resource.clear()
    seed(fake_db)
    seed_academic_master(fake_db)
    at = _at()
    at.session_state["admin_data"] = {"id": 1, "name": "Admin", "username": "admin"}
    return at


def test_requires_admin(fake_db):
    at = _at().run()
    assert [e.value for e in at.error] == ["Administrator access required."]


def test_empty_database_shows_message(fake_db):
    at = _at()
    at.session_state["admin_data"] = {"id": 1}
    at.run()
    assert not at.exception and "No academic sessions found" in at.info[0].value


def test_database_failure_is_reported_not_crashed(fake_db):
    seed(fake_db)
    fake_db.fail_tables.add("students")
    at = _at()
    at.session_state["admin_data"] = {"id": 1}
    at.run()
    assert not at.exception and any("Could not load Academic Master sessions" in e.value for e in at.error)


def test_selecting_section_and_student_shows_correct_kpis(admin_app):
    at = admin_app.run()
    assert not at.exception
    next(s for s in at.selectbox if s.label == "Section").select_index(0).run()
    _student(at).select_index(0).run()
    assert not at.exception
    values = {m.label: m.value for m in at.metric}
    assert values["Overall attendance"] == "75.0%"          # 15 of 20 classes


def test_changing_section_clears_the_student(admin_app):
    at = admin_app.run()
    next(s for s in at.selectbox if s.label == "Section").select_index(0).run()
    _student(at).select_index(0).run()
    next(s for s in at.selectbox if s.label == "Section").select_index(1).run()
    assert _student(at).value is None
    assert "Overall attendance" not in {m.label for m in at.metric}


def test_multiple_chart_types_render_together(admin_app):
    at = admin_app.run()
    next(s for s in at.selectbox if s.label == "Section").select_index(0).run()
    _student(at).select_index(0).run()
    at.multiselect(key="sa_charts_1").select("Pie").select("Stacked bar").run()
    assert not at.exception
    headings = [md.value for md in at.markdown]
    for kind in ("Bar", "Line", "Pie", "Stacked bar"):
        assert any(h.startswith(f"**{kind}:") for h in headings)


def _student(at):
    """Student selectbox; its key embeds the active filters, so find it by label."""
    return next(s for s in at.selectbox if s.label == "Student")
