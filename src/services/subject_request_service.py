"""Teacher subject requests. A request is NOT a subject: nothing here writes to `subjects`.
Admin approval (a later step) is what creates the live subject."""
from src.database import subject_requests as repo

from src.services.registration_options import registration_choices


class RequestError(ValueError):
    """Safe to show to the teacher."""


def _text(value, limit, label):
    text = str(value or "").strip()
    if not text:
        raise RequestError(f"{label} is required.")
    if len(text) > limit:
        raise RequestError(f"{label} must be {limit} characters or fewer.")
    return text


def submit_request(teacher_id, subject_code, subject_name, course_name, year, section):
    if not teacher_id:
        raise RequestError("You must be logged in to request a subject.")
    code = _text(subject_code, 20, "Subject code").upper()
    name = _text(subject_name, 120, "Subject name")
    course = _text(course_name, 60, "Course")
    yr = str(year or "").strip()
    _, valid_years, _ = registration_choices(course, "1")
    if not valid_years:
        raise RequestError("This course is not set up in Academic Master.")
    if yr not in valid_years:
        raise RequestError("That year is not set up for this course in Academic Master.")
    sec = _text(section, 10, "Section").upper()
    _, _, valid_sections = registration_choices(course, yr)
    if sec not in valid_sections:
        raise RequestError("That section is not open for this course and year.")

    if repo.live_subject_exists(code, course, yr, sec):
        raise RequestError(f"A subject with code {code} already exists for "
                           f"{course} Year {yr} Section {sec}.")
    if repo.pending_exists(code, course, yr, sec):
        raise RequestError("A request for this subject is already waiting for admin approval.")

    row = {
        "requested_by": str(teacher_id),
        "subject_code": code,
        "subject_name": name,
        "course_name": course,
        "year": yr,
        "section": sec,
        "status": "pending",
    }
    inserted = repo.insert_request(row)
    return inserted[0] if inserted else row


def my_requests(teacher_id):
    return repo.list_for_teacher(teacher_id)