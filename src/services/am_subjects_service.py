from src.analytics.access import require_admin
from src.database import am_audit
from src.database import am_branches as branches
from src.database import am_courses as courses
from src.database import am_subjects as repo
from src.services.am_courses_service import ValidationError

SUBJECT_TYPES = ("Theory", "Practical", "Lab", "Elective", "Project", "Other")


def _clean(data):
    course_id = str(data.get("course_id") or "").strip()
    if not course_id:
        raise ValidationError("A course is required.")
    code = str(data.get("subject_code") or "").strip().upper()
    if not code or len(code) > 20:
        raise ValidationError("Subject code is required (up to 20 characters).")
    name = str(data.get("subject_name") or "").strip()
    if not name or len(name) > 120:
        raise ValidationError("Subject name is required (up to 120 characters).")
    try:
        semester = int(data.get("semester_number"))
    except (TypeError, ValueError):
        raise ValidationError("Semester must be a whole number.")
    if not 1 <= semester <= 12:
        raise ValidationError("Semester must be between 1 and 12.")
    subject_type = str(data.get("subject_type") or "").strip()
    if subject_type not in SUBJECT_TYPES:
        raise ValidationError("Subject type must be Theory, Practical, Lab, Elective, Project or Other.")
    credits = data.get("credits")
    if credits in (None, ""):
        credits = None
    else:
        try:
            credits = float(credits)
        except (TypeError, ValueError):
            raise ValidationError("Credits must be a number.")
        if credits < 0:
            raise ValidationError("Credits cannot be negative.")
    branch_id = str(data.get("branch_id") or "").strip() or None
    return {"course_id": course_id, "branch_id": branch_id, "subject_code": code,
            "subject_name": name, "semester_number": semester,
            "subject_type": subject_type, "credits": credits}


def _check_links(clean):
    course = courses.get_course(clean["course_id"])
    if course is None:
        raise ValidationError("Course not found.")
    if not course.get("is_active"):
        raise ValidationError("Cannot add a subject to an inactive course.")
    if clean["semester_number"] > int(course.get("duration_years") or 0) * 2:
        raise ValidationError(
            f"Semester {clean['semester_number']} is beyond this course's "
            f"{course.get('duration_years')}-year duration.")
    if clean["branch_id"]:
        branch = branches.get_branch(clean["branch_id"])
        if branch is None:
            raise ValidationError("Branch not found.")
        if str(branch.get("course_id")) != clean["course_id"]:
            raise ValidationError("That branch belongs to a different course.")
        if not branch.get("is_active"):
            raise ValidationError("Cannot attach a subject to an inactive branch.")
    return course


def list_subjects(course_id=None, active_only=False):
    require_admin()
    return repo.list_subjects(course_id, active_only)


def create_subject(data):
    actor = require_admin().get("id")
    clean = _clean(data)
    _check_links(clean)
    if repo.find_by_code(clean["course_id"], clean["subject_code"]):
        raise ValidationError(f"Subject code {clean['subject_code']} already exists in this course.")
    inserted = repo.insert_subject(clean)
    stored = inserted[0] if inserted else repo.find_by_code(clean["course_id"], clean["subject_code"])
    am_audit.write_audit(actor, "create", stored.get("id"), None, clean)
    return stored


def update_subject(subject_id, data):
    """Name, type, credits and semester can change. Code and course are fixed."""
    actor = require_admin().get("id")
    existing = repo.get_subject(subject_id)
    if existing is None:
        raise ValidationError("Subject not found.")
    merged = {**existing, **{k: v for k, v in data.items()
                             if k in ("subject_name", "subject_type", "credits",
                                      "semester_number", "branch_id")}}
    clean = _clean(merged)
    _check_links(clean)
    updates = {k: clean[k] for k in ("branch_id", "subject_name", "semester_number",
                                     "subject_type", "credits")}
    previous = {k: existing.get(k) for k in updates}
    repo.update_subject(subject_id, updates)
    am_audit.write_audit(actor, "update", subject_id, previous, updates)
    return repo.get_subject(subject_id)


def set_subject_active(subject_id, active):
    """Soft deactivate or reactivate. Subjects are never deleted."""
    actor = require_admin().get("id")
    existing = repo.get_subject(subject_id)
    if existing is None:
        raise ValidationError("Subject not found.")
    if active:
        _check_links(_clean(existing))
    repo.update_subject(subject_id, {"is_active": bool(active)})
    am_audit.write_audit(actor, "activate" if active else "deactivate", subject_id,
                         {"is_active": existing.get("is_active")},
                         {"is_active": bool(active)})
    return True
