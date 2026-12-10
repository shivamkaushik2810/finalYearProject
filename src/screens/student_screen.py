import time

import numpy as np
import streamlit as st
from PIL import Image

from src.components.dialog_add_angles import add_angles_dialog
from src.components.dialog_enroll import enroll_dialog
from src.components.feedback import show_feedback_section
from src.components.header import header_dashboard
from src.components.child_overview import render_child_overview
from src.components.footer import footer_dashboard
from src.components.leave_ui import student_leave_tab
from src.components.liveness_challenge import run_liveness_challenge
from src.components.marks_management import show_student_marks
from src.components.parent_email_update import show_parent_email_update
from src.components.qr_session import student_qr_panel
from src.components.student_attendance_list import show_student_attendance_list
from src.components.subject_card import subject_card
from src.components.student_portal_nav import student_sidebar, student_timetable_section
from src.components.portal_notifications import show_notifications_tab
from src.database.db import (
    create_student,
    get_student_attendance,
    get_student_subjects,
    unenroll_student_to_subject,
)
from src.database.students_query import get_student_by_id
from src.pipelines.face_pipeline import (
    get_face_embeddings,
    predict_attendance,
    train_classifier,
)
from src.pipelines.liveness_detection import detect_screen_or_photo
from src.pipelines.voice_pipeline import get_voice_embedding
from src.services.attendance_summary import summarize
from src.services.email_rules import emails_conflict, is_valid_email
from src.services.face_embeddings import all_embeddings
from src.services.otp_service import mark_email_verified, send_and_save_otp, verify_otp, is_email_verified
from src.services.parent_email_rules import validate_parent_email
from src.services.registration_options import (
    registration_choices,
    resolve_course_year_ids,
    resolve_section_id,
)
from src.services.roll_rules import validate_roll_no
from src.services.student_registration_check import email_taken, roll_taken
from src.ui.base_layout import style_background_dashboard, style_base_layout
from src.ui.portal_theme import inject_portal_theme
from src.ui.widgets import confirm_dialog, stepper


OTP_RESEND_SECONDS = 30
REG_STEPS = ["Personal", "Verify email", "Parent", "Voice"]
_REG_KEYS = ("reg", "reg_step", "reg_errs")
GENDER_OPTIONS = ["prefer_not_to_say", "female", "male", "other"]
GENDER_LABELS = {
    "prefer_not_to_say": "Prefer not to say",
    "female": "Female",
    "male": "Male",
    "other": "Other",
}
PLACEHOLDERS = {
    "branch": "Select branch",
    "year": "Select year",
    "section": "Select section",
}


@st.cache_data(ttl=60, show_spinner=False)
def _student_logs(student_id):
    """One shared attendance load per student for a minute."""
    return get_student_attendance(student_id)


def _do_logout():
    """Runs only after the student confirms in the dialog."""
    st.session_state["is_logged_in"] = False
    st.session_state.pop("student_data", None)
    for k in (
        "pending_student", "pending_frontal", "liveness_passed", "liveness_steps",
        "liveness_idx", "liveness_start", "liveness_attempt", "liveness_fails",
    ):
        st.session_state.pop(k, None)


def _subject_stats(logs):
    """Group logs by subject once, then summarise each group."""
    by_sub = {}
    for log in logs:
        sid = log.get("subject_id")
        if sid:
            by_sub.setdefault(sid, []).append(log)
    stats = {}
    for sid, rows in by_sub.items():
        v = summarize(rows)
        stats[sid] = {"total": v["total"], "attended": v["present"], "pct": v["pct"]}
    return stats


