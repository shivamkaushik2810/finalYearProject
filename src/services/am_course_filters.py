"""Course, year and section choices for admin filters, read only from Academic Master.
Names are compared without case, so 'B.Tech' and 'B.tech' are the same course."""
import streamlit as st

from src.database.config import supabase


def norm(value):
    return (value or "").strip().lower()


@st.cache_data(ttl=60, show_spinner=False)
def _load():
    courses = (supabase.table("am_courses").select("id,course_name")
               .eq("is_active", True).execute().data or [])
    years = (supabase.table("am_academic_years").select("id,course_id,year_number")
             .eq("is_active", True).execute().data or [])
    sections = (supabase.table("am_sections").select("section_code,course_id,academic_year_id")
                .eq("is_active", True).execute().data or [])
    return courses, years, sections


def _course_ids(course_name):
    """Ids of active courses with this name. 'All courses' returns None, meaning no course filter."""
    if course_name in (None, "", "All courses"):
        return None
    courses, _, _ = _load()
    return {c["id"] for c in courses if norm(c["course_name"]) == norm(course_name)}


def course_options():
    courses, _, _ = _load()
    return sorted({c["course_name"].strip() for c in courses if (c.get("course_name") or "").strip()})


def year_options(course_name):
    """Year numbers as text, for the chosen course only."""
    ids = _course_ids(course_name)
    _, years, _ = _load()
    nums = {str(y["year_number"]) for y in years if ids is None or y["course_id"] in ids}
    return sorted(nums, key=lambda y: int(y) if y.isdigit() else 0)


def section_options(course_name, year_number):
    """Section codes for the chosen course and year. Only sections that really exist."""
    ids = _course_ids(course_name)
    _, years, sections = _load()
    year_ids = {y["id"] for y in years
                if str(y["year_number"]) == str(year_number) and (ids is None or y["course_id"] in ids)} \
        if year_number not in (None, "", "All years") else None
    codes = {s["section_code"] for s in sections
             if (ids is None or s["course_id"] in ids)
             and (year_ids is None or s["academic_year_id"] in year_ids)}
    return sorted(codes)


def matches(course_name, course_text):
    """True if a student's or subject's course text is the selected course."""
    return course_name in (None, "", "All courses") or norm(course_text) == norm(course_name)