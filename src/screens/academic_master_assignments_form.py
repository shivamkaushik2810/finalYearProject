"""Assign a teacher to a section and subject. Dropdowns show only approved, active teachers,
only sections that have at least one mapped subject, and only subjects mapped to the chosen
section. The service still enforces every rule."""
import streamlit as st

from src.services import am_assignments_service as svc
from src.services import am_eligibility_service as elig
from src.services import am_sections_service as sections
from src.services import am_subjects_service as subjects
from src.services import am_teachers_service as teachers
from src.services import am_subject_sections_service as mappings
from src.services.am_courses_service import ValidationError


def approved_teachers_for(eligibility_rows, subject_id, active_teacher_ids):
    """Dependent dropdown: teachers with approved eligibility for this subject who are active."""
    return [r["teacher_id"] for r in eligibility_rows
            if str(r.get("subject_id")) == str(subject_id)
            and r.get("approval_status") == "approved"
            and str(r.get("teacher_id")) in active_teacher_ids]


def mapped_subjects_for(mapping_rows, section_id, subject_ids):
    """Subject ids mapped to one section, in the order of subject_ids."""
    mapped = {str(m["subject_id"]) for m in mapping_rows
              if str(m.get("section_id")) == str(section_id)}
    return [sid for sid in subject_ids if str(sid) in mapped]


def sections_with_subjects(mapping_rows, section_ids):
    """Section ids that have at least one mapped subject, in the order of section_ids."""
    mapped = {str(m["section_id"]) for m in mapping_rows}
    return [sid for sid in section_ids if str(sid) in mapped]


def _call(fn, *args):
    try:
        fn(*args)
    except ValidationError as exc:
        return False, str(exc)
    except PermissionError:
        return False, "Administrator access required."
    return True, None


def run_assign(data):
    ok, err = _call(svc.assign, data)
    return (True, "Teacher assigned.") if ok else (False, err)


def run_end(assignment_id, end_date):
    ok, err = _call(svc.end_assignment, assignment_id, end_date)
    return (True, "Assignment ended. The record is kept as history.") if ok else (False, err)


def show_assignment_forms():
    with st.expander("Assign a teacher to a section"):
        try:
            secs = sections.list_sections(active_only=True)
            subs = subjects.list_subjects(active_only=True)
            faculty = teachers.list_teachers(active_only=True)
            pairs = elig.list_eligibility()
            assigns = svc.list_assignments()
            mapping_rows = mappings.list_mappings()
        except PermissionError:
            st.error("Administrator access required.")
            return
        if not secs or not subs or not faculty:
            st.info("Add an active section, subject and faculty record first.")
            return

        slabels = {s["id"]: f"{s['section_code']} (semester {s['semester_number']})" for s in secs}
        sbjlabels = {s["id"]: f"{s['subject_code']} - {s['subject_name']}" for s in subs}
        tlabels = {str(t["id"]): f"{t['faculty_code']} - {t['full_name']}" for t in faculty}
        active_ids = set(tlabels.keys())

        # Only sections that have at least one mapped subject.
        section_options = sections_with_subjects(mapping_rows, list(slabels.keys()))
        if not section_options:
            st.info("No section has a mapped subject yet. Map subjects to sections in Academic Master first.")
            return
        sec = st.selectbox("Section", section_options,
                           format_func=lambda k: slabels[k], key="am_asg_sec")

        sub_options = mapped_subjects_for(mapping_rows, sec, list(sbjlabels.keys()))
        sub = st.selectbox("Subject", sub_options,
                           format_func=lambda k: sbjlabels[k],
                           key=f"am_asg_sub_{sec}")

        choices = [str(c) for c in approved_teachers_for(pairs, sub, active_ids)]
        if not choices:
            st.caption("No teacher has approved eligibility for this subject yet. "
                       "Approve one in the eligibility screen first.")
        tchoice = st.selectbox("Teacher", choices or ["none"],
                               format_func=lambda k: tlabels.get(k, "none"),
                               key=f"am_asg_teacher_{sec}_{sub}")

        with st.form("am_assign_new"):
            kind = st.selectbox("Assignment type", ["primary", "co_teacher", "substitute"],
                                key="am_asg_type")
            start = st.date_input("Effective from", key="am_asg_start")
            if st.form_submit_button("Assign", type="primary", disabled=not choices):
                ok, msg = run_assign({
                    "section_id": sec, "subject_id": sub, "teacher_id": tchoice,
                    "assignment_type": kind, "effective_from": start.isoformat()})
                (st.success if ok else st.error)(msg)

        if not assigns:
            st.info("No assignments yet.")
            return

        st.markdown("**End an active assignment**")
        active = [a for a in assigns if a.get("status") == "active"]
        if not active:
            st.caption("No active assignments to end.")
            return
        alabels = {f"{a['assignment_type']} | {a['effective_from']} | id {str(a['id'])[:8]}": a
                   for a in active}
        apick = st.selectbox("Assignment", list(alabels.keys()), key="am_asg_pick")
        with st.form("am_asg_end"):
            end_on = st.date_input("End date", key="am_asg_end_date")
            if st.form_submit_button("End assignment"):
                ok, msg = run_end(alabels[apick]["id"], end_on.isoformat())
                (st.success if ok else st.error)(msg)