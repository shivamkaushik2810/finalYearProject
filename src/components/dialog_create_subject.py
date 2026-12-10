import streamlit as st
from src.services.registration_options import registration_choices
from src.services.subject_request_service import submit_request, RequestError


@st.dialog("Create New Subject")
def create_subject_dialog(teacher_id):
    st.write("Enter the details of the subject. Admin will approve it before it goes live.")
    sub_id = st.text_input("Subject Code", placeholder="CS101")
    sub_name = st.text_input("Subject Name", placeholder="Introduction to Computer Science")

    c1, c2, c3 = st.columns(3)
    with c1:
        course_names, _, _ = registration_choices("", "1")
        course = st.selectbox("Course", options=course_names or [""], key="cs_course")
    with c2:
        _, year_opts, _ = registration_choices(course, "1")
        year = st.selectbox("Year", options=year_opts or [""], key="cs_year")
    with c3:
        _, _, sec_opts = registration_choices(course, year)
        sub_section = st.selectbox("Section", options=sec_opts or [""], key="cs_section")

    if course and year and not sec_opts:
        st.warning("No sections are open for this course and year. Ask the admin to add them in Academic Master.")

    if st.button("Send for admin approval", type="primary", width="stretch"):
        try:
            submit_request(teacher_id, sub_id, sub_name, course, year, sub_section)
        except RequestError as exc:
            st.error(str(exc))
        else:
            st.success("Request sent. Admin will review it.")
            st.rerun()