"""Create, edit and deactivate subjects. Course first, then an optional branch of that course."""
import streamlit as st

from src.services import am_branches_service as branches
from src.services import am_courses_service as courses
from src.services import am_subjects_service as svc
from src.services.am_courses_service import ValidationError
from src.services.am_subjects_service import SUBJECT_TYPES

NO_BRANCH = "Common subject (no branch)"


def branches_for_course(all_branches, course_id):
    """Dependent dropdown: only active branches of the chosen course."""
    return [b for b in all_branches
            if str(b.get("course_id")) == str(course_id) and b.get("is_active")]


def _call(fn, *args):
    try:
        fn(*args)
    except ValidationError as exc:
        return False, str(exc)
    except PermissionError:
        return False, "Administrator access required."
    return True, None


def run_create_subject(data):
    ok, err = _call(svc.create_subject, data)
    return (True, "Subject created.") if ok else (False, err)


def run_update_subject(subject_id, data):
    ok, err = _call(svc.update_subject, subject_id, data)
    return (True, "Subject updated.") if ok else (False, err)


def run_set_subject_active(subject_id, active):
    ok, err = _call(svc.set_subject_active, subject_id, active)
    if not ok:
        return False, err
    return True, ("Subject reactivated." if active else "Subject deactivated.")


def show_subject_forms():
    with st.expander("Add or edit a subject"):
        try:
            course_list = courses.list_courses()
            all_branches = branches.list_branches()
            all_subjects = svc.list_subjects()
        except PermissionError:
            st.error("Administrator access required.")
            return
        if not course_list:
            st.info("Add a course first.")
            return

        labels = {f"{c['course_code']} - {c['course_name']}": c for c in course_list}
        pick = st.selectbox("Course", list(labels.keys()), key="am_subj_course")
        course = labels[pick]
        cid = course["id"]
        if not course.get("is_active"):
            st.caption("This course is inactive, so no subjects can be added to it.")

        course_branches = branches_for_course(all_branches, cid)
        bopts = {NO_BRANCH: None} | {f"{b['branch_code']} - {b['branch_name']}": b["id"]
                                     for b in course_branches}

        with st.form("am_subject_create"):
            st.markdown("**Add a subject to this course**")
            code = st.text_input("Subject code", max_chars=20, key="am_subj_new_code")
            name = st.text_input("Subject name", max_chars=120, key="am_subj_new_name")
            sem = st.number_input("Semester", min_value=1, max_value=12, value=1,
                                  step=1, key="am_subj_new_sem")
            stype = st.selectbox("Subject type", list(SUBJECT_TYPES), key="am_subj_new_type")
            credits = st.number_input("Credits (optional, 0 = none)", min_value=0.0,
                                      value=0.0, step=0.5, key="am_subj_new_credits")
            bchoice = st.selectbox("Branch", list(bopts.keys()), key="am_subj_new_branch")
            if st.form_submit_button("Add subject", type="primary"):
                ok, msg = run_create_subject({
                    "course_id": cid, "subject_code": code, "subject_name": name,
                    "semester_number": int(sem), "subject_type": stype,
                    "credits": credits if credits else None,
                    "branch_id": bopts[bchoice]})
                (st.success if ok else st.error)(msg)

        course_subjects = [s for s in all_subjects if str(s.get("course_id")) == str(cid)]
        if not course_subjects:
            st.info("No subjects for this course yet.")
            return

        st.markdown("**Edit a subject**")
        slabels = {f"{s['subject_code']} - {s['subject_name']}": s for s in course_subjects}
        spick = st.selectbox("Subject", list(slabels.keys()), key="am_subj_pick")
        subj = slabels[spick]
        sid = subj["id"]
        st.caption("Code and course cannot be changed after creation.")

        with st.form(f"am_subj_edit_{sid}"):
            ename = st.text_input("Subject name", value=subj["subject_name"],
                                  max_chars=120, key=f"am_subj_name_{sid}")
            etype = st.selectbox("Subject type", list(SUBJECT_TYPES),
                                 index=list(SUBJECT_TYPES).index(subj["subject_type"]),
                                 key=f"am_subj_type_{sid}")
            esem = st.number_input("Semester", min_value=1, max_value=12,
                                   value=int(subj["semester_number"]), step=1,
                                   key=f"am_subj_sem_{sid}")
            ecred = st.number_input("Credits (0 = none)", min_value=0.0,
                                    value=float(subj.get("credits") or 0.0), step=0.5,
                                    key=f"am_subj_cred_{sid}")
            if st.form_submit_button("Save changes"):
                ok, msg = run_update_subject(sid, {
                    "subject_name": ename, "subject_type": etype,
                    "semester_number": int(esem),
                    "credits": ecred if ecred else None})
                (st.success if ok else st.error)(msg)

        with st.form(f"am_subj_active_{sid}"):
            if subj.get("is_active"):
                st.caption("Deactivating hides the subject from new section mappings. Nothing is deleted.")
                if st.form_submit_button("Deactivate subject"):
                    ok, msg = run_set_subject_active(sid, False)
                    (st.success if ok else st.error)(msg)
            else:
                st.caption("This subject is inactive.")
                if st.form_submit_button("Reactivate subject"):
                    ok, msg = run_set_subject_active(sid, True)
                    (st.success if ok else st.error)(msg)
