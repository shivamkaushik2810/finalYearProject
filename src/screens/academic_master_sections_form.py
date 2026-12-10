"""Sections: add one section, set up a whole course, and see the structure."""
import streamlit as st

from src.services import am_courses_service as courses
from src.services import am_sections_setup as setup
from src.services.am_courses_service import ValidationError

DEFAULT_LETTERS = "A, B, C, D"


def _branch_label(b):
    return f"{b['branch_code']} · {b['branch_name']}"


def _session_label(s):
    return s["session_code"] + ("  (current)" if s.get("is_current") else "")


def _year_label(y):
    return f"Year {y['year_number']} · {y['year_name']}"


def _current_index(rows):
    return next((i for i, r in enumerate(rows) if r.get("is_current")), 0)


def _pick(label, rows, label_fn, key, index=0):
    ids = [r["id"] for r in rows]
    names = {r["id"]: label_fn(r) for r in rows}
    chosen = st.selectbox(label, ids, index=min(index, len(ids) - 1),
                          format_func=lambda i: names[i], key=key)
    return next(r for r in rows if r["id"] == chosen)


def _sessions():
    return [s for s in setup.list_sessions() if s.get("is_active")]


def _course_select(key):
    active = courses.list_courses(active_only=True)
    if not active:
        st.info("Add an active course in Courses first.")
        return None
    return _pick("Course", active,
                 lambda c: f"{c['course_code']} · {c['course_name']} ({c['duration_years']} years)",
                 key)


def _single_tab():
    course = _course_select("one")
    if course is None:
        return
    cid = course["id"]
    branches = setup.list_branches(cid)
    years = setup.list_years(cid)
    sessions = _sessions()
    if not branches:
        st.warning("This course has no active branch. Add one in Branches (for example GEN) first.")
        return
    if not years:
        st.warning("This course has no academic years yet. Use 'Set up a whole course' to create them.")
        return
    if not sessions:
        st.warning("No active academic session exists yet.")
        return

    with st.form(f"sec_one_{cid}"):
        c1, c2 = st.columns(2)
        branch = _pick("Branch", branches, _branch_label, f"sec_one_b_{cid}")
        year = _pick("Year", years, _year_label, f"sec_one_y_{cid}")
        c3, c4 = st.columns(2)
        session = _pick("Academic session", sessions, _session_label, f"sec_one_s_{cid}",
                        _current_index(sessions))
        code = c4.text_input("Section code", placeholder="e.g. A, 2A, C1", key=f"sec_one_c_{cid}")
        c5, c6, c7 = st.columns(3)
        name = c5.text_input("Section name (optional)", placeholder="Defaults to Section <code>",
                             key=f"sec_one_n_{cid}")
        sem = c6.number_input("Semester", min_value=1, max_value=12, value=1,
                              help="Year 1 = semesters 1-2, Year 2 = 3-4, Year 3 = 5-6, Year 4 = 7-8.",
                              key=f"sec_one_m_{cid}")
        cap = c7.number_input("Capacity (0 = no limit)", min_value=0, value=0, key=f"sec_one_k_{cid}")
        if st.form_submit_button("Add section", type="primary"):
            try:
                stored = setup.create_section({
                    "course_id": cid, "branch_id": branch["id"], "session_id": session["id"],
                    "academic_year_id": year["id"], "section_code": code, "section_name": name,
                    "semester_number": sem, "capacity": cap})
            except ValidationError as exc:
                st.error(str(exc))
            else:
                st.success(f"Section {stored.get('section_code')} added.")


