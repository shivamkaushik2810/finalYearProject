"""Edit, deactivate/reactivate and delete for every Academic Master table except sections.
Delete is refused while anything still refers to the record. Deactivate is refused while
active records depend on it. Codes and IDs are never edited. Every change is audited."""
import streamlit as st

from src.analytics.access import require_admin
from src.database import am_audit
from src.database.config import supabase
from src.services.am_courses_service import ValidationError

SUBJECT_TYPES = ("Theory", "Practical", "Lab", "Elective", "Project", "Other")
ACTIVE_TOGGLE = ("is_active", True, False, "Deactivate", "Reactivate")


def _c(table, filters, only=None):
    """Counts rows matching every filter. 'only' is an optional (field, value) check done in Python."""
    q = supabase.table(table).select("*")
    for col, val in filters.items():
        q = q.eq(col, str(val))
    rows = q.execute().data or []
    if only:
        field, value = only
        rows = [r for r in rows if r.get(field) == value]
    return len(rows)


def _nonzero(counts):
    return {k: v for k, v in counts.items() if v}


def _names():
    teachers = supabase.table("am_teachers").select("id,faculty_code,full_name").execute().data or []
    subjects = supabase.table("am_subjects").select("id,subject_code").execute().data or []
    return {
        "teachers": {str(t["id"]): f"{t['faculty_code']} {t['full_name']}" for t in teachers},
        "subjects": {str(s["id"]): s["subject_code"] for s in subjects},
    }


