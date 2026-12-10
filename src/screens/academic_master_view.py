"""Academic Master, redesigned to match the Branch Management mockup.
Left menu, stat cards, search and filter, a table with icon actions (view, edit, delete),
and a right-hand drawer for add, view, edit and delete. Safety rules live in academic_master_crud."""



import os




import streamlit as st
from src.screens.academic_master_promotion import show_promotion_wizard

from src.analytics.access import require_admin
from src.screens.academic_master_sessions import show_sessions_panel
from src.components.subject_request_panel import show_subject_request_panel
from src.screens.academic_master_section_generator import show_section_generator

from src.screens import academic_master_crud as crud
from src.screens.academic_master_branches_form import show_branch_forms
from src.screens.academic_master_eligibility_form import show_eligibility_forms
from src.screens.academic_master_assignments_form import show_assignment_forms
from src.screens.academic_master_subjects_form import show_subject_forms
from src.screens.academic_master_teachers_form import show_teacher_forms
from src.services import am_assignments_service as assignments
from src.services import am_branches_service as branches
from src.services import am_courses_service as courses
from src.services import am_eligibility_service as eligibility
from src.services import am_years_service as years
from src.services import am_sections_service as sections
from src.services import am_sections_setup as setup
from src.services import am_subjects_service as subjects
from src.services import am_teachers_service as teachers
from src.services.am_courses_service import ValidationError
from src.components.subject_change_ui import show_subject_change_panel

# Sections: edit name and semester, activate/deactivate, delete. Codes are fixed.
SECTION_SPEC = {
    "noun": "section", "table": "am_sections",
    "label": lambda r, n: f"{r.get('section_code')} · {r.get('section_name') or ''}",
    "fields": [("section_name", "Section name", "text", 60),
               ("semester_number", "Semester", "int", (1, 12))],
    "toggle": ("is_active", True, False, "Deactivate", "Reactivate"),
    "uses": lambda r: setup._section_uses(r["id"]),
    "active_uses": lambda r: {"active teacher assignment(s)":
                              crud._c("am_faculty_assignments", {"section_id": r["id"]}, ("status", "active"))},
}
crud.SPECS.setdefault("sections", SECTION_SPEC)

# key, menu label, add-button label (None = no add), description
NAV = [
    ("courses", "Courses", "Add course", "Manage all courses offered by the institution."),
    ("branches", "Branches", "Add branch", "Specialisations within a course."),
    ("years", "Years", None, "Year levels for each course."),
    ("sessions", "Sessions", None, "Academic sessions with start and end dates."),
    ("sections", "Sections", "Add section", "Classes in an academic session, per course and year."),
    ("promotion", "Promotion", None, "Move students into the next session, one guided step at a time."),
    ("subjects", "Subjects", "Add subject", "Course subjects with semester, type and credits."),
    ("faculty", "Faculty", "Add faculty", "Staff records, linked to teacher-portal logins."),
    ("eligibility", "Eligibility", "Add eligibility", "Which faculty may teach which subject."),
    ("assignments", "Assignments", "Assign teacher", "Who teaches which subject in which section."),
    ("requests", "Requests", None, "Subjects teachers asked to add. Approve, edit or reject them."),
]

# Streamlit Material icons (render reliably, unlike emoji on some systems)
NAV_ICON = {
    "courses": ":material/menu_book:", "branches": ":material/account_tree:",
    "years": ":material/calendar_month:", "sections": ":material/grid_view:",
    "subjects": ":material/book_2:", "faculty": ":material/group:",
    "eligibility": ":material/verified_user:", "assignments": ":material/assignment:",
    "requests": ":material/mail:","sessions": ":material/event:",
    "promotion": ":material/trending_up:",
}
ACT_ICON = {"view": ":material/visibility:", "edit": ":material/edit:",
            "delete": ":material/delete:"}

