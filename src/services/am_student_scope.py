"""Student analytics scope taken from Academic Master (sessions, sections, courses, years).
Read-only. Sections are grouped by session; students are placed by section_id.
Years are matched by year_number, and year_name is used only for display."""
import streamlit as st

from src.database.config import supabase

PAGE = 1000
ALL_COURSES = "All courses"


def _all(build):
    out, start = [], 0
    while True:
        rows = build().range(start, start + PAGE - 1).execute().data or []
        out.extend(rows)
        if len(rows) < PAGE:
            return out
        start += PAGE


def _course_label(row):
    return str(row.get("course_name") or row.get("name") or row.get("code") or "Course")


def _year_number(row):
    try:
        return int(row.get("year_number"))
    except (TypeError, ValueError):
        return None


@st.cache_data(ttl=120, show_spinner=False)
def load_scope():
    """Sessions, sections (with their students), courses and years from Academic Master.
    Cached for 2 minutes."""
    sessions = _all(lambda: supabase.table("am_sessions")
                    .select("id, session_code, is_current, start_date")
                    .order("start_date", desc=True))
    sec_rows = _all(lambda: supabase.table("am_sections")
                    .select("id, section_code, academic_session_id"))
    course_rows = _all(lambda: supabase.table("am_courses").select("*"))
    course_by_id = {c["id"]: _course_label(c) for c in course_rows}
    year_rows = _all(lambda: supabase.table("am_academic_years")
                     .select("id, course_id, year_number, year_name, is_active")
                     .order("year_number"))
    year_by_id = {y["id"]: y for y in year_rows}
    students = _all(lambda: supabase.table("students")
                    .select("student_id, name, roll_no, section_id, course_id, year_id")
                    .not_.is_("section_id", "null")
                    .order("student_id"))

    sections = {}
    for s in sec_rows:
        sections[s["id"]] = {
            "id": s["id"],
            "code": s.get("section_code") or "?",
            "session_id": s.get("academic_session_id"),
            "students": [],
            "courses": set(),
            "years": set(),
            "year_numbers": set(),
        }

    for stu in students:
        sec = sections.get(stu.get("section_id"))
        if sec is None:
            continue
        course = course_by_id.get(stu.get("course_id"), "")
        ay = year_by_id.get(stu.get("year_id"), {})
        year_no = _year_number(ay) if ay else None
        year_label = (ay.get("year_name") or f"Year {year_no}") if ay else ""
        sec["students"].append({
            "student_id": stu["student_id"],
            "name": stu.get("name") or "",
            "roll_no": stu.get("roll_no") or "",
            "course": course,
            "year": year_label,
            "year_number": year_no,
            "section": sec["code"],
        })
        if course:
            sec["courses"].add(course)
        if year_no is not None:
            sec["year_numbers"].add(year_no)
        if year_label:
            sec["years"].add(year_label)

    for sess in sessions:
        sess["student_count"] = sum(
            len(sec["students"]) for sec in sections.values()
            if sec["session_id"] == sess["id"]
        )

    course_names = {c["course_name"] for c in course_rows if c.get("is_active", True)}

    years_by_course = {}
    for y in year_rows:
        if not y.get("is_active", True):
            continue
        name = course_by_id.get(y["course_id"])
        year_no = _year_number(y)
        if not name or year_no is None:
            continue
        label = y.get("year_name") or f"Year {year_no}"
        years_by_course.setdefault(name, []).append((year_no, label))

    return {"sessions": sessions, "sections": list(sections.values()),
            "course_names": course_names, "years_by_course": years_by_course}


def sections_for(scope, session_id):
    """Sections of one session that have at least one student, sorted by code."""
    out = [s for s in scope["sections"]
           if s["session_id"] == session_id and s["students"]]
    return sorted(out, key=lambda s: s["code"])


def all_courses(scope):
    """Every active course in Academic Master, whether or not it has students yet."""
    return sorted(scope["course_names"])


def year_options(scope, course):
    """{display label: year_number} for one course, or for all courses."""
    pairs = set()
    if course == ALL_COURSES:
        for lst in scope["years_by_course"].values():
            pairs.update(lst)
    else:
        pairs.update(scope["years_by_course"].get(course, []))
    out = {}
    for num, label in sorted(pairs):
        out.setdefault(label, num)
    return out


def filter_sections(sections, course, year_number):
    """year_number is None for 'All years'."""
    out = []
    for s in sections:
        if course != ALL_COURSES and course not in s["courses"]:
            continue
        if year_number is not None and year_number not in s["year_numbers"]:
            continue
        out.append(s)
    return out


def section_label(s):
    courses = ", ".join(sorted(s["courses"])) or "no course"
    years = ", ".join(sorted(s["years"])) or "no year"
    return f"Section {s['code']} · {courses} · {years} · {len(s['students'])} students"