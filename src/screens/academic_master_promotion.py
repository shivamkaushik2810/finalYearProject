"""Promotion wizard: history and rollback, then preview, assign, confirm and commit.
Refuses to run until the database functions are installed."""
import streamlit as st

from src.services import am_sections_setup as setup
from src.services import promotion_service as svc
from src.services.am_courses_service import ValidationError

STEPS = ["Choose sessions", "Preview", "Assign sections", "Confirm", "Done"]


def _step_bar(current):
    labels = [f"{'✓' if i < current else ('▶' if i == current else '·')} {s}" for i, s in enumerate(STEPS)]
    st.caption("  →  ".join(labels))


def _history():
    try:
        rows = svc.batches()
    except ValidationError as exc:
        st.error(str(exc))
        return
    if not rows:
        st.caption("No promotions have been committed yet.")
        return
    with st.expander(f"Promotion history ({len(rows)})"):
        st.dataframe([{"Batch": str(r["batch_id"]), "When": r["committed_at"], "By": r["actor"],
                       "Status": "Rolled back" if r["rolled_back"] else "Active"}
                      for r in rows], hide_index=True, width="stretch")
        active = [r for r in rows if not r["rolled_back"]]
        if not active:
            return
        st.markdown("**Roll back a batch**")
        st.warning("Rollback restores each student's previous section, year and active flag, and makes "
                   "the previous session current again. It is refused if any attendance was recorded "
                   "after the promotion.")
        pick = st.selectbox("Batch", [str(r["batch_id"]) for r in active], key="promo_rb_pick")
        typed = st.text_input("Type ROLLBACK to confirm", key="promo_rb_type")
        if st.button("Roll back this batch", type="primary", key="promo_rb_btn",
                     disabled=typed.strip() != "ROLLBACK"):
            try:
                res = svc.rollback(pick, st.session_state["admin_data"]["id"])
            except ValidationError as exc:
                st.error(str(exc))
            else:
                st.cache_data.clear()
                st.success(f"Rolled back. Students restored: {(res or {}).get('restored', '?')}.")
                st.rerun()


def show_promotion_wizard():
    if not svc.function_installed():
        st.warning("Promotion is not set up in the database yet. Install promotion_preview, "
                   "promotion_commit and promotion_rollback first.")
        return

    _history()

    step = st.session_state.get("promo_step", 0)
    _step_bar(step)

    sessions = setup.list_sessions()
    current = next((s for s in sessions if s.get("is_current")), None)
    if not current:
        st.error("No current session is set.")
        return

    if step == 0:
        target = st.selectbox(
            "Session to promote into", [s for s in sessions if not s.get("is_current")],
            format_func=lambda s: s["session_code"], key="promo_target")
        st.info(f"Promoting from **{current['session_code']}** (current) into **{target['session_code']}**.")
        if st.button("Next: preview", type="primary", key="promo_next0"):
            st.session_state["promo_to"] = target["id"]
            st.session_state["promo_from"] = current["id"]
            st.session_state["promo_to_code"] = target["session_code"]
            st.session_state["promo_step"] = 1
            st.rerun()
        return

    from_id = st.session_state.get("promo_from")
    to_id = st.session_state.get("promo_to")

    if step == 1:
        try:
            rows = svc.preview(from_id, to_id)
        except ValidationError as exc:
            st.error(str(exc))
            return
        counts = {}
        for r in rows:
            counts[r["action"]] = counts.get(r["action"], 0) + 1
        st.write(f"Promote: **{counts.get('promote', 0)}**  ·  Graduate: **{counts.get('graduate', 0)}**")
        if not rows:
            st.info("No active students are in the current session to promote. "
                    "Register students first, then come back to this page.")
        st.dataframe([{"Roll": r["roll_no"], "Name": r["name"], "Year now": r["current_year_number"],
                       "Section now": r["current_section_code"], "Action": r["action"],
                       "Next year": r["next_year_number"]} for r in rows],
                     hide_index=True, width="stretch")
        st.session_state["promo_rows"] = rows
        c1, c2 = st.columns(2)
        if c1.button("Back", key="promo_back1"):
            st.session_state["promo_step"] = 0
            st.rerun()
        if c2.button("Next: assign sections", type="primary", key="promo_next1", disabled=not rows):
            st.session_state["promo_step"] = 2
            st.rerun()
        return

    if step == 2:
        rows = st.session_state.get("promo_rows", [])
        promote = [r for r in rows if r["action"] == "promote"]
        secs = svc.target_sections(to_id)
        sec_by_year = {}
        for s in secs:
            sec_by_year.setdefault(s["academic_year_id"], []).append(s)
        st.caption("Pick the new section for each student. Graduates are not listed; they are marked inactive.")
        choices = {}
        for r in promote:
            opts = sec_by_year.get(r["next_year_id"], [])
            if not opts:
                st.warning(f"No section exists for {r['roll_no']} in Year {r['next_year_number']}.")
                continue
            labels = {str(s["id"]): s["section_code"] for s in opts}
            pick = st.selectbox(f"{r['roll_no']} · {r['name']} → Year {r['next_year_number']}",
                                list(labels), format_func=lambda i: labels[i],
                                key=f"promo_pick_{r['student_id']}")
            choices[str(r["student_id"])] = pick
        st.session_state["promo_choices"] = choices
        c1, c2 = st.columns(2)
        if c1.button("Back", key="promo_back2"):
            st.session_state["promo_step"] = 1
            st.rerun()
        ready = len(choices) == len(promote) and len(promote) > 0
        if c2.button("Next: confirm", type="primary", key="promo_next2", disabled=not ready):
            st.session_state["promo_step"] = 3
            st.rerun()
        return

    if step == 3:
        choices = st.session_state.get("promo_choices", {})
        rows = st.session_state.get("promo_rows", [])
        promote = [r for r in rows if r["action"] == "promote"]
        grads = [r for r in rows if r["action"] == "graduate"]
        st.warning(f"This will move {len(promote)} student(s) to the new session, mark "
                   f"{len(grads)} graduate(s) inactive, and make "
                   f"{st.session_state.get('promo_to_code', 'the new session')} "
                   "the current session. Attendance and history are kept.")
        typed = st.text_input("Type CONFIRM to proceed", key="promo_type")
        c1, c2 = st.columns(2)
        if c1.button("Back", key="promo_back3"):
            st.session_state["promo_step"] = 2
            st.rerun()
        if c2.button("Commit promotion", type="primary", key="promo_commit",
                     disabled=typed.strip() != "CONFIRM"):
            assignments = [{"student_id": k, "section_id": v} for k, v in choices.items()]
            try:
                res = svc.commit(from_id, to_id, assignments, st.session_state["admin_data"]["id"])
            except ValidationError as exc:
                st.error(str(exc))
                return
            st.session_state["promo_batch"] = (res or {}).get("batch_id")
            st.session_state["promo_step"] = 4
            st.cache_data.clear()
            st.rerun()
        return

    if step == 4:
        st.success("Promotion committed and the new session is now current.")
        st.caption(f"Batch id: {st.session_state.get('promo_batch')}  (keep this for rollback)")
        if st.button("Start again", key="promo_restart"):
            for k in list(st.session_state.keys()):
                if k.startswith("promo_"):
                    st.session_state.pop(k, None)
            st.rerun()