LOADERS = {
    "courses": courses.list_courses, "branches": branches.list_branches,
    "years": years.list_years, "sections": sections.list_sections,
    "subjects": lambda: subjects.list_subjects(active_only=True), "faculty": teachers.list_teachers,
    "eligibility": eligibility.list_eligibility, "assignments": assignments.list_assignments,
}


def _f(field):
    return lambda r, n: r.get(field)


def _who_what(field_teacher_or_subject):
    return lambda r, n: n["teachers" if field_teacher_or_subject == "teacher" else "subjects"].get(
        str(r.get("teacher_id" if field_teacher_or_subject == "teacher" else "subject_id")), "?")


COLS = {
    "courses": [("Code", _f("course_code")), ("Name", _f("course_name")),
                ("Duration", lambda r, n: f"{r.get('duration_years')} years")],
    "branches": [("Code", _f("branch_code")), ("Name", _f("branch_name"))],
    "years": [("Year", _f("year_number")), ("Name", _f("year_name"))],
    "sections": [("Section", _f("section_code")), ("Semester", _f("semester_number")),
                 ("Capacity", lambda r, n: r.get("capacity") or "No limit")],
    "subjects": [("Code", _f("subject_code")), ("Name", _f("subject_name")),
                 ("Type", _f("subject_type")), ("Semester", _f("semester_number")),
                 ("Credits", lambda r, n: r.get("credits") or "—")],
    "faculty": [("Code", _f("faculty_code")), ("Name", _f("full_name")),
                ("Email", lambda r, n: r.get("email") or "—")],
    "eligibility": [("Teacher", _who_what("teacher")), ("Subject", _who_what("subject"))],
    "assignments": [("Teacher", _who_what("teacher")), ("Subject", _who_what("subject")),
                    ("Type", _f("assignment_type")), ("From", _f("effective_from"))],
    "fields": [("semester_number", "Semester", "int", (1, 12))],                
}

# is-on test, text when on, text when off
STATUS = {k: (lambda r: r.get("is_active") is not False, "Active", "Inactive") for k in COLS}
STATUS["eligibility"] = (lambda r: r.get("approval_status") == "approved", "Approved", "Not approved")
STATUS["assignments"] = (lambda r: r.get("status") == "active", "Active", "Ended")

FORMS = {
    "branches": show_branch_forms, "subjects": show_subject_forms,
    "faculty": show_teacher_forms, "eligibility": show_eligibility_forms,
    "assignments": show_assignment_forms,
}

CSS = """
<style>
.am-title{display:flex;align-items:center;gap:12px}
.am-title h2{margin:0!important;font-size:1.8rem!important;color:#1E1B4B!important}
.am-desc{color:#64748B;margin:2px 0 16px}
.am-stat{background:#fff;border:1px solid #E2E8F0;border-radius:14px;padding:14px 18px}
.am-stat-v{font-size:1.5rem;font-weight:700;color:#1E1B4B}
.am-stat-l{color:#64748B;font-size:.85rem}
.am-th{color:#64748B;font-size:.76rem;font-weight:600;text-transform:uppercase;letter-spacing:.04em;white-space:nowrap}
.am-pill{display:inline-block;padding:3px 12px;border-radius:999px;font-size:.8rem;font-weight:600;white-space:nowrap}
.am-on{background:#DCFCE7;color:#166534}
.am-off{background:#F1F5F9;color:#475569}
.am-mode{background:#fff;border:1px solid #E2E8F0;border-radius:14px;padding:14px;margin-top:16px;color:#334155;font-size:.9rem}

div[class*="st-key-act_"] button {
  border: 1px solid #E2E8F0 !important;
  background: #FFFFFF !important;
  border-radius: 10px !important;
  width: 100% !important;
  min-height: 36px !important;
  padding: 0 !important;
}
div[class*="st-key-act_"] button:hover {
  background: #EEF2FF !important;
  border-color: #4F46E5 !important;
  color: #4F46E5 !important;
}
</style>
"""


@st.cache_data(ttl=5, show_spinner=False)
def _rows(key):
    return LOADERS[key]()


