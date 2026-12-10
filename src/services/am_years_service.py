from src.analytics.access import require_admin
from src.database import am_audit
from src.database import am_academic_years as repo
from src.database import am_courses as courses
from src.services.am_courses_service import ValidationError


def _clean(data):
    course_id = str(data.get("course_id") or "").strip()
    name = str(data.get("year_name") or "").strip()
    if not course_id:
        raise ValidationError("A course is required.")
    try:
        number = int(data.get("year_number"))
    except (TypeError, ValueError):
        raise ValidationError("Year number must be a whole number.")
    if number < 1 or number > 6:
        raise ValidationError("Year number must be between 1 and 6.")
    if not name or len(name) > 60:
        raise ValidationError("Year name is required (up to 60 characters).")
    return {"course_id": course_id, "year_number": number, "year_name": name}


def _active_course(course_id, year_number=None):
    course = courses.get_course(course_id)
    if course is None:
        raise ValidationError("Course not found.")
    if not course.get("is_active"):
        raise ValidationError("Cannot add a year to an inactive course.")
    if year_number is not None and year_number > int(course.get("duration_years") or 0):
        raise ValidationError(
            f"Year {year_number} is beyond this course's {course.get('duration_years')}-year duration.")
    return course


def list_years(course_id=None, active_only=False):
    require_admin()
    return repo.list_years(course_id, active_only)


def create_year(data):
    actor = require_admin().get("id")
    clean = _clean(data)
    _active_course(clean["course_id"], clean["year_number"])
    if repo.find_by_number(clean["course_id"], clean["year_number"]):
        raise ValidationError(f"Year {clean['year_number']} already exists for this course.")
    inserted = repo.insert_year(clean)
    stored = inserted[0] if inserted else repo.find_by_number(clean["course_id"], clean["year_number"])
    am_audit.write_audit(actor, "create", stored.get("id"), None, clean)
    return stored


def update_year(year_id, data):
    """Only the display name can change. The year number is fixed once created."""
    actor = require_admin().get("id")
    existing = repo.get_year(year_id)
    if existing is None:
        raise ValidationError("Academic year not found.")
    merged = {**existing, "year_name": data.get("year_name", existing.get("year_name"))}
    clean = _clean(merged)
    previous = {"year_name": existing.get("year_name")}
    updates = {"year_name": clean["year_name"]}
    repo.update_year(year_id, updates)
    am_audit.write_audit(actor, "update", year_id, previous, updates)
    return repo.get_year(year_id)


def set_year_active(year_id, active):
    """Soft deactivate or reactivate. Years are never deleted."""
    actor = require_admin().get("id")
    existing = repo.get_year(year_id)
    if existing is None:
        raise ValidationError("Academic year not found.")
    if active:
        _active_course(existing["course_id"], existing["year_number"])
    repo.update_year(year_id, {"is_active": bool(active)})
    am_audit.write_audit(actor, "activate" if active else "deactivate", year_id,
                         {"is_active": existing.get("is_active")},
                         {"is_active": bool(active)})
    return True