def _subjects_section(student_id):
    c1, c2 = st.columns(2)
    with c1:
        st.header("Your Enrolled Subjects")
    with c2:
        if st.button("Enroll in Subject", type="primary", width="stretch"):
            enroll_dialog()

    st.divider()

    with st.spinner("Loading your enrolled subjects.."):
        subjects = get_student_subjects(student_id)
        logs = _student_logs(student_id)

    if not subjects:
        st.info("Not enrolled in any subject yet. Click 'Enroll in Subject'.")
        return

    stats_map = _subject_stats(logs)
    cols = st.columns(2)
    for i, sub_node in enumerate(subjects):
        sub = sub_node["subjects"]
        sid = sub["subject_id"]
        stats = stats_map.get(sid, {"total": 0, "attended": 0, "pct": None})

        def unenroll_button(sid=sid, name=sub["name"]):
            if st.button(
                "Unenroll from this course", type="tertiary", width="stretch",
                icon=":material/delete_forever:", key=f"unenroll_{sid}",
            ):
                unenroll_student_to_subject(student_id, sid)
                st.toast(f"Unenrolled from {name} successfully!")
                st.rerun()

        with cols[i % 2]:
            subject_card(
                name=sub["name"],
                code=sub["subject_code"],
                section=sub["section"],
                course=sub.get("course"),
                year=sub.get("year"),
                stats=[
                    ("📅", "Total", stats["total"]),
                    ("✅", "Attended", stats["attended"]),
                ],
                footer_callback=unenroll_button,
                pct=stats["pct"],
                total=stats["total"],
            )


def student_dashboard():
    student_data = st.session_state.student_data
    student_id = student_data["student_id"]

    c1, c2 = st.columns(2, vertical_alignment="center", gap="xxlarge")
    with c1:
        header_dashboard()
    with c2:
        st.subheader(f"Welcome, {student_data['name']}")
        if st.button("Log out", type="tertiary", key="student_logout_btn", shortcut="control+backspace"):
            confirm_dialog(
                "Log out now? You will need to scan your face again to come back.",
                "Log out", _do_logout, key="student_logout",
            )

    st.space()
    show_parent_email_update(student_data)

    if len(all_embeddings(student_data)) < 3:
        st.warning("📸 Add at least 3 face angles (front, left, right) so you are recognised reliably.")
        if st.button("Add face angles now", type="primary", key="add_angles_banner"):
            add_angles_dialog(student_id)

    if st.query_params.get("qr-code"):
        student_qr_panel(student_data, key_prefix="qr_top")
        st.divider()

    section = student_sidebar(student_data)

    if section == "overview":
        student_qr_panel(student_data, key_prefix="qr_ov")
        st.divider()
        render_child_overview(student_id, viewer="student")

    elif section == "subjects":
        _subjects_section(student_id)

    elif section == "attendance":
        show_student_attendance_list(student_id)

    elif section == "marks":
        show_student_marks(student_id)

    elif section == "leave":
        try:
            student_leave_tab(student_id)
        except Exception as e:
            print(f"Leave tab error: {type(e).__name__}")
            st.info("Leave requests are not available yet (database setup missing).")

    elif section == "timetable":
        student_timetable_section(student_data)

    elif section == "notifications":
        show_notifications_tab(student_id)

    show_feedback_section("student", student_id, student_data["name"])
    footer_dashboard()


def _otp_wait_message(sent_at):
    if not sent_at:
        return 0
    return OTP_RESEND_SECONDS - (time.time() - sent_at)


def _send_code(email, purpose, name="User"):
    sent_key = f"otp_sent_at_{purpose}_{email}"
    sent_at = st.session_state.get(sent_key)
    if st.button("Resend code" if sent_at else "Send code", key=f"send_otp_{purpose}", type="secondary"):
        wait = _otp_wait_message(sent_at)
        if wait > 0:
            st.warning(f"You can request a new code in {int(wait) + 1} seconds.")
        elif not (email and "@" in email):
            st.warning("Please enter a valid email first!")
        else:
            with st.spinner(f"Sending OTP to {email}..."):
                try:
                    send_and_save_otp(email, purpose, name)
                    st.session_state[sent_key] = time.time()
                    st.success(f"✅ OTP sent to {email}!")
                except ValueError as e:
                    st.warning(str(e))
                except Exception:
                    st.error("Couldn't send the code. Check the email address and try again.")


