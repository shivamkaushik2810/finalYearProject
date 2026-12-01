"""Gender analytics UI for the admin portal and the teacher portal. Aggregate only."""
import altair as alt
import pandas as pd
import streamlit as st

from src.services.gender_analytics import coverage, gender_breakdown, MIN_GROUP


def _page(table, select, order):
    from src.database.config import supabase
    out, start = [], 0
    while True:
        q = supabase.table(table).select(select)
        for col in order:
            q = q.order(col)
        rows = q.range(start, start + 999).execute().data or []
        out.extend(rows)
        if len(rows) < 1000:
            return out
        start += 1000


@st.cache_data(ttl=300, show_spinner="Loading gender analytics (cached for 5 minutes)...")
def _admin_data():
    students = _page("students", "student_id, gender, section, course, year", ["student_id"])
    pairs = _page("admin_pair_stats", "subject_id, student_id, total, present",
                  ["subject_id", "student_id"])
    return students, pairs


def _render(students, pairs):
    st.subheader("⚧ Gender analytics")
    st.caption(f"Aggregate figures only. Groups with fewer than {MIN_GROUP} students are hidden so no "
               "individual can be identified. Gender is optional; students can choose 'Prefer not to say'.")
    if not students:
        st.info("No students in this selection.")
        return

    cov = coverage(students)
    rows = gender_breakdown(students, pairs)
    shown = [r for r in rows if r["shown"]]

    c1, c2, c3 = st.columns(3)
    c1.metric("Students", cov["total"])
    c2.metric("Gender recorded", f"{cov['pct']}%")
    c3.metric(f"Groups hidden (under {MIN_GROUP})", len(rows) - len(shown))

    if not shown:
        st.info(f"No gender group has {MIN_GROUP} or more students yet, so nothing can be shown.")
        return

    table = pd.DataFrame([{
        "Group": r["label"],
        "Students": r["students"],
        "Attendance %": r["pct"] if r["pct"] is not None else "N/A",
        "Students below 75%": r["defaulters"],
    } for r in shown])
    st.dataframe(table, hide_index=True, width="stretch")

    df = pd.DataFrame(shown)
    left, right = st.columns(2)
    with left:
        st.caption("Students by group")
        st.altair_chart(alt.Chart(df).mark_bar().encode(
            x=alt.X("label:N", title=None),
            y=alt.Y("students:Q", title="Students"),
            color=alt.Color("label:N", legend=None),
            tooltip=["label:N", "students:Q"],
        ).properties(height=260), width="stretch")
    with right:
        st.caption("Attendance % by group")
        att = df.dropna(subset=["pct"])
        if att.empty:
            st.info("No attendance recorded yet.")
        else:
            st.altair_chart(alt.Chart(att).mark_bar().encode(
                x=alt.X("label:N", title=None),
                y=alt.Y("pct:Q", title="Attendance %", scale=alt.Scale(domain=[0, 100])),
                color=alt.Color("label:N", legend=None),
                tooltip=["label:N", "pct:Q"],
            ).properties(height=260), width="stretch")


def _college_filter(students):
    """Course, Year and Section filters. Options come from the college structure, plus anything in the data."""
    from src.services.college_structure import COURSES, YEARS, sections_for_year, norm
    data_courses = {str(s["course"]).strip() for s in students if s.get("course")}
    data_years = {str(s["year"]).strip() for s in students if s.get("year")}
    c1, c2, c3 = st.columns(3)
    course = c1.selectbox("Course", ["All courses"] + sorted(set(COURSES) | data_courses), key="gen_course")
    year = c2.selectbox("Study year", ["All years"] + sorted(set(YEARS) | data_years), key="gen_year")
    chosen_year = None if year == "All years" else year
    pool = students if chosen_year is None else [s for s in students if norm(s.get("year")) == norm(chosen_year)]
    base = sections_for_year(chosen_year)
    extras = sorted({str(s["section"]).strip() for s in pool if s.get("section")} - set(base))
    sec_opts = ["All sections"] + base + extras
    if st.session_state.get("gen_sec") not in sec_opts:
        st.session_state["gen_sec"] = "All sections"
    sec = c3.selectbox("Section", sec_opts, key="gen_sec")
    out = students
    if course != "All courses":
        out = [s for s in out if norm(s.get("course")) == norm(course)]
    if year != "All years":
        out = [s for s in out if norm(s.get("year")) == norm(year)]
    if sec != "All sections":
        out = [s for s in out if norm(s.get("section")) == norm(sec)]
    return out


def admin_gender_tab():
    top = st.columns([5, 1])
    top[0].caption("Data is cached for 5 minutes.")
    if top[1].button("Refresh", key="gen_refresh"):
        st.cache_data.clear()
        st.rerun()
    try:
        students, pairs = _admin_data()
    except Exception as e:
        print(f"Gender analytics load failed: {type(e).__name__}")
        st.error("Could not load gender data. If this is the first time, run sql/06_gender.sql "
                 "in Supabase, then press Refresh.")
        return
    students = _college_filter(students)
    ids = {str(s["student_id"]) for s in students}
    pairs = [p for p in pairs if str(p.get("student_id")) in ids]
    _render(students, pairs)


def subject_gender_tab(students, logs):
    """Teacher portal: one subject. Students and logs are already limited to that subject."""
    pairs = [{"student_id": l.get("student_id"), "total": 1,
              "present": 1 if l.get("is_present") else 0} for l in (logs or [])]
    _render(students or [], pairs)
