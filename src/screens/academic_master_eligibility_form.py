"""Approve, revoke or return teacher-subject eligibility to pending. Only approved pairs allow assignment."""
import streamlit as st

from src.services import am_eligibility_service as svc
from src.services import am_subjects_service as subjects
from src.services import am_teachers_service as teachers
from src.services.am_courses_service import ValidationError

ACTIONS = {"Approve": "approved", "Revoke": "revoked", "Return to pending": "pending"}


def pair_label(row, teacher_names, subject_names):
    return (f"{teacher_names.get(str(row['teacher_id']), '?')} / "
            f"{subject_names.get(str(row['subject_id']), '?')} [{row['approval_status']}]")


def _call(fn, *args):
    try:
        fn(*args)
    except ValidationError as exc:
        return False, str(exc)
    except PermissionError:
        return False, "Administrator access required."
    return True, None


def run_request(teacher_id, subject_id, notes=None):
    ok, err = _call(svc.request_eligibility, teacher_id, subject_id, notes)
    return (True, "Eligibility request recorded as pending.") if ok else (False, err)


def run_set_status(elig_id, status):
    ok, err = _call(svc.set_status, elig_id, status)
    return (True, f"Status set to {status}.") if ok else (False, err)


def show_eligibility_forms():
    with st.expander("Teacher eligibility (approve or revoke)"):
        try:
            faculty = teachers.list_teachers(active_only=True)
            subs = subjects.list_subjects(active_only=True)
            pairs = svc.list_eligibility()
        except PermissionError:
            st.error("Administrator access required.")
            return

        tnames = {str(t["id"]): f"{t['faculty_code']} - {t['full_name']}" for t in faculty}
        snames = {str(s["id"]): f"{s['subject_code']} - {s['subject_name']}" for s in subs}

        if not faculty or not subs:
            st.info("Add at least one active faculty record and one active subject first.")
            return

        with st.form("am_elig_request"):
            st.markdown("**Record a new eligibility (starts as pending)**")
            tpick = st.selectbox("Faculty", list(tnames.keys()),
                                 format_func=lambda k: tnames[k], key="am_elig_new_t")
            spick = st.selectbox("Subject", list(snames.keys()),
                                 format_func=lambda k: snames[k], key="am_elig_new_s")
            notes = st.text_input("Notes (optional)", max_chars=200, key="am_elig_new_notes")
            if st.form_submit_button("Record as pending", type="primary"):
                ok, msg = run_request(tpick, spick, notes)
                (st.success if ok else st.error)(msg)

        if not pairs:
            st.info("No eligibility records yet.")
            return

        st.markdown("**Change an existing eligibility**")
        plabels = {pair_label(p, tnames, snames): p for p in pairs}
        ppick = st.selectbox("Pair", list(plabels.keys()), key="am_elig_pick")
        pair = plabels[ppick]
        eid = pair["id"]
        st.caption("Only approved pairs can be assigned to a section. Approvals record who approved.")

        with st.form(f"am_elig_act_{eid}"):
            action = st.selectbox("Action", list(ACTIONS.keys()), key=f"am_elig_act_{eid}_sel")
            if st.form_submit_button("Apply"):
                ok, msg = run_set_status(eid, ACTIONS[action])
                (st.success if ok else st.error)(msg)
