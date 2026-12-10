"""Academic Master: Sessions. Create and edit session codes and dates."""
import streamlit as st

from src.services import am_sessions_service as svc
from src.services.am_courses_service import ValidationError

STATUS_ICON = {"Current": "🟢", "Upcoming": "🔵", "Completed": "⚪", "In period (not current)": "🟠"}


def show_sessions_panel(writes):
    try:
        rows = svc.list_sessions_view()
    except PermissionError:
        st.error("Administrator access required.")
        return
    except Exception as exc:
        print(f"sessions load failed: {type(exc).__name__}")
        st.error("Could not load sessions.")
        return

    if rows:
        st.dataframe(
            [{"Session": r["session_code"], "Start": r["start_date"], "End": r["end_date"],
              "Status": f"{STATUS_ICON.get(r['status'], '')} {r['status']}"} for r in rows],
            hide_index=True, width="stretch")
        if any("not current" in r["status"] for r in rows):
            st.warning("A session covers today's date but is not current. Check the dates or switch the current session.")
    else:
        st.info("No sessions yet.")

    if not writes:
        st.caption("Read-only. Set AM_WRITES_ENABLED=1 to edit sessions.")
        return

    with st.expander("Add a session"):
        with st.form("sess_add"):
            code = st.text_input("Session code", placeholder="2027-28", max_chars=7)
            c1, c2 = st.columns(2)
            start = c1.date_input("Start date", value=None)
            end = c2.date_input("End date", value=None)
            if st.form_submit_button("Add session", type="primary"):
                try:
                    svc.create_session(code, start, end)
                except ValidationError as exc:
                    st.error(str(exc))
                else:
                    st.success("Session added.")
                    st.rerun()

    if rows:
        st.markdown("**Edit a session**")
        labels = {r["id"]: f"{r['session_code']} ({r['status']})" for r in rows}
        pick = st.selectbox("Session", list(labels), format_func=lambda i: labels[i], key="sess_pick")
        cur = next(r for r in rows if r["id"] == pick)
        locked = bool(cur["is_current"])
        if locked:
            st.info("This is the current session. Its code and start date are locked. You can change the end date.")
        with st.form(f"sess_edit_{pick}"):
            code = st.text_input("Session code", value=cur["session_code"], max_chars=7, disabled=locked)
            c1, c2 = st.columns(2)
            start = c1.date_input("Start date", value=cur["start"], disabled=locked)
            end = c2.date_input("End date", value=cur["end"])
            if st.form_submit_button("Save changes", type="primary"):
                try:
                    svc.update_session(pick, code, start, end)
                except ValidationError as exc:
                    st.error(str(exc))
                else:
                    st.success("Session saved.")
                    st.rerun()