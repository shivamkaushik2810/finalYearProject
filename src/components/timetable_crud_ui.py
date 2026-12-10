"""Timetable entries for one draft version: read, add, edit and delete (admin only)."""
import streamlit as st

from src.services import timetable_crud as crud
from src.services.timetable_validator import KINDS, PERIODS, MAX_BLOCK, Entry

DAY_NAMES = {1: "Monday", 2: "Tuesday", 3: "Wednesday", 4: "Thursday", 5: "Friday", 6: "Saturday"}


def _idx(options, value):
    return options.index(value) if value in options else 0


def _label(e):
    day = DAY_NAMES.get(e.weekday, str(e.weekday))
    end = e.period_no + e.block_len - 1
    return f"{e.section_code} · {day} P{e.period_no}-{end} · {e.subject_code or e.kind} · #{e.id}"


def _raw(e):
    return {f: getattr(e, f) for f in crud.FIELDS}


def _table(entries):
    rows = [{"Section": e.section_code, "Day": DAY_NAMES.get(e.weekday, e.weekday),
             "Period": e.period_no, "Length": e.block_len, "Kind": e.kind,
             "Subject": e.subject_code or "", "Faculty": e.faculty_code or "",
             "Room": e.room or ""}
            for e in sorted(entries, key=lambda x: (x.section_code, x.weekday, x.period_no))]
    st.dataframe(rows, hide_index=True, width="stretch")


def _fields_inputs(prefix, d=None):
    d = d or {}
    days = list(DAY_NAMES)
    periods = list(PERIODS)
    c1, c2, c3 = st.columns(3)
    weekday = c1.selectbox("Day", days, index=_idx(days, d.get("weekday")),
                           format_func=lambda i: DAY_NAMES[i], key=f"{prefix}_day")
    period = c2.selectbox("Period", periods, index=_idx(periods, d.get("period_no")),
                          key=f"{prefix}_period")
    length = c3.number_input("Length (periods)", min_value=1, max_value=MAX_BLOCK,
                             value=int(d.get("block_len") or 1), key=f"{prefix}_len")
    kind = st.selectbox("Kind", list(KINDS), index=_idx(list(KINDS), d.get("kind")),
                        key=f"{prefix}_kind")
    c4, c5 = st.columns(2)
    subject_code = c4.text_input("Subject code", value=d.get("subject_code") or "",
                                 key=f"{prefix}_scode")
    subject_name = c5.text_input("Subject name", value=d.get("subject_name") or "",
                                 key=f"{prefix}_sname")
    c6, c7 = st.columns(2)
    faculty = c6.text_input("Faculty code", value=d.get("faculty_code") or "",
                            key=f"{prefix}_fac")
    room = c7.text_input("Room", value=d.get("room") or "", key=f"{prefix}_room")
    return {"weekday": weekday, "period_no": period, "block_len": length, "kind": kind,
            "subject_code": subject_code, "subject_name": subject_name,
            "faculty_code": faculty, "room": room}


def render_timetable_crud(version_id, admin_id, actor=None):
    actor = actor or f"admin:{admin_id}"
    st.markdown("#### Classes in this version")
    try:
        status = crud.version_status(version_id)
        sections = crud.active_sections()
        entries = crud.read_entries(version_id)
    except Exception as exc:
        print(f"timetable crud load failed: {type(exc).__name__}")
        st.error("Could not load the timetable entries.")
        return

    if not sections:
        st.warning("No active sections. Add sections in Academic Master first.")
        return

    pick = st.selectbox("Show section", ["All"] + [s["section_code"] for s in sections],
                        key="tc_filter")
    _table([e for e in entries if pick == "All" or e.section_code == pick])

    if status != "draft":
        st.info(f"This version is {status}. Create a new draft to change classes.")
        return

    sec_by_code = {s["section_code"]: s for s in sections}
    tab_add, tab_edit, tab_del = st.tabs(["Add class", "Edit class", "Delete class"])

    with tab_add:
        with st.form("tc_add_form"):
            sec_code = st.selectbox("Section", list(sec_by_code), key="tc_add_sec")
            vals = _fields_inputs("tc_add")
            if st.form_submit_button("Add class", type="primary"):
                try:
                    crud.create_entry(admin_id, version_id, sec_by_code[sec_code], vals, actor)
                except crud.CrudError as exc:
                    st.error(str(exc))
                else:
                    st.toast("Class added.")
                    st.rerun()

    options = {_label(e): e for e in entries}

    with tab_edit:
        if not options:
            st.info("No classes to edit yet.")
        else:
            choice = st.selectbox("Class", list(options), key="tc_edit_pick")
            target = options[choice]
            with st.form(f"tc_edit_form_{target.id}"):
                st.caption(f"Section {target.section_code}. To move a class to another "
                           "section, delete it and add it again.")
                vals = _fields_inputs(f"tc_edit_{target.id}", _raw(target))
                if st.form_submit_button("Save changes", type="primary"):
                    try:
                        crud.update_entry(admin_id, version_id, target, vals, actor)
                    except crud.CrudError as exc:
                        st.error(str(exc))
                    else:
                        st.toast("Class updated.")
                        st.rerun()

    with tab_del:
        if not options:
            st.info("No classes to delete yet.")
        else:
            choice = st.selectbox("Class to delete", list(options), key="tc_del_pick")
            target = options[choice]
            st.write(f"Removes **{choice}** from this draft. The change is written to the change log.")
            sure = st.checkbox("I understand this removes the class from the draft",
                               key=f"tc_del_sure_{target.id}")
            if st.button("Delete class", type="primary", disabled=not sure,
                         key=f"tc_del_btn_{target.id}"):
                try:
                    crud.delete_entry(admin_id, version_id, target, actor)
                except crud.CrudError as exc:
                    st.error(str(exc))
                else:
                    st.toast("Class deleted.")
                    st.rerun()