SPECS = {
    "courses": {
        "noun": "course", "table": "am_courses",
        "label": lambda r, n: f"{r['course_code']} · {r['course_name']}",
        "fields": [("course_name", "Course name", "text", 120),
                   ("duration_years", "Duration (years)", "int", (1, 6))],
        "toggle": ACTIVE_TOGGLE,
        "uses": lambda r: {
            "branch(es)": _c("am_branches", {"course_id": r["id"]}),
            "academic year(s)": _c("am_academic_years", {"course_id": r["id"]}),
            "subject(s)": _c("am_subjects", {"course_id": r["id"]}),
            "section(s)": _c("am_sections", {"course_id": r["id"]}),
        },
        "active_uses": lambda r: {
            "active branch(es)": _c("am_branches", {"course_id": r["id"]}, ("is_active", True)),
            "active section(s)": _c("am_sections", {"course_id": r["id"]}, ("is_active", True)),
        },
    },
    "branches": {
        "noun": "branch", "table": "am_branches",
        "label": lambda r, n: f"{r['branch_code']} · {r['branch_name']}",
        "fields": [("branch_name", "Branch name", "text", 120)],
        "toggle": ACTIVE_TOGGLE,
        "uses": lambda r: {
            "subject(s)": _c("am_subjects", {"branch_id": r["id"]}),
            "section(s)": _c("am_sections", {"branch_id": r["id"]}),
            "faculty department link(s)": _c("am_teachers", {"department_branch_id": r["id"]}),
        },
        "active_uses": lambda r: {
            "active subject(s)": _c("am_subjects", {"branch_id": r["id"]}, ("is_active", True)),
            "active section(s)": _c("am_sections", {"branch_id": r["id"]}, ("is_active", True)),
        },
    },
    "years": {
        "noun": "academic year", "table": "am_academic_years",
        "label": lambda r, n: f"Year {r['year_number']} · {r['year_name']}",
        "fields": [("year_name", "Year name", "text", 60)],
        "toggle": ACTIVE_TOGGLE,
        "uses": lambda r: {"section(s)": _c("am_sections", {"academic_year_id": r["id"]})},
        "active_uses": lambda r: {
            "active section(s)": _c("am_sections", {"academic_year_id": r["id"]}, ("is_active", True)),
        },
    },
    "subjects": {
        "noun": "subject", "table": "am_subjects",
        "label": lambda r, n: f"{r['subject_code']} · {r['subject_name']}",
        "fields": [("subject_name", "Subject name", "text", 120),
                   ("subject_type", "Subject type", "select", SUBJECT_TYPES),
                   ("semester_number", "Semester", "int", (1, 12)),
                   ("credits", "Credits (0 = none)", "ofloat", None)],
        "toggle": ACTIVE_TOGGLE,
        "uses": lambda r: {
            "section mapping(s)": _c("am_subject_sections", {"subject_id": r["id"]}),
            "teacher eligibility record(s)": _c("am_teacher_eligibility", {"subject_id": r["id"]}),
            "teacher assignment(s)": _c("am_faculty_assignments", {"subject_id": r["id"]}),
            "legacy subject link(s)": _c("subjects", {"academic_subject_id": r["id"]}),
        },
        "active_uses": lambda r: {
            "active teacher assignment(s)": _c("am_faculty_assignments", {"subject_id": r["id"]},
                                               ("status", "active")),
        },
    },
    "faculty": {
        "noun": "faculty record", "table": "am_teachers",
        "label": lambda r, n: f"{r['faculty_code']} · {r['full_name']}",
        "fields": [("full_name", "Full name", "text", 120),
                   ("email", "Email (optional)", "otext", 120),
                   ("phone", "Phone (optional)", "otext", 20),
                   ("designation", "Designation (optional)", "otext", 60)],
        "toggle": ACTIVE_TOGGLE,
        "uses": lambda r: {
            "eligibility record(s)": _c("am_teacher_eligibility", {"teacher_id": r["id"]}),
            "assignment(s)": _c("am_faculty_assignments", {"teacher_id": r["id"]}),
        },
        "active_uses": lambda r: {
            "active assignment(s)": _c("am_faculty_assignments", {"teacher_id": r["id"]}, ("status", "active")),
        },
    },
    "eligibility": {
        "noun": "eligibility record", "table": "am_teacher_eligibility",
        "label": lambda r, n: (f"{n['teachers'].get(str(r['teacher_id']), '?')} → "
                               f"{n['subjects'].get(str(r['subject_id']), '?')} · {r['approval_status']}"),
        "fields": [("notes", "Notes (optional)", "otext", 300)],
        "toggle": ("approval_status", "approved", "revoked", "Revoke", "Approve"),
        "uses": lambda r: {
            "teaching assignment(s)": _c("am_faculty_assignments",
                                         {"teacher_id": r["teacher_id"], "subject_id": r["subject_id"]}),
        },
        "active_uses": lambda r: {
            "active assignment(s)": _c("am_faculty_assignments",
                                       {"teacher_id": r["teacher_id"], "subject_id": r["subject_id"]},
                                       ("status", "active")),
        },
    },
    "assignments": {
        "noun": "assignment", "table": "am_faculty_assignments",
        "label": lambda r, n: (f"{n['teachers'].get(str(r['teacher_id']), '?')} → "
                               f"{n['subjects'].get(str(r['subject_id']), '?')} · "
                               f"{r['assignment_type']} · {r['status']} · {r['effective_from']}"),
        "fields": [("notes", "Notes (optional)", "otext", 300)],
        "toggle": None,
        "uses": lambda r: ({} if r["status"] in ("cancelled", "ended")
                           else {f"assignment(s) with status '{r['status']}'": 1}),
        "delete_note": "Ended and cancelled assignments can be deleted. Active ones must be ended first.",
        "active_uses": lambda r: {},
    },
}


def _edit_form(spec, key, row):
    if not spec["fields"]:
        return
    with st.form(f"crud_form_{key}_{row['id']}"):
        values = {}
        for field, label, kind, arg in spec["fields"]:
            cur = row.get(field)
            wkey = f"crud_{key}_{field}_{row['id']}"
            if kind in ("text", "otext"):
                values[field] = st.text_input(label, value=cur or "", key=wkey)
            elif kind == "int":
                values[field] = st.number_input(label, min_value=arg[0], max_value=arg[1],
                                                value=int(cur or arg[0]), step=1, key=wkey)
            elif kind in ("ofloat",):
                values[field] = st.number_input(label, min_value=0.0, value=float(cur or 0.0),
                                                step=0.5, key=wkey)
            elif kind == "select":
                values[field] = st.selectbox(label, arg, index=arg.index(cur) if cur in arg else 0,
                                             key=wkey)
        saved = st.form_submit_button("Save changes", type="primary")
    if saved:
        return values
    return None