@st.cache_data(ttl=5, show_spinner=False)
def _names():
    return crud._names()


def _writes_enabled():
    return os.environ.get("AM_WRITES_ENABLED", "0").strip() == "1"


def _set(mode, key, rid=None):
    st.session_state["am_drawer"] = {"mode": mode, "key": key, "id": rid}
    st.rerun()


def _close():
    st.session_state.pop("am_drawer", None)
    st.rerun()


def _text(r, n, fn):
    try:
        return str(fn(r, n) if fn(r, n) is not None else "")
    except Exception:
        return ""


def _add_course_form():
    with st.form("am_course_add"):
        c1, c2 = st.columns([1, 2])
        code = c1.text_input("Course code", max_chars=20, placeholder="e.g. BTECH",
                             key="am_course_new_code")
        name = c2.text_input("Course name", max_chars=120, placeholder="e.g. B.Tech",
                             key="am_course_new_name")
        years_n = st.number_input("Duration (years)", min_value=1, max_value=6, value=4, step=1,
                                  key="am_course_new_years")
        if st.form_submit_button("Add course", type="primary"):
            try:
                courses.create_course({"course_code": code, "course_name": name,
                                       "duration_years": int(years_n)})
            except ValidationError as exc:
                st.error(str(exc))
            else:
                _rows.clear()
                st.success("Course added.")
                st.rerun()


def _add_section_form():
    active = courses.list_courses(active_only=True)
    if not active:
        st.info("Add an active course first.")
        return
    cmap = {c["id"]: f"{c['course_code']} · {c['course_name']}" for c in active}
    cid = st.selectbox("Course", list(cmap), format_func=lambda i: cmap[i], key="as_course")
    branch_rows = setup.list_branches(cid)
    year_rows = setup.list_years(cid)
    sessions = [s for s in setup.list_sessions() if s.get("is_active")]
    if not branch_rows or not year_rows or not sessions:
        st.warning("This course needs an active branch, an academic year and an active session first.")
        return
    with st.form(f"as_form_{cid}"):
        branch = st.selectbox("Branch", branch_rows, format_func=lambda b: f"{b['branch_code']} · {b['branch_name']}")
        year = st.selectbox("Year", year_rows, format_func=lambda y: f"Year {y['year_number']} · {y['year_name']}")
        session = st.selectbox("Academic session", sessions, format_func=lambda s: s["session_code"])
        c1, c2, c3 = st.columns(3)
        code = c1.text_input("Section", placeholder="e.g. A, 2A, C1", max_chars=10)
        sem = c2.number_input("Semester", min_value=1, max_value=12, value=1)
        cap = c3.number_input("Capacity (0 = no limit)", min_value=0, value=0)
        if st.form_submit_button("Add section", type="primary"):
            clean = (code or "").strip().upper()
            try:
                setup.create_section({"course_id": cid, "branch_id": branch["id"],
                                      "session_id": session["id"], "academic_year_id": year["id"],
                                      "section_code": clean, "section_name": clean,
                                      "semester_number": int(sem), "capacity": int(cap)})
            except ValidationError as exc:
                st.error(str(exc))
            except Exception as exc:
                print(f"add section failed: {type(exc).__name__}: {exc}")
                st.error(f"Could not add section: {type(exc).__name__}: {exc}")
            else:
                _rows.clear()
                st.success("Section added.")
                st.rerun()


FORMS["courses"] = _add_course_form
FORMS["sections"] = _add_section_form