def _reg_field_error(errs, field):
    if errs.get(field):
        st.caption(f":red[{errs[field]}]")


def _reg_problem(reg):
    """First problem with the registration data, or None."""
    roll_err = validate_roll_no(reg.get("roll"))
    if roll_err:
        return roll_err
    if not reg.get("name"):
        return "Please enter your full name!"
    if not reg.get("roll"):
        return "Please enter your roll number!"
    if not reg.get("email"):
        return "Please enter your email!"
    if not reg.get("parent_email"):
        return "Please enter parent email!"
    ok, msg = validate_parent_email(reg["email"], reg["parent_email"])
    if not ok:
        return msg
    if not is_valid_email(reg["email"]) or not is_valid_email(reg["parent_email"]):
        return "Please enter valid email addresses!"
    if emails_conflict(reg["email"], reg["parent_email"]):
        return "Parent email must be different from the student email!"
    if not is_email_verified(reg["email"], "student_email"):
        return "Please verify your student email first!"
    if not is_email_verified(reg["parent_email"], "parent_email"):
        return "Please verify parent email first!"
    return None


def _seed(key, value):
    """Restore a widget's value from saved registration data, only when the widget has no value yet."""
    if key not in st.session_state:
        st.session_state[key] = "" if value in (None, "") else str(value)


def _reset_after_branch():
    st.session_state["reg_year"] = ""
    st.session_state["reg_section"] = ""


def _reset_after_year():
    st.session_state["reg_section"] = ""


def _choice_select(field, label, options, key, disabled, on_change=None):
    """Dropdown that starts on a placeholder, so no real option looks selected."""
    opts = [""] + [o for o in options if o]
    return st.selectbox(
        label,
        options=opts,
        key=key,
        disabled=disabled,
        on_change=on_change,
        format_func=lambda v: PLACEHOLDERS[field] if v == "" else v,
    )


def _step_personal(reg, errs):
    _seed("reg_course", reg.get("course"))
    _seed("reg_year", reg.get("year"))
    _seed("reg_section", reg.get("section"))

    # Row 1: name and roll number
    col1, col2 = st.columns(2)
    with col1:
        name = st.text_input("Full Name *", value=reg.get("name", ""),
                             placeholder="E.g. student Name", key="reg_name")
        _reg_field_error(errs, "name")
    with col2:
        roll = st.text_input("Roll Number *", value=reg.get("roll", ""),
                             placeholder="E.g. 123456789", key="reg_roll")
        roll_err = validate_roll_no(roll) if roll else None
        if roll_err:
            st.error(roll_err)
        _reg_field_error(errs, "roll")

    # Row 2: email and branch
    col_email, col_branch = st.columns(2)
    with col_email:
        email = st.text_input("Your Email *", value=reg.get("email", ""),
                              placeholder="E.g. student@gmail.com", key="reg_email")
        _reg_field_error(errs, "email")

    branch_names = registration_choices("", "")[0]
    if not branch_names:
        st.error("No branches are set up in Academic Master yet.")
    with col_branch:
        branch = _choice_select("branch", "Branch *", branch_names, "reg_course",
                                disabled=False, on_change=_reset_after_branch)
        _reg_field_error(errs, "course")

    # Row 3: year, then section. Year needs a branch; section needs a year.
    col_year, col_section = st.columns(2)
    year_opts = registration_choices(branch, "")[1] if branch else []
    with col_year:
        year = _choice_select("year", "Year *", year_opts, "reg_year",
                              disabled=not branch, on_change=_reset_after_year)
        _reg_field_error(errs, "year")

    sec_opts = registration_choices(branch, year)[2] if branch and year else []
    with col_section:
        section = _choice_select("section", "Section *", sec_opts, "reg_section",
                                 disabled=not year)
        _reg_field_error(errs, "section")

    if branch and year and not sec_opts:
        st.warning("No sections are open for this branch and year yet. "
                   "Ask the admin to add them in Academic Master.")

    gender = st.selectbox(
        "Gender (optional)", options=GENDER_OPTIONS,
        index=GENDER_OPTIONS.index(reg.get("gender", "prefer_not_to_say")),
        format_func=GENDER_LABELS.get, key="reg_gender",
    )

    if st.button("Continue", type="primary", key="reg_next_1"):
        reg.update(name=name.strip(), email=email.strip(), roll=roll.strip(),
                   section=section, course=branch, year=year, gender=gender)
        e = {}
        if not reg["name"]:
            e["name"] = "Please enter your full name!"
        if not reg["roll"]:
            e["roll"] = "Please enter your roll number!"
        elif roll_taken(reg["roll"]):
            e["roll"] = ("This roll number is already registered. "
                         "If this is your account, log in with your face instead.")
        if not reg["email"]:
            e["email"] = "Please enter your email!"
        elif not is_valid_email(reg["email"]):
            e["email"] = "Please enter a valid email address!"
        elif email_taken(reg["email"]):
            e["email"] = "This email is already registered."
        if not reg["course"]:
            e["course"] = "Please select a branch."
        if not reg["year"]:
            e["year"] = "Please select a year."
        if not reg["section"]:
            e["section"] = "Please select a section."
        st.session_state["reg_errs"] = e
        if not e:
            st.session_state["reg_step"] = 2
        st.rerun()