def _save(spec, row, values, actor):
    changes = {}
    for field, label, kind, arg in spec["fields"]:
        new = values[field]
        old = row.get(field)
        if kind in ("text", "otext"):
            new = str(new or "").strip()
            if kind == "text" and not new:
                raise ValidationError(f"{label} is required.")
            if len(new) > arg:
                raise ValidationError(f"{label} must be {arg} characters or fewer.")
            new = new or None
        elif kind == "ofloat":
            new = float(new) if new else None
        elif kind == "int":
            new = int(new)
        if new != old and not (new is None and old in (None, "")):
            changes[field] = new
    if not changes:
        return "No changes to save."
    supabase.table(spec["table"]).update(changes).eq("id", str(row["id"])).execute()
    am_audit.write_audit(actor, "update", row["id"], {k: row.get(k) for k in changes}, changes)
    return "Saved."


def _set_state(spec, row, value, actor):
    field, on_val, off_val, _, _ = spec["toggle"]
    turning_off = value == off_val
    if turning_off and spec.get("active_uses"):
        blockers = _nonzero(spec["active_uses"](row))
        if blockers:
            raise ValidationError("Cannot deactivate yet: " + ", ".join(
                f"{n} {label}" for label, n in blockers.items()) + ". End or deactivate those first.")
    updates = {field: value}
    if spec["table"] == "am_teacher_eligibility" and value == "approved":
        updates["approved_by"] = str(actor)
    supabase.table(spec["table"]).update(updates).eq("id", str(row["id"])).execute()
    am_audit.write_audit(actor, "deactivate" if turning_off else "activate", row["id"],
                         {field: row.get(field)}, updates)


def _state_button(spec, key, row, actor):
    if not spec.get("toggle"):
        return
    field, on_val, off_val, off_label, on_label = spec["toggle"]
    is_on = row.get(field) != off_val
    label, target = (off_label, off_val) if is_on else (on_label, on_val)
    if st.button(label, key=f"crud_state_{key}_{row['id']}"):
        try:
            _set_state(spec, row, target, actor)
        except ValidationError as exc:
            st.error(str(exc))
            return
        st.cache_data.clear()
        st.toast(f"{label} done.")
        st.rerun()


def _delete_part(spec, key, row, actor):
    blockers = _nonzero(spec["uses"](row))
    if blockers:
        st.warning("Cannot delete: it is still used by "
                   + ", ".join(f"{n} {label}" for label, n in blockers.items()) + ".")
        if spec.get("delete_note"):
            st.caption(spec["delete_note"])
        elif spec.get("toggle"):
            st.caption("Deactivate it instead to keep the history.")
        return
    confirm = st.checkbox("I understand this cannot be undone", key=f"crud_del_ok_{key}_{row['id']}")
    if st.button("Delete permanently", type="primary", disabled=not confirm,
                 key=f"crud_del_{key}_{row['id']}"):
        supabase.table(spec["table"]).delete().eq("id", str(row["id"])).execute()
        am_audit.write_audit(actor, "delete", row["id"], row, {"deleted": True})
        st.cache_data.clear()
        st.toast(f"{spec['noun'].capitalize()} deleted.")
        st.rerun()


def manage(key):
    """Renders the Edit / Deactivate / Delete panel for one Academic Master table."""
    spec = SPECS.get(key)
    if spec is None:
        return
    actor = require_admin().get("id")
    try:
        rows = supabase.table(spec["table"]).select("*").execute().data or []
        if not rows:
            return
        names = _names()
        by_id = {str(r["id"]): r for r in rows}
        order = sorted(by_id, key=lambda i: spec["label"](by_id[i], names))
        with st.expander(f"Edit, deactivate or delete a {spec['noun']}"):
            rid = st.selectbox("Record", order,
                               format_func=lambda i: spec["label"](by_id[i], names),
                               key=f"crud_pick_{key}")
            row = by_id[rid]
            values = _edit_form(spec, key, row)
            if values is not None:
                try:
                    message = _save(spec, row, values, actor)
                except ValidationError as exc:
                    st.error(str(exc))
                else:
                    st.cache_data.clear()
                    st.success(message)
            _state_button(spec, key, row, actor)
            st.markdown("**Delete permanently**")
            _delete_part(spec, key, row, actor)
    except Exception as exc:
        print(f"academic master crud failed for {key}: {type(exc).__name__}: {exc}")
        st.error("This action could not be completed. Check the terminal for details.")