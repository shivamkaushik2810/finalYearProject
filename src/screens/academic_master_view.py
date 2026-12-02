"""Read-only Academic master view. Writes come in Phase 4 step 2."""
import os

import pandas as pd
import streamlit as st

from src.screens.academic_master_branches_form import show_branch_forms
from src.screens.academic_master_subjects_form import show_subject_forms
from src.screens.academic_master_teachers_form import show_teacher_forms
from src.screens.academic_master_courses_form import show_course_forms
from src.screens.academic_master_assignments_form import show_assignment_forms
from src.screens.academic_master_eligibility_form import show_eligibility_forms
from src.services import am_courses_service as courses
from src.services import am_years_service as years
from src.services import am_branches_service as branches
from src.services import am_sections_service as sections
from src.services import am_subjects_service as subjects
from src.services import am_teachers_service as teachers
from src.services import am_eligibility_service as eligibility
from src.services import am_assignments_service as assignments

def writes_enabled():
    """Forms are shown only when AM_WRITES_ENABLED is 1. Default is read-only."""
    return os.environ.get("AM_WRITES_ENABLED", "0").strip() == "1"


VIEWS = {
    "Courses": courses.list_courses,
    "Branches": branches.list_branches,
    "Academic years": years.list_years,
    "Sections": sections.list_sections,
    "Subjects": subjects.list_subjects,
    "Faculty directory": teachers.list_teachers,
    "Teacher eligibility": eligibility.list_eligibility,
    "Faculty assignments": assignments.list_assignments,
}


def show_academic_master_view():
    st.header("Academic master")
    if writes_enabled():
        show_course_forms()
        show_branch_forms()
        show_subject_forms()
        show_teacher_forms()
        show_eligibility_forms()
        show_assignment_forms()
        st.divider()
        st.caption("Writes are ENABLED. Every change is saved to the live database.")
    else:
        st.info("Read-only view. Changes are disabled in this build.")
    choice = st.selectbox("Table", list(VIEWS.keys()), key="am_view_choice")
    active_only = st.checkbox("Show active only", value=True, key="am_view_active")
    try:
        rows = VIEWS[choice]()
    except PermissionError:
        st.error("Administrator access required.")
        return
    except Exception as exc:
        print(f"academic master view failed: {type(exc).__name__}")
        st.error("Could not load this table. Please try again.")
        return
    if active_only:
        rows = [r for r in rows if r.get("is_active", True) is not False]
    if not rows:
        st.info("No records to show.")
        return
    st.caption(f"{len(rows)} record(s)")
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