def _drawer(key, rows, names, writes, actor):
    d = st.session_state.get("am_drawer") or {}
    mode = d.get("mode")
    row = next((r for r in rows if str(r.get("id")) == str(d.get("id"))), None) if d.get("id") else None
    if mode in ("view", "edit", "delete") and row is None:
        st.session_state.pop("am_drawer", None)
        return
    if mode in ("edit", "delete") and not writes:
        mode = "view"

    noun = NAV_INFO[key][0]
    titles = {"add": f"Add {noun}", "view": f"{noun.capitalize()} details",
              "edit": f"Edit {noun}", "delete": f"Delete {noun}"}
    with st.container(border=True):
        head = st.columns([5, 1])
        head[0].markdown(f"##### {titles.get(mode, '')}")
        if head[1].button("", icon=":material/close:", key="drawer_close", help="Close"):
            _close()

        if mode == "add":
            if FORMS.get(key):
                FORMS[key]()
            else:
                st.info("Adding this record is not available here yet.")
        elif mode == "view":
            for field, value in row.items():
                if field in ("id", "created_at", "updated_at") or field.endswith("_id"):
                    continue
                st.write(f"**{field.replace('_', ' ').title()}:** {value if value is not None else '—'}")
        elif mode == "edit":
            spec = crud.SPECS.get(key)
            if spec is None:
                st.info("Editing this record is not available here.")
                return
            values = crud._edit_form(spec, key, row)
            if values is not None:
                try:
                    message = crud._save(spec, row, values, actor)
                except ValidationError as exc:
                    st.error(str(exc))
                else:
                    _rows.clear()
                    _names.clear()
                    st.success(message)
            crud._state_button(spec, key, row, actor)
            st.divider()
            st.markdown("**Delete permanently**")
            crud._delete_part(spec, key, row, actor)
        elif mode == "delete":
            spec = crud.SPECS.get(key)
            if spec is None:
                st.info("Deleting this record is not available here.")
                return
            crud._delete_part(spec, key, row, actor)


NAV_INFO = {k: (label, add, desc) for k, label, add, desc in NAV}


def _table(key, rows, names, writes):
    cols = COLS.get(key, [])
    is_on, on_text, off_text = STATUS.get(key, (lambda r: True, "Active", "Inactive"))
    query = st.session_state.get("am_q", "").strip().lower()
    status_pick = st.session_state.get("am_status", "All")

    visible = []
    for r in rows:
        if status_pick == "Active" and not is_on(r):
            continue
        if status_pick == "Inactive" and is_on(r):
            continue
        if query and query not in " ".join(_text(r, names, fn) for _, fn in cols).lower():
            continue
        visible.append(r)

    if not visible:
        st.info("No records match this view.")
        return

    acts = [("view", "View details")]
    if writes and key in crud.SPECS:
        acts += [("edit", "Edit"), ("delete", "Delete")]

    widths = [2] * len(cols) + [1.6] + [0.6] * len(acts)
    header = st.columns(widths, gap="small")
    for h, (label, _) in zip(header, cols):
        h.markdown(f"<div class='am-th'>{label}</div>", unsafe_allow_html=True)
    header[len(cols)].markdown("<div class='am-th'>Status</div>", unsafe_allow_html=True)

    for r in sorted(visible, key=lambda x: _text(x, names, cols[0][1]) if cols else ""):
        cells = st.columns(widths, gap="small")
        for c, (_, fn) in zip(cells, cols):
            c.write(_text(r, names, fn) or "—")
        on = is_on(r)
        cells[len(cols)].markdown(
            f"<span class='am-pill {'am-on' if on else 'am-off'}'>{on_text if on else off_text}</span>",
            unsafe_allow_html=True)
        for c, (mode, tip) in zip(cells[len(cols) + 1:], acts):
            if c.button("", icon=ACT_ICON[mode], key=f"act_{mode}_{key}_{r.get('id')}", help=tip):
                _set(mode, key, str(r.get("id")))


def _session_picker():
    sessions = [s for s in setup.list_sessions() if s.get("is_active")]
    if not sessions:
        st.info("No active session. Create one in Sessions first.")
        return None
    cur = next((i for i, s in enumerate(sessions) if s.get("is_current")), 0)
    return st.selectbox(
        "Academic session", sessions, index=cur,
        format_func=lambda s: s["session_code"] + ("  (current)" if s.get("is_current") else ""),
        key="am_sections_session")