def _bulk_tab():
    course = _course_select("all")
    if course is None:
        return
    cid = course["id"]
    duration = int(course.get("duration_years") or 0)
    branches = setup.list_branches(cid)
    sessions = _sessions()
    if duration < 1:
        st.warning("This course has no duration set. Edit it in Courses first.")
        return
    if not branches:
        st.warning("This course has no active branch. Add one in Branches (for example GEN) first.")
        return
    if not sessions:
        st.warning("No active academic session exists yet.")
        return

    st.caption(f"{course['course_name']} has {duration} year(s). Enter the section letters for each year. "
               "Years that do not exist yet are created automatically.")
    with st.form(f"sec_all_{cid}"):
        c1, c2 = st.columns(2)
        branch = _pick("Branch", branches, _branch_label, f"sec_all_b_{cid}")
        session = _pick("Academic session", sessions, _session_label, f"sec_all_s_{cid}",
                        _current_index(sessions))
        prefix = st.checkbox("Start each code with the year number (2A, 2B …)", value=True,
                             key=f"sec_all_p_{cid}")
        plan = []
        for yn in range(1, duration + 1):
            year_name = setup.YEAR_NAMES.get(yn, f"Year {yn}")
            st.markdown(f"**Year {yn} · {year_name}**")
            c3, c4 = st.columns([3, 1])
            letters = c3.text_input("Section letters", value=DEFAULT_LETTERS,
                                    key=f"sec_all_l_{cid}_{yn}")
            sem = c4.number_input("Semester", min_value=1, max_value=12, value=min(2 * yn - 1, 12),
                                  key=f"sec_all_m_{cid}_{yn}")
            plan.append({"year_number": yn, "semester_number": sem,
                         "letters": letters, "use_year_prefix": prefix})
        if st.form_submit_button("Create all sections", type="primary"):
            try:
                count = setup.create_course_sections(cid, branch["id"], session["id"], plan)
            except ValidationError as exc:
                st.error(str(exc))
            else:
                st.success(f"Created {count} section(s) for {course['course_code']}.")


def _structure_tab():
    rows = setup.structure()
    if not rows:
        st.info("No sections yet. Add one, or set up a whole course.")
        return
    c1, c2, c3 = st.columns(3)
    c1.metric("Courses", len({r["Course"] for r in rows}))
    c2.metric("Years with sections", len({(r["Course"], r["Year"]) for r in rows}))
    c3.metric("Sections", sum(r["Sections"] for r in rows))
    st.dataframe(rows, hide_index=True, width="stretch")


def _run(action, done):
    try:
        action()
    except ValidationError as exc:
        st.error(str(exc))
        return False
    st.toast(done)
    return True


def _delete_box(prefix, key, action, done):
    with st.expander("Delete permanently"):
        st.caption("Allowed only when nothing uses this record. Otherwise deactivate it instead.")
        ok = st.checkbox("I understand this cannot be undone", key=f"mg_{prefix}_ok_{key}")
        if st.button("Delete", type="primary", disabled=not ok, key=f"mg_{prefix}_del_{key}"):
            if _run(action, done):
                st.rerun()


def _toggle_buttons(prefix, key, is_active, on_toggle, on_label, off_label):
    if is_active:
        if st.button(off_label, key=f"mg_{prefix}_off_{key}"):
            if _run(lambda: on_toggle(False), off_label + " done."):
                st.rerun()
    else:
        if st.button(on_label, key=f"mg_{prefix}_on_{key}", type="primary"):
            if _run(lambda: on_toggle(True), on_label + " done."):
                st.rerun()


