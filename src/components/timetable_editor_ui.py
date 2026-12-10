"""Admin timetable editor, redesigned: a weekly grid, one side panel to add or change a class,
and a Versions view for drafts and going live. Uses the existing timetable services."""
import html

import streamlit as st

from src.database.config import supabase
from src.services import published_timetable as pt
from src.services import timetable_blank as tb
from src.services import timetable_draft as td
from src.services import timetable_service as svc
from src.services.faculty_codes import code_names
from src.services.timetable_validator import KINDS, PERIODS
from src.components.timetable_crud_ui import render_timetable_crud


DAYS = [1, 2, 3, 4, 5, 6]
DAY_NAME = {1: "Monday", 2: "Tuesday", 3: "Wednesday", 4: "Thursday", 5: "Friday", 6: "Saturday"}
DAY_SHORT = {1: "Mon", 2: "Tue", 3: "Wed", 4: "Thu", 5: "Fri", 6: "Sat"}
LUNCH_AFTER = 5
NO_TEACHER = "No teacher"
KIND_STYLE = {
    "theory": ("#E0E7FF", "#3730A3", "Theory"),
    "lab": ("#FFEDD5", "#9A3412", "Lab"),
    "training": ("#FEF9C3", "#854D0E", "Training"),
    "activity": ("#DCFCE7", "#166534", "Activity"),
}
FIELDS = ("weekday", "period_no", "block_len", "kind", "subject_code",
          "subject_name", "faculty_code", "room")

CSS = """
<style>
.tt-title{font-size:2rem;font-weight:700;color:#1E1B4B;line-height:1.1}
.tt-sub{color:#64748B;font-size:.95rem;margin:4px 0 18px}
.tt-stat{background:#fff;border:1px solid #E2E8F0;border-radius:14px;padding:14px 16px}
.tt-stat-v{font-size:1.5rem;font-weight:650;color:#1E1B4B}
.tt-stat-l{color:#64748B;font-size:.85rem}
.tt-grid{width:100%;border-collapse:separate;border-spacing:0;font-size:.85rem;background:#fff;
  border-radius:12px;overflow:hidden;border:1px solid #E2E8F0}
.tt-grid th{background:#F8FAFC;color:#334155;padding:10px 8px;font-weight:600;
  border-bottom:1px solid #E2E8F0;text-align:center}
.tt-grid td{border-bottom:1px solid #EEF2F7;border-right:1px solid #EEF2F7;padding:8px 6px;
  text-align:center;vertical-align:middle;min-width:100px;height:60px}
.tt-time{background:#F8FAFC;color:#475569;font-size:.78rem;white-space:nowrap}
.tt-lunch td{background:#F1F5F9;color:#475569;font-weight:600;letter-spacing:.04em}
.tt-cell small{color:#475569}
.tt-legend{margin:10px 0 6px;font-size:.82rem;color:#475569}
.tt-dot{display:inline-block;width:10px;height:10px;border-radius:50%;margin:0 6px 0 14px}
</style>
"""


def _values(e):
    return {k: getattr(e, k) for k in FIELDS}


def _actor(admin_id):
    return (st.session_state.get("admin_data") or {}).get("username") or str(admin_id)


def _versions():
    return (supabase.table("timetable_versions").select("id,label,status,created_at")
            .order("id", desc=True).execute().data or [])


def _stat(value, label):
    return (f'<div class="tt-stat"><div class="tt-stat-v">{html.escape(str(value))}</div>'
            f'<div class="tt-stat-l">{html.escape(label)}</div></div>')


def _legend():
    dots = "".join(f'<span class="tt-dot" style="background:{KIND_STYLE[k][1]}"></span>{KIND_STYLE[k][2]}'
                   for k in KIND_STYLE)
    return f'<div class="tt-legend">{dots}</div>'


def _grid_html(entries, section, slots):
    starts, covered = {}, set()
    for e in entries:
        if e.section_code != section:
            continue
        starts[(e.weekday, e.period_no)] = e
        for k in range(1, e.block_len):
            covered.add((e.weekday, e.period_no + k))

    head = "".join(f"<th>{DAY_NAME[d]}</th>" for d in DAYS)
    out = [f'<table class="tt-grid"><thead><tr><th>Time</th>{head}</tr></thead><tbody>']
    for p in PERIODS:
        slot = html.escape(slots.get(p, ""))
        out.append(f'<tr><td class="tt-time">P{p}<br>{slot}</td>')
        for d in DAYS:
            if (d, p) in covered:
                continue
            e = starts.get((d, p))
            if e is None:
                out.append("<td></td>")
                continue
            bg, fg, kind_label = KIND_STYLE.get(e.kind, ("#F1F5F9", "#334155", e.kind))
            span = f' rowspan="{e.block_len}"' if e.block_len > 1 else ""
            title = html.escape(e.subject_code or kind_label)
            name = html.escape(e.subject_name or "")
            meta = html.escape(" · ".join(x for x in [e.faculty_code, e.room] if x))
            out.append(f'<td{span} style="background:{bg};color:{fg}"><div class="tt-cell">'
                       f'<b>{title}</b><br><small>{name}</small><br><small>{meta}</small></div></td>')
        out.append("</tr>")
        if p == LUNCH_AFTER:
            out.append(f'<tr class="tt-lunch"><td class="tt-time">Lunch</td>'
                       f'<td colspan="{len(DAYS)}">Lunch break</td></tr>')
    out.append("</tbody></table>")
    return "".join(out)


