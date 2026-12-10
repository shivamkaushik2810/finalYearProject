"""Sections for one session: summary, status banner and create action. The session is chosen by the caller."""
import streamlit as st

from src.services import am_section_generator as gen
from src.services.am_courses_service import ValidationError


@st.cache_data(ttl=10, show_spinner=False)
def _preview(session_id):
    return gen.preview_session(session_id)


def _summary(rows):
    """One line per course, branch, year and semester, with counts of existing and new sections."""
    out = {}
    for r in rows:
        key = (r["course_code"], r["branch_code"], r["year_number"], r["semester_number"])
        d = out.setdefault(key, {"Existing": 0, "To create": 0, "codes": []})
        d["Existing" if r["status"] == "Already exists" else "To create"] += 1
        d["codes"].append(r["section_code"])
    return out


def show_section_generator(session):
    flash = st.session_state.pop("gen_flash", None)
    if flash:
        st.success(flash)

    st.caption("Creates the planned sections for every active course and branch in this session. "
               "Existing sections are never changed.")

    try:
        rows = _preview(session["id"])
    except ValidationError as exc:
        st.error(str(exc))
        return
    except PermissionError:
        st.error("Administrator access required.")
        return

    if not rows:
        st.info("No course has a section plan yet, or no active branch exists.")
        return

    creates = [r for r in rows if r["status"] == "Create"]
    summary = _summary(rows)
    is_current = bool(session.get("is_current"))

    if not creates:
        st.success(f"All {len(rows)} planned sections already exist in {session['session_code']}. "
                   "Nothing to create.")
    else:
        st.info(f"{len(creates)} section(s) will be created in {session['session_code']}.")

    st.dataframe(
        [{"Course": k[0], "Branch": k[1], "Year": k[2], "Semester": k[3],
          "Sections": len(v["codes"]), "Existing": v["Existing"], "To create": v["To create"],
          "Codes": ", ".join(sorted(v["codes"]))}
         for k, v in sorted(summary.items())],
        hide_index=True, width="stretch")

    if not creates:
        return

    confirmed = st.checkbox("I have checked this list", key="gen_confirm")

    typed_ok = True
    if is_current:
        st.warning("This is the current session. New sections will appear in registration "
                   "and subject screens straight away.")
        typed = st.text_input(f"Type {session['session_code']} to confirm", key="gen_type_confirm")
        typed_ok = typed.strip() == session["session_code"]

    if st.button(f"Create {len(creates)} section(s)", type="primary",
                 disabled=not (confirmed and typed_ok), key="gen_save"):
        try:
            count = gen.save_session(session["id"], rows)
        except ValidationError as exc:
            st.error(str(exc))
        else:
            st.cache_data.clear()
            st.session_state["gen_flash"] = (
                f"Created {count} section(s) in {session['session_code']}. Existing sections were not changed.")
            st.rerun()