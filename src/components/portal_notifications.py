import html
from datetime import datetime

import streamlit as st

from src.services.portal_notify import unread_for_student, mark_all_read
from src.services.announcement_feed import recent_announcements

STYLE = {
    "present": ("#EAF3DE", "#27500A", "✓", "Present"),
    "absent":  ("#FCEBEB", "#791F1F", "✗", "Absent"),
    "excused": ("#E6F1FB", "#0C447C", "•", "Excused"),
    "info":    ("#E0E3FF", "#3C3489", "i", "Notice"),
}


def notification_count(student_id):
    """Unread count for the sidebar badge. Returns 0 on any error."""
    try:
        return len(unread_for_student(student_id, limit=100))
    except Exception:
        return 0


def _when(raw):
    try:
        return datetime.fromisoformat(str(raw).replace("Z", "+00:00")).strftime("%d %b %Y, %I:%M %p")
    except Exception:
        return ""


def _card(title, body, when, fg, bg, label, icon):
    st.markdown(
        f"""<div style="background:#fff;border:1px solid #e2e8f0;border-left:5px solid {fg};
        border-radius:12px;padding:14px 16px;margin-bottom:10px;">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;">
            <div style="font-weight:600;color:#1e293b;font-size:15px;">{title}</div>
            <span style="background:{bg};color:{fg};font-size:12px;font-weight:600;
              padding:3px 10px;border-radius:999px;white-space:nowrap;">{icon} {label}</span>
          </div>
          <div style="color:#475569;font-size:13px;margin-top:6px;white-space:pre-wrap;">{body}</div>
          <div style="color:#94a3b8;font-size:12px;margin-top:4px;">{when}</div>
        </div>""",
        unsafe_allow_html=True,
    )


def _notification_card(n):
    bg, fg, icon, label = STYLE.get(n.get("kind"), STYLE["info"])
    _card(html.escape(str(n.get("title") or "Notification")),
          html.escape(str(n.get("body") or "")),
          html.escape(_when(n.get("created_at"))), fg, bg, label, icon)


def _announcement_card(a):
    bg, fg, icon, label = "#E0E3FF", "#3C3489", "📢", "Announcement"
    subject = a.get("subject_name") or "Class"
    title = html.escape(f"{a.get('title') or 'Announcement'} · {subject}")
    body = html.escape(str(a.get("message") or ""))
    _card(title, body, html.escape(_when(a.get("created_at"))), fg, bg, label, icon)


@st.fragment(run_every=10)
def show_notifications_tab(student_id):
    """Refreshes every 10 seconds, only this panel. Shows announcements, then unread notifications."""
    st.subheader("Notifications")
    st.caption("Announcements from your teachers and attendance updates. Only you can see these.")

    try:
        announcements = recent_announcements(student_id)
    except Exception:
        announcements = []
        st.caption("Announcements are unavailable right now.")

    try:
        items = unread_for_student(student_id, limit=50)
    except Exception:
        st.warning("Notifications are unavailable right now. Please try again later.")
        items = None

    if items is None and not announcements:
        return

    if announcements:
        st.markdown("**📢 Announcements**")
        for a in announcements:
            _announcement_card(a)

    if not items:
        if not announcements:
            st.success("You're all caught up. No new notifications.")
        return

    st.markdown("**🔔 Attendance updates**")
    c1, c2 = st.columns([3, 1])
    c1.markdown(f"**{len(items)} unread**")
    if c2.button("Mark all as read", type="secondary", key="notif_read_all", width="stretch"):
        try:
            mark_all_read(student_id)
        except Exception:
            st.error("Could not update notifications. Please try again.")
            return
        st.rerun()
    for n in items:
        _notification_card(n)