def _pick_version(versions):
    choices = [v for v in versions if v["status"] in ("draft", "published")]
    if not choices:
        return None
    by_id = {v["id"]: v for v in choices}
    if st.session_state.get("tt_version") not in by_id:
        st.session_state.pop("tt_version", None)
    return by_id[st.selectbox(
        "Version", list(by_id), key="tt_version",
        format_func=lambda i: f"{by_id[i]['label']}  ·  {'LIVE' if by_id[i]['status'] == 'published' else 'draft'}")]


def _class_panel(admin_id, vid, entries, sec_codes, sec_ids, slots, default_section):
    mode = st.radio("Action", ["Add class", "Change class"], horizontal=True,
                    label_visibility="collapsed", key=f"tt_mode_{vid}")
    cur = None
    if mode == "Change class":
        if not entries:
            st.info("There are no classes to change yet.")
            return
        ordered = sorted(entries, key=lambda e: (e.section_code, e.weekday, e.period_no))
        labels = {f"{e.section_code} · {DAY_SHORT[e.weekday]} P{e.period_no} · "
                  f"{e.subject_code or e.kind}": e for e in ordered}
        cur = labels[st.selectbox("Class", list(labels), key=f"tt_pick_{vid}")]

    teachers = [NO_TEACHER] + sorted(code_names())
    if cur and cur.faculty_code and cur.faculty_code not in teachers:
        teachers.append(cur.faculty_code)

    def v(attr, default=""):
        return (getattr(cur, attr) or default) if cur else default

    k = str(cur.id) if cur else "new"
    with st.form(f"tt_form_{vid}_{k}"):
        c1, c2 = st.columns(2)
        if not sec_codes:
            st.info("No sections are available for the timetable yet. Add sections in Academic Master first.")
            return
        base = cur.section_code if cur else (default_section or sec_codes[0])
        section = c1.selectbox("Section", sec_codes, index=sec_codes.index(base) if base in sec_codes else 0,
                               disabled=cur is not None, key=f"tt_f_sec_{k}")
        day = c2.selectbox("Day", DAYS, index=DAYS.index(cur.weekday) if cur else 0,
                           format_func=DAY_NAME.get, key=f"tt_f_day_{k}")
        c3, c4 = st.columns(2)
        period = c3.selectbox("Start period", PERIODS, index=PERIODS.index(cur.period_no) if cur else 0,
                              format_func=lambda p: f"P{p} · {slots.get(p, '')}", key=f"tt_f_p_{k}")
        block = c4.number_input("Periods long", min_value=1, max_value=4,
                                value=cur.block_len if cur else 1, key=f"tt_f_b_{k}")
        c5, c6 = st.columns(2)
        kind = c5.selectbox("Kind", list(KINDS), index=list(KINDS).index(cur.kind) if cur else 0,
                            key=f"tt_f_k_{k}")
        teacher = c6.selectbox("Teacher", teachers,
                               index=teachers.index(cur.faculty_code) if cur and cur.faculty_code else 0,
                               key=f"tt_f_t_{k}")
        code = st.text_input("Subject code", value=v("subject_code"), key=f"tt_f_sc_{k}")
        name = st.text_input("Subject name", value=v("subject_name"), key=f"tt_f_sn_{k}")
        room = st.text_input("Room (optional)", value=v("room"), key=f"tt_f_r_{k}")
        save = st.form_submit_button("Save class", type="primary", width="stretch")

    if not save:
        return

    fields = {
        "weekday": int(day), "period_no": int(period), "block_len": int(block), "kind": kind,
        "subject_code": code.strip() or None, "subject_name": name.strip() or None,
        "faculty_code": None if teacher == NO_TEACHER else teacher, "room": room.strip() or None,
    }
    if cur is None:
        try:
            tb.add_entry(_actor(admin_id), vid, {**fields, "section_id": sec_ids[section]})
        except td.DraftError as exc:
            st.error(str(exc))
            return
        st.toast(f"Added {section} · {DAY_NAME[fields['weekday']]} P{fields['period_no']}.")
        st.rerun()

    _, errors = svc.check_change(admin_id, vid, cur.id, fields)
    if errors:
        st.error("Not saved:\n\n- " + "\n- ".join(errors))
        return
    res = svc.apply_change(admin_id, vid, cur.id, fields, _actor(admin_id), expected=_values(cur))
    if res["ok"]:
        st.toast("Saved.")
        st.rerun()
    st.error("Not saved. Someone may have changed this class. Choose it again.\n\n- "
             + "\n- ".join(res["errors"]))


