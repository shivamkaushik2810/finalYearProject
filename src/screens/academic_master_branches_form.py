"""Create, edit and deactivate branches. Branches are chosen through a course dropdown."""
import streamlit as st

from src.services import am_branches_service as svc
from src.services import am_courses_service as courses
from src.services.am_courses_service import ValidationError


def branches_for_course(all_branches, course_id):
    """Dependent dropdown: only the branches that belong to the chosen course."""
    return [b for b in all_branches if str(b.get("course_id")) == str(course_id)]


def _call(fn, *args):
    try:
        fn(*args)
    except ValidationError as exc:
        return False, str(exc)
    except PermissionError:
        return False, "Administrator access required."
    return True, None


def run_create_branch(data):
    ok, err = _call(svc.create_branch, data)
    return (True, "Branch created.") if ok else (False, err)


def run_update_branch(branch_id, data):
    ok, err = _call(svc.update_branch, branch_id, data)
    return (True, "Branch updated.") if ok else (False, err)


def run_set_branch_active(branch_id, active):
    ok, err = _call(svc.set_branch_active, branch_id, active)
    if not ok:
        return False, err
    return True, ("Branch reactivated." if active else "Branch deactivated.")


def show_branch_forms():
    with st.expander("Add or edit a branch"):
        try:
            course_list = courses.list_courses()
            all_branches = svc.list_branches()
        except PermissionError:
            st.error("Administrator access required.")
            return
        if not course_list:
            st.info("Add a course first.")
            return

        labels = {f"{c['course_code']} - {c['course_name']}": c for c in course_list}
        pick = st.selectbox("Course", list(labels.keys()), key="am_branch_course")
        course = labels[pick]
        cid = course["id"]
        if not course.get("is_active"):
            st.caption("This course is inactive, so no branches can be added to it.")

        with st.form("am_branch_create"):
            st.markdown("**Add a branch to this course**")
            code = st.text_input("Branch code", max_chars=20, key="am_branch_new_code")
            name = st.text_input("Branch name", max_chars=120, key="am_branch_new_name")
            if st.form_submit_button("Add branch", type="primary"):
                ok, msg = run_create_branch({"course_id": cid, "branch_code": code,
                                             "branch_name": name})
                (st.success if ok else st.error)(msg)

        course_branches = branches_for_course(all_branches, cid)
        if not course_branches:
            st.info("No branches for this course yet.")
            return

        st.markdown("**Edit a branch**")
        blabels = {f"{b['branch_code']} - {b['branch_name']}": b for b in course_branches}
        bpick = st.selectbox("Branch", list(blabels.keys()), key="am_branch_pick")
        branch = blabels[bpick]
        bid = branch["id"]

        with st.form(f"am_branch_edit_{bid}"):
            ename = st.text_input("Branch name", value=branch["branch_name"],
                                  max_chars=120, key=f"am_branch_name_{bid}")
            st.caption("The branch code cannot be changed after creation.")
            if st.form_submit_button("Save changes"):
                ok, msg = run_update_branch(bid, {"branch_name": ename})
                (st.success if ok else st.error)(msg)

        with st.form(f"am_branch_active_{bid}"):
            if branch.get("is_active"):
                st.caption("Deactivating hides the branch from new subjects and sections. Nothing is deleted.")
                if st.form_submit_button("Deactivate branch"):
                    ok, msg = run_set_branch_active(bid, False)
                    (st.success if ok else st.error)(msg)
            else:
                st.caption("This branch is inactive.")
                if st.form_submit_button("Reactivate branch"):
                    ok, msg = run_set_branch_active(bid, True)
                    (st.success if ok else st.error)(msg)
