"""Course, year and section choices for registration and subject forms, read from Academic Master.
Results are cached for 60 seconds so dialog reruns do not repeat the same database calls."""
import streamlit as st

from src.database.config import supabase


def _rows(table, cols, **eq):
    q = supabase.table(table).select(cols)
    for k, v in eq.items():
        q = q.eq(k, v)
    return q.execute().data or []


@st.cache_data(ttl=60, show_spinner=False)
def current_session_id():
    rows = _rows("am_sessions", "id", is_current=True)
    return rows[0]["id"] if rows else None


@st.cache_data(ttl=60, show_spinner=False)
def _courses():
    return _rows("am_courses", "id,course_name", is_active=True)


def _find_course(course_name):
    wanted = (course_name or "").strip().lower()
    return next((r for r in _courses()
                 if (r["course_name"] or "").strip().lower() == wanted), None)


@st.cache_data(ttl=60, show_spinner=False)
def _years(course_id):
    return _rows("am_academic_years", "id,year_number", course_id=course_id, is_active=True)


@st.cache_data(ttl=60, show_spinner=False)
def _sections(course_id, year_id, session_id):
    return _rows("am_sections", "id,section_code", course_id=course_id,
                 academic_year_id=year_id, academic_session_id=session_id, is_active=True)

def registration_choices(course_name, year_number):
    """Returns (course names, year numbers, section codes) for the chosen course and year."""
    courses = sorted({c["course_name"] for c in _courses()})
    course = _find_course(course_name)
    if not course:
        return courses, [], []

    years = _years(course["id"])
    year_map = {str(y["year_number"]): y["id"] for y in years}
    year_list = sorted(year_map, key=int)
    session = current_session_id()
    if str(year_number) not in year_map or session is None:
        return courses, year_list, []

    secs = _sections(course["id"], year_map[str(year_number)], session)
    return courses, year_list, sorted({s["section_code"] for s in secs})


def resolve_section_id(course_name, year_number, section_code):
    """The am_sections id for this course, year and section, or None. Not cached: it runs once on save."""
    course = _find_course(course_name)
    session = current_session_id()
    if not course or session is None:
        return None
    years = _rows("am_academic_years", "id,year_number", course_id=course["id"], is_active=True)
    year_id = next((y["id"] for y in years if str(y["year_number"]) == str(year_number)), None)
    if year_id is None:
        return None
    secs = _rows("am_sections", "id,section_code", course_id=course["id"],
                 academic_year_id=year_id, academic_session_id=session, is_active=True)
    wanted = (section_code or "").strip().upper()
    hit = next((s for s in secs if (s["section_code"] or "").strip().upper() == wanted), None)
    return hit["id"] if hit else None

def resolve_course_year_ids(course_name, year_number):
    """(course_id, year_id) for the course and year, or (None, None)."""
    course = _find_course(course_name)
    if not course:
        return None, None
    years = _rows("am_academic_years", "id,year_number", course_id=course["id"], is_active=True)
    year_id = next((y["id"] for y in years if str(y["year_number"]) == str(year_number)), None)
    return course["id"], year_id