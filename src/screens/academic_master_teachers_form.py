"""Faculty directory: create, edit and deactivate. Directory only: no passwords, no approval status."""
import streamlit as st

from src.services import am_branches_service as branches
from src.services import am_teachers_service as svc
from src.services.am_courses_service import ValidationError
from src.services.am_teachers_service import EMPLOYMENT

NO_DEPT = "No department"


def active_branches(all_branches):
    return [b for b in all_branches if b.get("is_active")]


def _call(fn, *args):
    try:
        fn(*args)
    except ValidationError as exc:
        return False, str(exc)
    except PermissionError:
        return False, "Administrator access required."
    return True, None


def run_create_teacher(data):
    ok, err = _call(svc.create_teacher, data)
    return (True, "Faculty record created.") if ok else (False, err)


def run_update_teacher(teacher_id, data):
    ok, err = _call(svc.update_teacher, teacher_id, data)
    return (True, "Faculty record updated.") if ok else (False, err)


def run_set_teacher_active(teacher_id, active):
    ok, err = _call(svc.set_teacher_active, teacher_id, active)
    if not ok:
        return False, err
    return True, ("Faculty record reactivated." if active else "Faculty record deactivated.")


def show_teacher_forms():
    with st.expander("Add or edit faculty"):
        try:
            all_branches = branches.list_branches()
            teachers = svc.list_teachers()
        except PermissionError:
            st.error("Administrator access required.")
            return

        dept_opts = {NO_DEPT: None}
        dept_opts.update({f"{b['branch_code']} - {b['branch_name']}": b["id"]
                          for b in active_branches(all_branches)})

        with st.form("am_teacher_create"):
            st.markdown("**Add a faculty record**")
            code = st.text_input("Faculty code", max_chars=20, key="am_t_new_code")
            name = st.text_input("Full name", max_chars=120, key="am_t_new_name")
            email = st.text_input("Email (optional)", max_chars=120, key="am_t_new_email")
            status = st.selectbox("Employment status", list(EMPLOYMENT), key="am_t_new_status")
            dept = st.selectbox("Department", list(dept_opts.keys()), key="am_t_new_dept")
            login = st.text_input("Login ID to link (optional, one faculty record per login)",
                                  max_chars=80, key="am_t_new_login")
            if st.form_submit_button("Add faculty record", type="primary"):
                ok, msg = run_create_teacher({
                    "faculty_code": code, "full_name": name, "email": email,
                    "employment_status": status, "department_branch_id": dept_opts[dept],
                    "legacy_teacher_id": login})
                (st.success if ok else st.error)(msg)

        if not teachers:
            st.info("No faculty records yet.")
            return

        st.markdown("**Edit a faculty record**")
        labels = {f"{t['faculty_code']} - {t['full_name']}": t for t in teachers}
        pick = st.selectbox("Faculty record", list(labels.keys()), key="am_t_pick")
        t = labels[pick]
        tid = t["id"]
        st.caption("The faculty code cannot be changed after creation. Passwords and approval are managed elsewhere.")

        with st.form(f"am_t_edit_{tid}"):
            ename = st.text_input("Full name", value=t["full_name"], max_chars=120,
                                  key=f"am_t_name_{tid}")
            eemail = st.text_input("Email", value=t.get("email") or "", max_chars=120,
                                   key=f"am_t_email_{tid}")
            estatus = st.selectbox("Employment status", list(EMPLOYMENT),
                                   index=list(EMPLOYMENT).index(t.get("employment_status") or "regular"),
                                   key=f"am_t_status_{tid}")
            current_dept = t.get("department_branch_id")
            dept_labels = list(dept_opts.keys())
            dept_index = next((i for i, k in enumerate(dept_labels)
                               if dept_opts[k] == current_dept), 0)
            edept = st.selectbox("Department", dept_labels, index=dept_index,
                                 key=f"am_t_dept_{tid}")
            elogin = st.text_input("Linked login ID", value=t.get("legacy_teacher_id") or "",
                                   max_chars=80, key=f"am_t_login_{tid}")
            if st.form_submit_button("Save changes"):
                ok, msg = run_update_teacher(tid, {
                    "full_name": ename, "email": eemail, "employment_status": estatus,
                    "department_branch_id": dept_opts[edept], "legacy_teacher_id": elogin})
                (st.success if ok else st.error)(msg)

        with st.form(f"am_t_active_{tid}"):
            if t.get("is_active"):
                st.caption("Deactivating removes the faculty record from new assignments. Nothing is deleted.")
                if st.form_submit_button("Deactivate faculty record"):
                    ok, msg = run_set_teacher_active(tid, False)
                    (st.success if ok else st.error)(msg)
            else:
                st.caption("This faculty record is inactive.")
                if st.form_submit_button("Reactivate faculty record"):
                    ok, msg = run_set_teacher_active(tid, True)
                    (st.success if ok else st.error)(msg)