def _step_verify_student_email(reg, errs):
    email = reg["email"]
    st.write(f"We will verify **{email}** so you can receive attendance emails.")
    already = is_email_verified(email, "student_email")

    if already:
        st.success("✅ Student email verified!")
    else:
        _send_code(email, "student_email", reg.get("name") or "Student")

    with st.form("reg_step2_form", border=False):
        otp_input = ""
        if not already:
            otp_input = st.text_input(
                f"Enter the 6-digit code sent to {email}",
                max_chars=6, placeholder="6-digit OTP", key="otp_student_email",
            )
        go = st.form_submit_button("Continue", type="primary")

    if st.button("Back", type="secondary", key="reg_back_2"):
        st.session_state["reg_step"] = 1
        st.rerun()

    if go:
        if not already:
            code = (otp_input or "").strip()
            if len(code) != 6 or not code.isdigit():
                st.session_state["reg_errs"] = {"otp": "Enter the 6-digit code from your email."}
                st.rerun()
            ok, msg = verify_otp(email, code, "student_email")
            if not ok:
                st.session_state["reg_errs"] = {"otp": msg}
                st.rerun()
            mark_email_verified(email, "student_email")
        st.session_state["reg_errs"] = {}
        st.session_state["reg_step"] = 3
        st.rerun()

    _reg_field_error(errs, "otp")


