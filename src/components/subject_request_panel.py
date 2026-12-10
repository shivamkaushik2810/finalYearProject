import streamlit as st

from src.services import am_sections_service as sections
from src.services import subject_request_admin_service as svc
from src.services.subject_request_admin_service import SUBJECT_TYPES
from src.services.subject_request_service import RequestError

@st.fragment(run_every=5)
def show_subject_request_panel():
    st.subheader("Teacher subject requests")
    try:
        pending = svc.list_pending()
        secs = [s for s in sections.list_sections() if s.get("is_active", True)]
    except PermissionError:
        st.error("Administrator access required.")
        return
    if not pending:
        st.info("No pending requests.")
        return
    if not secs:
        st.warning("Create an academic session, year, branch and section first. Approval needs one.")
        return

    labels = {f"{s.get('section_code')} · semester {s.get('semester_number')} · {str(s['id'])[:8]}": s
              for s in secs}
    for req in pending:
        rid = req["id"]
        with st.container(border=True):
            st.write(f"**{req['subject_code']} · {req['subject_name']}**")
            st.caption(f"{req.get('course_name')} · Year {req.get('year')} · "
                       f"Section {req.get('section')} (as requested by the teacher)")
            pick = st.selectbox("Section to assign", list(labels), key=f"sr_sec_{rid}")
            sec = labels[pick]
            c1, c2, c3 = st.columns(3)
            semester = c1.number_input("Semester", 1, 12, int(sec.get("semester_number") or 1),
                                       key=f"sr_sem_{rid}")
            stype = c2.selectbox("Type", list(SUBJECT_TYPES), key=f"sr_typ_{rid}")
            credits = c3.number_input("Credits (optional)", min_value=0.0, value=0.0, step=0.5,
                                      key=f"sr_cr_{rid}")
            periods = st.number_input("Weekly periods", 0, 30, 4, key=f"sr_per_{rid}")
            if st.button("Approve", type="primary", key=f"sr_ok_{rid}"):
                try:
                    svc.approve_request(rid, sec["id"], semester, stype, credits or None, periods)
                    st.toast("Approved. The subject is now live for the teacher.")
                    st.rerun()
                except RequestError as e:
                    st.error(str(e))
            note = st.text_input("Reason if rejecting", key=f"sr_note_{rid}")
            if st.button("Reject", key=f"sr_no_{rid}"):
                try:
                    svc.reject_request(rid, note)
                    st.toast("Request rejected.")
                    st.rerun()
                except RequestError as e:
                    st.error(str(e))