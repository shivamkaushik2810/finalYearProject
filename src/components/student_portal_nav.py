"""Student portal navigation: a sidebar with one entry per section, including the student's own
timetable and Notifications (with an unread badge)."""
import streamlit as st

from src.components.published_timetable_ui import show_student_timetable
from src.components.portal_notifications import notification_count

SECTIONS = [
    ("overview", "🏠 Overview"),
    ("subjects", "📚 My Subjects"),
    ("attendance", "📋 My Attendance"),
    ("marks", "📝 My Marks"),
    ("timetable", "🗓️ My Timetable"),
    ("notifications", "🔔 Notifications"),
    ("leave", "📝 Leave"),
]
SECTION_KEYS = [k for k, _ in SECTIONS]


def _label(key, base, student_id):
    if key != "notifications":
        return base
    n = notification_count(student_id)
    return f"{base} ({n})" if n else base


def student_sidebar(student):
    """Draws the sidebar and returns the key of the section the student chose."""
    student_id = student.get("student_id")
    labels = [_label(k, base, student_id) for k, base in SECTIONS]
    with st.sidebar:
        st.markdown(f"**{student.get('name') or 'Student'}**")
        st.caption(f"Roll {student.get('roll_no') or 'N/A'} · "
                   f"Year {student.get('year') or 'N/A'} · Section {student.get('section') or 'N/A'}")
        st.divider()
        label = st.radio("Go to", labels, key="student_section",
                         label_visibility="collapsed")
    return SECTION_KEYS[labels.index(label)]


def student_timetable_section(student):
    st.caption("Your timetable for your year and section. It shows the live timetable, "
               "so it updates as soon as the administrator changes it.")
    show_student_timetable(student)