def _step_parent(reg, errs):
    col3, col4 = st.columns(2)
    with col3:
        pname = st.text_input("Parent Name *", value=reg.get("parent_name", ""),
                              placeholder="E.g. Parent Name", key="reg_pname")
        _reg_field_error(errs, "parent_name")
    with col4:
        pemail = st.text_input("Parent Email *", value=reg.get("parent_email", ""),
                               placeholder="E.g. parent@gmail.com", key="reg_pemail")
        _reg_field_error(errs, "parent_email")
    st.info("📧 Weekly attendance report sent to parent every Monday")

    pemail = pemail.strip()
    pname = pname.strip()
    conflict = bool(pemail) and emails_conflict(reg["email"], pemail)
    if conflict:
        st.error("❌ Parent email must be different from your own email. "
                 "Enter your parent or guardian email.")

    can_verify = bool(pemail) and is_valid_email(pemail) and not conflict
    already = can_verify and is_email_verified(pemail, "parent_email")
    if can_verify and not already:
        _send_code(pemail, "parent_email", pname or "Parent")
    elif already:
        st.success("✅ Parent email verified!")

    with st.form("reg_step3_form", border=False):
        otp_input = ""
        if can_verify and not already:
            otp_input = st.text_input(
                f"Enter the 6-digit code sent to {pemail}",
                max_chars=6, placeholder="6-digit OTP", key="otp_parent_email",
            )
        go = st.form_submit_button("Continue", type="primary")

    if st.button("Back", type="secondary", key="reg_back_3"):
        reg.update(parent_name=pname, parent_email=pemail)
        st.session_state["reg_step"] = 2
        st.rerun()

    if go:
        reg.update(parent_name=pname, parent_email=pemail)
        e = {}
        if not pname:
            e["parent_name"] = "Please enter your parent's name!"
        elif "@" in pname:
            e["parent_name"] = "Enter the parent's name, not an email address."
        if not pemail:
            e["parent_email"] = "Please enter parent email!"
        elif not is_valid_email(pemail):
            e["parent_email"] = "Please enter valid email addresses!"
        elif emails_conflict(reg["email"], pemail):
            e["parent_email"] = "Parent email must be different from the student email!"
        else:
            ok, msg = validate_parent_email(reg["email"], pemail)
            if not ok:
                e["parent_email"] = msg

        if not e and not already:
            code = (otp_input or "").strip()
            if len(code) != 6 or not code.isdigit():
                e["otp"] = "Enter the 6-digit code from your email."
            else:
                ok, msg = verify_otp(pemail, code, "parent_email")
                if ok:
                    mark_email_verified(pemail, "parent_email")
                else:
                    e["otp"] = msg

        st.session_state["reg_errs"] = e
        if not e:
            st.session_state["reg_step"] = 4
        st.rerun()

    _reg_field_error(errs, "otp")


def _create_account(reg, photo_source, audio_data):
    """Runs the face and voice steps, then creates the student once."""
    img = np.array(Image.open(photo_source).convert("RGB"))
    encodings = get_face_embeddings(img)
    if not encodings:
        st.error("Could not capture facial features. Try again!")
        return

    face_emb = encodings[0].tolist()
    voice_emb = get_voice_embedding(audio_data.read()) if audio_data else None

    section_id = resolve_section_id(reg["course"], reg["year"], reg["section"])
    if section_id is None:
        st.error("This section no longer exists in Academic Master. Go back to step 1 and choose again.")
        st.stop()
    course_id, year_id = resolve_course_year_ids(reg["course"], reg["year"])

    try:
        response_data = create_student(
            reg["name"],
            face_embedding=face_emb,
            voice_embedding=voice_emb,
            email=reg["email"],
            roll_no=reg["roll"],
            section=reg["section"],
            parent_email=reg["parent_email"],
            parent_name=reg["parent_name"],
            year=reg["year"],
            course=reg["course"],
            gender=reg.get("gender", "prefer_not_to_say"),
            section_id=section_id,
            course_id=course_id,
            year_id=year_id,
        )
    except Exception as exc:
        msg = str(exc).lower()
        if "23505" in msg or "duplicate" in msg:
            st.error("This roll number or email was registered just now. "
                     "If this is your account, log in with your face instead.")
        else:
            print(f"student registration failed: {type(exc).__name__}: {exc}")
            st.error("Could not create the account. Please try again.")
        st.stop()

    if not response_data:
        st.error("Could not create the account. Please try again.")
        return

    train_classifier()
    for k in _REG_KEYS:
        st.session_state.pop(k, None)
    st.session_state.is_logged_in = True
    st.session_state.user_role = "student"
    st.session_state.student_data = response_data[0]
    st.toast(f"Profile Created! Hi {response_data[0].get('name', '')}!")
    time.sleep(1)
    st.rerun()