def show_academic_master_view():
    try:
        require_admin()
    except PermissionError:
        st.error("Administrator access required.")
        return

    st.markdown(CSS, unsafe_allow_html=True)
    st.markdown("<div class='am-title'><span style='font-size:2rem'>🏛</span>"
                "<h2>Academic Master</h2></div>"
                "<div class='am-desc'>Manage courses, branches, years, sections and other academic data.</div>",
                unsafe_allow_html=True)

    writes = _writes_enabled()
    choice = st.session_state.get("am_section", "courses")
    key = choice if choice in NAV_INFO else "courses"
    label, add_label, desc = NAV_INFO[key]

    nav, main = st.columns([1.2, 4.2], gap="large")
    with nav:
        for k, lbl, _, _ in NAV:
            if st.button(lbl, key=f"nav_{k}", icon=NAV_ICON[k], width="stretch",
                         type="primary" if k == key else "tertiary"):
                st.session_state["am_section"] = k
                st.session_state.pop("am_drawer", None)
                st.session_state.pop("am_q", None)
                st.rerun()
        st.markdown("<div class='am-mode'><b>Editing Mode</b><br>"
                    + ("● Editing on<br>" if writes else "● Read-only<br>")
                    + "<small>Changes apply when you press Save.</small></div>", unsafe_allow_html=True)

    with main:
        if key == "sessions":
            st.markdown(f"##### {label}")
            st.caption(desc)
            with st.container(border=True):
                show_sessions_panel(writes)
            return
        if key == "promotion":
            st.markdown(f"##### {label}")
            st.caption(desc)
            with st.container(border=True):
                show_promotion_wizard()
            return
        if key == "requests":
            _rows.clear()
            _names.clear()
            st.markdown(f"##### {label}")
            st.caption(desc)
            with st.container(border=True):
                show_subject_request_panel()
            with st.container(border=True):
                show_subject_change_panel()
            return

        top = st.columns([4, 1.4])
        top[0].markdown(f"##### {label}")
        top[0].caption(desc)
        if writes and add_label and FORMS.get(key):
            if top[1].button(add_label, icon=":material/add:", type="primary",
                             width="stretch", key=f"add_{key}"):
                _set("add", key)
                sess = None
        if key == "sections":
            sess = _session_picker()
            if sess is not None and writes:
                with st.expander("Generate sections for this session", expanded=True):
                    show_section_generator(sess)

        try:
            rows = _rows(key)
            names = _names()
        except PermissionError:
            st.error("Administrator access required.")
            return
        except Exception as exc:
            print(f"academic master load failed for {key}: {type(exc).__name__}")
            st.error("Could not load these records. Check the terminal for details.")
            return
        if key == "sections" and sess is not None:
            rows = [r for r in rows if str(r.get("academic_session_id")) == str(sess["id"])]
        is_on = STATUS.get(key, (lambda r: True,))[0]
        total = len(rows)
        active = sum(1 for r in rows if is_on(r))
        stats = st.columns(3)
        for col, (v, l) in zip(stats, [(total, "Total"), (active, "Active"), (total - active, "Inactive")]):
            col.markdown(f"<div class='am-stat'><div class='am-stat-v'>{v}</div>"
                         f"<div class='am-stat-l'>{l}</div></div>", unsafe_allow_html=True)
        st.write("")

        f1, f2 = st.columns([3, 1.2])
        f1.text_input("Search", key="am_q", placeholder=f"Search {label.lower()}…",
                      label_visibility="collapsed")
        f2.selectbox("Status", ["All", "Active", "Inactive"], key="am_status",
                     label_visibility="collapsed")

        drawer_open = st.session_state.get("am_drawer", {}).get("key") == key
        if drawer_open:
            tcol, dcol = st.columns([3, 2], gap="medium")
            with tcol:
                _table(key, rows, names, writes)
            with dcol:
                _drawer(key, rows, names, writes, require_admin().get("id"))
        else:
            _table(key, rows, names, writes)
 