"""Create, edit and activate courses. Every write happens only on an explicit submit."""
import streamlit as st

from src.services import am_courses_service as svc
from src.services.am_courses_service import ValidationError


def run_create(data):
    try:
        svc.create_course(data)
    except ValidationError as exc:
        return False, str(exc)
    except PermissionError:
        return False, "Administrator access required."
    return True, "Course created."


def run_update(course_id, data):
    try:
        svc.update_course(course_id, data)
    except ValidationError as exc:
        return False, str(exc)
    except PermissionError:
        return False, "Administrator access required."
    return True, "Course updated."


def run_set_active(course_id, active):
    try:
        svc.set_course_active(course_id, active)
    except ValidationError as exc:
        return False, str(exc)
    except PermissionError:
        return False, "Administrator access required."
    return True, "Course reactivated." if active else "Course deactivated."


def show_course_forms():
    with st.expander("Add or edit a course"):
        with st.form("am_course_create"):
            st.markdown("**Add a course**")
            code = st.text_input("Course code", max_chars=20, key="am_course_new_code")
            name = st.text_input("Course name", max_chars=120, key="am_course_new_name")
            years_n = st.number_input("Duration (years)", min_value=1, max_value=6,
                                      value=4, step=1, key="am_course_new_years")
            if st.form_submit_button("Add course", type="primary"):
                ok, msg = run_create({"course_code": code, "course_name": name,
                                      "duration_years": int(years_n)})
                (st.success if ok else st.error)(msg)

        try:
            courses = svc.list_courses()
        except PermissionError:
            st.error("Administrator access required.")
            return
        if not courses:
            st.info("No courses yet.")
            return

        st.markdown("**Edit a course**")
        labels = {f"{c['course_code']} - {c['course_name']}": c for c in courses}
        pick = st.selectbox("Course", list(labels.keys()), key="am_course_pick")
        course = labels[pick]
        cid = course["id"]

        with st.form(f"am_course_edit_{cid}"):
            ename = st.text_input("Course name", value=course["course_name"],
                                  max_chars=120, key=f"am_course_name_{cid}")
            eyears = st.number_input("Duration (years)", min_value=1, max_value=6,
                                     value=int(course["duration_years"]), step=1,
                                     key=f"am_course_years_{cid}")
            st.caption("The course code cannot be changed after creation.")
            if st.form_submit_button("Save changes"):
                ok, msg = run_update(cid, {"course_name": ename,
                                           "duration_years": int(eyears)})
                (st.success if ok else st.error)(msg)

        with st.form(f"am_course_active_{cid}"):
            if course.get("is_active"):
                st.caption("Deactivating hides the course from new branches and sections. "
                           "Nothing is deleted.")
                if st.form_submit_button("Deactivate course"):
                    ok, msg = run_set_active(cid, False)
                    (st.success if ok else st.error)(msg)
            else:
                st.caption("This course is inactive.")
                if st.form_submit_button("Reactivate course"):
                    ok, msg = run_set_active(cid, True)
                    (st.success if ok else st.error)(msg)