def _step_voice(reg, photo_source):
    st.subheader("🎤 Optional: Voice Enrollment")
    st.info("Enroll your voice for voice only attendance. You can skip this step.")
    audio_data = None
    try:
        audio_data = st.audio_input('Record: "I am present, my name is ..." (say your own name)')
    except Exception:
        st.error("Audio input failed! You can skip this step.")

    b1, b2 = st.columns(2)
    with b1:
        if st.button("Back", type="secondary", key="reg_back_4"):
            st.session_state["reg_step"] = 3
            st.rerun()
    with b2:
        create_clicked = st.button("Create Account", type="primary", key="reg_create")

    if create_clicked:
        problem = _reg_problem(reg)
        if problem:
            st.error(f"❌ {problem}")
            return
        with st.spinner("Creating profile.."):
            _create_account(reg, photo_source, audio_data)


def _registration_wizard(photo_source):
    """Guided registration: Personal, Verify email, Parent, Voice."""
    reg = st.session_state.setdefault("reg", {})
    step = st.session_state.setdefault("reg_step", 1)
    errs = st.session_state.get("reg_errs", {})

    with st.container(border=True):
        st.header("Register new Profile")
        stepper(REG_STEPS, step)

        if step == 1:
            _step_personal(reg, errs)
        elif step == 2:
            _step_verify_student_email(reg, errs)
        elif step == 3:
            _step_parent(reg, errs)
        else:
            _step_voice(reg, photo_source)


def _clear_login_state():
    for k in (
        "pending_student", "pending_frontal", "liveness_task", "liveness_passed",
        "liveness_attempt", "liveness_steps", "liveness_idx", "liveness_start",
        "liveness_fails", "reg", "reg_step", "reg_errs",
    ):
        st.session_state.pop(k, None)


def student_screen():
    style_background_dashboard()
    style_base_layout()
    inject_portal_theme()

    if "student_data" in st.session_state:
        student_dashboard()
        return

    c1, c2 = st.columns(2, vertical_alignment="center", gap="xxlarge")
    with c1:
        header_dashboard()
    with c2:
        if st.button("Go back to Home", type="secondary", key="loginbackbtn",
                     shortcut="control+backspace"):
            st.session_state["login_type"] = None
            st.rerun()

    st.header("Login using FaceID", text_alignment="center")
    st.space()
    st.space()

    show_registration = False
    photo_source = st.camera_input("Position your face in the center")

    if photo_source:
        img = np.array(Image.open(photo_source).convert("RGB"))
        with st.spinner("AI is scanning.."):
            is_real, reason = detect_screen_or_photo(img)
            if not is_real:
                st.error(f"❌ {reason}")
                st.warning("Please show your real face — not a phone screen or photo!")
            else:
                detected, _all_ids, num_faces = predict_attendance(img)
                if num_faces == 0:
                    st.warning("Face not found! Position your face clearly.")
                elif num_faces > 1:
                    st.warning("Multiple faces found! One person only.")
                elif detected:
                    student_id = list(detected.keys())[0]
                    student = get_student_by_id(student_id)
                    if student:
                        st.session_state.pending_student = student
                        st.session_state.pending_frontal = img
                else:
                    st.info("Face not recognized! You might be a new student!")
                    show_registration = True
    else:
        _clear_login_state()

    if st.session_state.get("pending_student") and not show_registration:
        if run_liveness_challenge(st.session_state.pending_frontal):
            student = st.session_state.pop("pending_student")
            st.session_state.pop("pending_frontal", None)
            st.session_state.pop("liveness_task", None)
            st.session_state.pop("liveness_passed", None)
            st.session_state.is_logged_in = True
            st.session_state.user_role = "student"
            st.session_state.student_data = student
            st.toast(f"Welcome Back {student['name']}")
            time.sleep(1)
            st.rerun()

    if show_registration:
        _registration_wizard(photo_source)

    footer_dashboard()