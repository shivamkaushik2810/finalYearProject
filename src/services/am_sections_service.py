from src.analytics.access import require_admin
from src.database import am_audit
from src.database import am_academic_years as years
from src.database import am_branches as branches
from src.database import am_courses as courses
from src.database import am_sections as repo
from src.services.am_courses_service import ValidationError


def _int_or_none(value, label):
    if value in (None, ""):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        raise ValidationError(f"{label} must be a whole number.")


def _clean(data):
    code = str(data.get("section_code") or "").strip().upper()
    if not code or len(code) > 10:
        raise ValidationError("Section code is required (up to 10 characters).")
    semester = _int_or_none(data.get("semester_number"), "Semester")
    if semester is None or not 1 <= semester <= 12:
        raise ValidationError("Semester must be between 1 and 12.")
    capacity = _int_or_none(data.get("capacity"), "Capacity")
    if capacity is not None and capacity < 1:
        raise ValidationError("Capacity must be at least 1, or left blank.")
    links = {}
    for key, label in (("course_id", "course"), ("branch_id", "branch"),
                       ("academic_year_id", "academic year"), ("academic_session_id", "academic session")):
        value = str(data.get(key) or "").strip()
        if not value:
            raise ValidationError(f"A {label} is required.")
        links[key] = value
    name = str(data.get("section_name") or "").strip() or None
    return {**links, "section_code": code, "semester_number": semester,
            "capacity": capacity, "section_name": name}


def _check_links(clean):
    """Every parent must exist, be active, and belong to the same course."""
    course = courses.get_course(clean["course_id"])
    if course is None:
        raise ValidationError("Course not found.")
    if not course.get("is_active"):
        raise ValidationError("Cannot add a section to an inactive course.")
    if clean["semester_number"] > int(course.get("duration_years") or 0) * 2:
        raise ValidationError(
            f"Semester {clean['semester_number']} is beyond this course's "
            f"{course.get('duration_years')}-year duration.")

    branch = branches.get_branch(clean["branch_id"])
    if branch is None:
        raise ValidationError("Branch not found.")
    if str(branch.get("course_id")) != clean["course_id"]:
        raise ValidationError("That branch belongs to a different course.")
    if not branch.get("is_active"):
        raise ValidationError("Cannot add a section to an inactive branch.")

    year = years.get_year(clean["academic_year_id"])
    if year is None:
        raise ValidationError("Academic year not found.")
    if str(year.get("course_id")) != clean["course_id"]:
        raise ValidationError("That academic year belongs to a different course.")
    if not year.get("is_active"):
        raise ValidationError("Cannot add a section to an inactive academic year.")

    session = repo.get_session(clean["academic_session_id"])
    if session is None:
        raise ValidationError("Academic session not found.")
    if not session.get("is_active"):
        raise ValidationError("Cannot add a section to an inactive academic session.")
    return course


def list_sections(session_id=None, course_id=None, active_only=False):
    require_admin()
    return repo.list_sections(session_id, course_id, active_only)


def create_section(data):
    actor = require_admin().get("id")
    clean = _clean(data)
    _check_links(clean)
    if repo.find_section(clean["academic_session_id"], clean["branch_id"],
                         clean["academic_year_id"], clean["section_code"]):
        raise ValidationError(f"Section {clean['section_code']} already exists for this "
                              "session, branch and year.")
    inserted = repo.insert_section(clean)
    stored = inserted[0] if inserted else repo.find_section(
        clean["academic_session_id"], clean["branch_id"],
        clean["academic_year_id"], clean["section_code"])
    am_audit.write_audit(actor, "create", stored.get("id"), None, clean)
    return stored


def update_section(section_id, data):
    """Only the display name and capacity can change. Code, links and semester are fixed."""
    actor = require_admin().get("id")
    existing = repo.get_section(section_id)
    if existing is None:
        raise ValidationError("Section not found.")
    merged = {**existing,
              "section_name": data.get("section_name", existing.get("section_name")),
              "capacity": data.get("capacity", existing.get("capacity"))}
    clean = _clean(merged)
    updates = {"section_name": clean["section_name"], "capacity": clean["capacity"]}
    previous = {k: existing.get(k) for k in updates}
    repo.update_section(section_id, updates)
    am_audit.write_audit(actor, "update", section_id, previous, updates)
    return repo.get_section(section_id)


def set_section_active(section_id, active):
    """Soft deactivate or reactivate. Sections are never deleted."""
    actor = require_admin().get("id")
    existing = repo.get_section(section_id)
    if existing is None:
        raise ValidationError("Section not found.")
    if active:
        _check_links(_clean({**existing}))
    repo.update_section(section_id, {"is_active": bool(active)})
    am_audit.write_audit(actor, "activate" if active else "deactivate", section_id,
                         {"is_active": existing.get("is_active")},
                         {"is_active": bool(active)})
    return True