def _manage_sections():
    rows = setup.list_sections_detailed()
    if not rows:
        st.info("No sections yet. Add one in the first tab.")
        return
    names = {r["id"]: r["_label"] + ("" if r.get("is_active") else "  (inactive)") for r in rows}
    sid = st.selectbox("Section", [r["id"] for r in rows], format_func=lambda i: names[i],
                       key="mg_sec_pick")
    s = next(r for r in rows if r["id"] == sid)
    with st.form(f"mg_sec_form_{sid}"):
        name = st.text_input("Section name", value=s.get("section_name") or "", key=f"mg_sec_n_{sid}")
        c1, c2 = st.columns(2)
        sem = c1.number_input("Semester", min_value=1, max_value=12,
                              value=int(s["semester_number"]), key=f"mg_sec_m_{sid}")
        cap = c2.number_input("Capacity (0 = no limit)", min_value=0,
                              value=int(s.get("capacity") or 0), key=f"mg_sec_k_{sid}")
        if st.form_submit_button("Save changes", type="primary"):
            if _run(lambda: setup.update_section(sid, {"section_name": name,
                                                       "semester_number": sem, "capacity": cap}),
                    "Section saved."):
                st.rerun()
    st.caption(f"The code {s['section_code']} cannot be changed, because timetables and assignments use it.")
    _toggle_buttons("sec", sid, s.get("is_active"),
                    lambda on: setup.set_section_active(sid, on),
                    "Reactivate section", "Deactivate section")
    _delete_box("sec", sid, lambda: setup.delete_section(sid), "Section deleted.")


def _manage_years():
    rows = setup.list_all_years()
    if not rows:
        st.info("No academic years yet.")
        return
    names = {r["id"]: r["_label"] + ("" if r.get("is_active") else "  (inactive)") for r in rows}
    yid = st.selectbox("Academic year", [r["id"] for r in rows], format_func=lambda i: names[i],
                       key="mg_year_pick")
    y = next(r for r in rows if r["id"] == yid)
    with st.form(f"mg_year_form_{yid}"):
        name = st.text_input("Year name", value=y.get("year_name") or "", key=f"mg_year_n_{yid}")
        if st.form_submit_button("Save changes", type="primary"):
            if _run(lambda: setup.year_update(yid, {"year_name": name}), "Year saved."):
                st.rerun()
    st.caption(f"Year {y['year_number']} is fixed, because sections use it.")
    _toggle_buttons("year", yid, y.get("is_active"),
                    lambda on: setup.year_set_active(yid, on),
                    "Reactivate year", "Deactivate year")
    _delete_box("year", yid, lambda: setup.year_delete(yid), "Year deleted.")


def _manage_courses():
    rows = setup.list_all_courses()
    if not rows:
        st.info("No courses yet.")
        return
    names = {r["id"]: r["_label"] + ("" if r.get("is_active") else "  (inactive)") for r in rows}
    cid = st.selectbox("Course", [r["id"] for r in rows], format_func=lambda i: names[i],
                       key="mg_course_pick")
    c = next(r for r in rows if r["id"] == cid)
    with st.form(f"mg_course_form_{cid}"):
        name = st.text_input("Course name", value=c.get("course_name") or "", key=f"mg_course_n_{cid}")
        dur = st.number_input("Duration (years)", min_value=1, max_value=6,
                              value=int(c.get("duration_years") or 1), key=f"mg_course_d_{cid}")
        if st.form_submit_button("Save changes", type="primary"):
            if _run(lambda: setup.course_update(cid, {"course_name": name, "duration_years": dur}),
                    "Course saved."):
                st.rerun()
    st.caption(f"The code {c['course_code']} cannot be changed.")
    _toggle_buttons("course", cid, c.get("is_active"),
                    lambda on: setup.course_set_active(cid, on),
                    "Reactivate course", "Deactivate course")
    _delete_box("course", cid, lambda: setup.course_delete(cid), "Course deleted.")


def _manage_panel():
    kind = st.radio("What do you want to manage?", ["Sections", "Years", "Courses"],
                    horizontal=True, key="mg_kind")
    if kind == "Sections":
        _manage_sections()
    elif kind == "Years":
        _manage_years()
    else:
        _manage_courses()


def show_section_forms():
    try:
        tab_one, tab_all, tab_manage, tab_view = st.tabs(
            ["Add one section", "Set up a whole course", "Edit or delete", "Structure"])
        with tab_one:
            _single_tab()
        with tab_all:
            _bulk_tab()
        with tab_manage:
            _manage_panel()
        with tab_view:
            _structure_tab()
    except PermissionError:
        st.error("Administrator access required.")