def _versions_view(admin_id, working, live, versions):
    st.markdown("**Create a draft**")
    st.caption("A draft is private. Students and teachers see it only after you make it live.")
    name = st.text_input("Name for the new draft", key="tt_new_name").strip()
    c1, c2 = st.columns(2)
    if c1.button("Copy the live timetable", type="primary", disabled=live is None, width="stretch"):
        try:
            td.create_draft(admin_id, live["id"], name)
        except td.DraftError as exc:
            st.error(str(exc))
        else:
            st.toast("Draft created.")
            st.rerun()
    if c2.button("Start an empty draft", width="stretch"):
        try:
            tb.create_blank_version(_actor(admin_id), name)
        except td.DraftError as exc:
            st.error(str(exc))
        else:
            st.toast("Empty draft created.")
            st.rerun()

    st.divider()
    st.markdown("**Make a draft live**")
    if working["status"] == "published":
        st.info(f"'{working['label']}' is already the live timetable.")
    else:
        st.warning("Making this live replaces the current timetable for students and teachers at once. "
                   "The old one is archived, not deleted.")
        ok = st.checkbox(f"I have checked '{working['label']}'", key="tt_live_ok")
        if st.button("Make live", type="primary", disabled=not ok, width="stretch"):
            try:
                pt.publish_version(admin_id, working["id"])
            except pt.PublishError as exc:
                st.error(str(exc))
            else:
                st.toast(f"'{working['label']}' is now live.")
                st.rerun()

    st.divider()
    st.markdown("**All versions**")
    st.dataframe([{"Name": v["label"], "Status": "LIVE" if v["status"] == "published" else v["status"],
                   "Created": str(v["created_at"])[:16]} for v in versions],
                 hide_index=True, width="stretch")


def show_timetable_editor():
    admin_id = (st.session_state.get("admin_data") or {}).get("id")
    try:
        svc.require_admin(admin_id)
    except PermissionError as exc:
        st.error(str(exc))
        return

    st.markdown(CSS, unsafe_allow_html=True)
    st.markdown('<div class="tt-title">Timetable</div>'
                '<div class="tt-sub">Manage and view class schedule across all sections.</div>',
                unsafe_allow_html=True)

    versions = _versions()
    working = _pick_version(versions)
    if working is None:
        st.info("No timetable version exists yet.")
        return

    live = pt.published_version()
    entries = svc.load_entries(working["id"])
    sections = tb.list_sections()
    sec_codes = [s["code"] for s in sections]
    sec_ids = {s["code"]: s["id"] for s in sections}
    slots = svc.list_period_slots()

    cols = st.columns(4)
    cols[0].markdown(_stat(len(entries), "Classes in this version"), unsafe_allow_html=True)
    cols[1].markdown(_stat(len(sec_codes), "Active sections"), unsafe_allow_html=True)
    cols[2].markdown(_stat(len(PERIODS), "Periods per day"), unsafe_allow_html=True)
    cols[3].markdown(_stat("LIVE" if working["status"] == "published" else "Draft", "Status"),
                     unsafe_allow_html=True)
    st.write("")

    view = st.segmented_control("View", ["Weekly view", "Versions"], default="Weekly view",
                                key="tt_view", label_visibility="collapsed") or "Weekly view"
    if view == "Versions":
        _versions_view(admin_id, working, live, versions)
        return

    if working["status"] == "published":
        st.warning("You are editing the LIVE timetable. Students and teachers see each change at once.")

    section = st.selectbox("Section", sec_codes, key="tt_section") if sec_codes else None
    st.markdown(_legend(), unsafe_allow_html=True)
    if section:
        st.markdown(f'<div style="overflow-x:auto">{_grid_html(entries, section, slots)}</div>',
                    unsafe_allow_html=True)
    else:
        st.info("No active sections. Create sections in Academic master first.")

        st.write("")
    render_timetable_crud(working["id"], admin_id)