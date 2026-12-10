"""Teacher: request an edit or delete. Admin: approve or reject requests.
The teacher buttons run as a fragment, so a click refreshes only this card, not the whole page."""
import streamlit as st

from src.services import subject_change_service as svc


@st.fragment(run_every=10)
def subject_change_buttons(sub, teacher_id):
    sid = str(sub["subject_id"])
    try:
        pending = svc.pending_for_subject(sid)
    except Exception as exc:
        print(f"pending check failed: {type(exc).__name__}")
        st.caption("Change requests are not available right now.")
        return
    if pending:
        kind = "edit" if pending["request_type"] == "edit" else "delete"
        st.info(f"A {kind} request for this subject is waiting for admin approval.")
        return

    with st.expander("Edit or delete (needs admin approval)"):
        t_edit, t_del = st.tabs(["Request edit", "Request delete"])
        with t_edit:
            code = st.text_input("New subject code", value=sub.get("subject_code") or "",
                                 max_chars=20, key=f"sc_code_{sid}")
            name = st.text_input("New subject name", value=sub.get("name") or "",
                                 max_chars=120, key=f"sc_name_{sid}")
            reason = st.text_area("Reason", key=f"sc_reason_{sid}")
            if st.button("Send edit request", key=f"sc_send_edit_{sid}", type="primary"):
                try:
                    svc.request_edit(teacher_id, sid, code, name, reason)
                except svc.ChangeError as exc:
                    st.error(str(exc))
                else:
                    st.success("Edit request sent to the admin.")
                    st.rerun(scope="fragment")
        with t_del:
            counts = svc.impact(sid)
            st.warning(
                f"If the admin approves, this subject and its data are permanently deleted: "
                f"{counts['attendance']} attendance record(s), {counts['marks']} mark(s), "
                "enrolments, timetable slots and leave requests. This cannot be undone.")
            reason_d = st.text_area("Reason for deleting", key=f"sc_reason_del_{sid}")
            sure = st.checkbox("I understand the data will be deleted if approved",
                               key=f"sc_sure_{sid}")
            if st.button("Send delete request", key=f"sc_send_del_{sid}",
                         disabled=not sure, type="primary"):
                try:
                    svc.request_delete(teacher_id, sid, reason_d)
                except svc.ChangeError as exc:
                    st.error(str(exc))
                else:
                    st.success("Delete request sent to the admin.")
                    st.rerun(scope="fragment")

@st.fragment(run_every=5)
def show_subject_change_panel():
    st.subheader("Subject change requests")
    try:
        rows = svc.list_pending()
    except PermissionError:
        st.error("Administrator access required.")
        return
    except Exception as exc:
        print(f"list changes failed: {type(exc).__name__}")
        st.error("Could not load change requests.")
        return
    if not rows:
        st.info("No subject change requests waiting.")
        return
    for r in rows:
        snap = r.get("snapshot") or {}
        imp = snap.get("impact") or {}
        with st.container(border=True):
            if r["request_type"] == "edit":
                st.write(f"**Edit** {snap.get('subject_code')} → "
                         f"{r.get('new_subject_code') or snap.get('subject_code')} · "
                         f"{r.get('new_subject_name') or snap.get('name')}")
            else:
                st.write(f"**Delete** {snap.get('name')} ({snap.get('subject_code')})")
                st.error(f"Approving erases {imp.get('attendance', 0)} attendance record(s) and "
                         f"{imp.get('marks', 0)} mark(s) permanently.")
            st.caption(f"Reason: {r.get('reason')}")
            note = st.text_input("Note (required to reject)", key=f"sca_note_{r['id']}")
            c1, c2 = st.columns(2)
            if c1.button("Approve", key=f"sca_ok_{r['id']}", type="primary"):
                try:
                    res = svc.approve(r["id"])
                except svc.ChangeError as exc:
                    st.error(str(exc))
                else:
                    st.success(f"Approved. {res}")
                    st.rerun()
            if c2.button("Reject", key=f"sca_no_{r['id']}"):
                try:
                    svc.reject(r["id"], note)
                except svc.ChangeError as exc:
                    st.error(str(exc))
                else:
                    st.rerun()