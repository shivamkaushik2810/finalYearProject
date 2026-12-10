import pandas as pd
import streamlit as st

from src.database.config import supabase
from src.services import admin_service as svc
from src.services.pure_logic import csv_safe


def _state(v):
    return "Present" if v else "Absent"

@st.cache_data(ttl=300, show_spinner=False)
def _label(mapping, key, deleted_text):
    """Name if the record still exists. Otherwise a clear 'deleted' label with a short ID."""
    if key in (None, "", "None"):
        return "—"
    if key in mapping:
        return mapping[key]
    return f"{deleted_text} (ID …{key[-6:]})"


def _all_rows(table, select, page=1000):
    out, start = [], 0
    while True:
        rows = supabase.table(table).select(select).range(start, start + page - 1).execute().data or []
        out.extend(rows)
        if len(rows) < page:
            return out
        start += page


@st.cache_data(ttl=300, show_spinner=False)
def _name_maps():
    """Returns (teachers, students, subjects) as {id_text: display_name}."""
    teachers = {str(t["teacher_id"]): (t.get("name") or t.get("username") or "")
                for t in _all_rows("teachers", "teacher_id, name, username")}
    students = {str(s["student_id"]): f"{s.get('name') or ''} ({s.get('roll_no') or 'no roll'})"
                for s in _all_rows("students", "student_id, name, roll_no")}
    subjects = {str(s["subject_id"]): f"{s.get('name') or ''} ({s.get('subject_code') or ''})"
                for s in _all_rows("subjects", "subject_id, name, subject_code")}
    return teachers, students, subjects


def admin_audit_panel():
    st.subheader("🧾 Attendance correction audit")
    st.caption("Every change a teacher made to an attendance record. Read-only: the database does not "
               "allow edits or deletes to this log.")
    try:
        rows = svc.list_corrections()
    except PermissionError:
        st.error("Administrator access required.")
        return
    except Exception as e:
        print(f"audit load failed: {type(e).__name__}")
        st.error("Could not load the audit log.")
        return
    if not rows:
        st.info("No corrections recorded yet.")
        return

    try:
        teachers, students, subjects = _name_maps()
    except Exception as e:
        print(f"audit name lookup failed: {type(e).__name__}")
        teachers, students, subjects = {}, {}, {}

    df = pd.DataFrame([{
        "When": str(r.get("changed_at") or "")[:16].replace("T", " "),
        "Teacher": _label(teachers, str(r.get("changed_by") or ""), "Deleted teacher"),
        "Subject": _label(subjects, str(r.get("subject_id") or ""), "Deleted subject"),
        "Student": _label(students, str(r.get("student_id") or ""), "Deleted student"),
        "Old": _state(r.get("old_value")),
        "New": _state(r.get("new_value")),
        "Reason": r.get("reason") or "",
        # IDs are kept for search and CSV, so every row can still be traced in the database
        "_teacher_id": str(r.get("changed_by") or ""),
        "_subject_id": str(r.get("subject_id") or ""),
        "_student_id": str(r.get("student_id") or ""),
    } for r in rows])

    q = st.text_input("Filter by teacher, subject, student or reason", key="aud_q").strip().lower()
    view = df
    if q:
        search_cols = ["Teacher", "Subject", "Student", "Reason", "_teacher_id", "_subject_id", "_student_id"]
        mask = df[search_cols].apply(lambda row: q in " ".join(str(v) for v in row.values).lower(), axis=1)
        view = df[mask]
    if view.empty:
        st.info("No records match this filter.")
        return

    st.dataframe(view[["When", "Teacher", "Subject", "Student", "Old", "New", "Reason"]],
                 hide_index=True, width="stretch")

    export = view.apply(lambda col: col.map(csv_safe))
    st.download_button("⬇️ Download audit (CSV)", export.to_csv(index=False).encode("utf-8"),
                       file_name="corrections_audit.csv", mime="text/csv", key="aud_csv")