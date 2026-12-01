from src.analytics.access import require_admin
from src.database import am_audit
from src.database import am_branches as repo
from src.database import am_courses as courses
from src.services.am_courses_service import ValidationError


def _clean(data):
    code = str(data.get("branch_code") or "").strip().upper()
    name = str(data.get("branch_name") or "").strip()
    course_id = str(data.get("course_id") or "").strip()
    if not course_id:
        raise ValidationError("A course is required.")
    if not code or len(code) > 20:
        raise ValidationError("Branch code is required (up to 20 characters).")
    if not name or len(name) > 120:
        raise ValidationError("Branch name is required (up to 120 characters).")
    return {"course_id": course_id, "branch_code": code, "branch_name": name}


def _active_course(course_id):
    course = courses.get_course(course_id)
    if course is None:
        raise ValidationError("Course not found.")
    if not course.get("is_active"):
        raise ValidationError("Cannot add a branch to an inactive course.")
    return course


def list_branches(course_id=None, active_only=False):
    require_admin()
    return repo.list_branches(course_id, active_only)


def create_branch(data):
    actor = require_admin().get("id")
    clean = _clean(data)
    _active_course(clean["course_id"])
    if repo.find_by_code(clean["course_id"], clean["branch_code"]):
        raise ValidationError(f"Branch code {clean['branch_code']} already exists in this course.")
    inserted = repo.insert_branch(clean)
    stored = inserted[0] if inserted else repo.find_by_code(clean["course_id"], clean["branch_code"])
    am_audit.write_audit(actor, "create", stored.get("id"), None, clean)
    return stored


def update_branch(branch_id, data):
    actor = require_admin().get("id")
    existing = repo.get_branch(branch_id)
    if existing is None:
        raise ValidationError("Branch not found.")
    merged = {**existing, **{k: v for k, v in data.items()
                             if k in ("branch_code", "branch_name")}}
    clean = _clean(merged)
    _active_course(clean["course_id"])
    other = repo.find_by_code(clean["course_id"], clean["branch_code"])
    if other and str(other.get("id")) != str(branch_id):
        raise ValidationError(f"Branch code {clean['branch_code']} already exists in this course.")
    previous = {k: existing.get(k) for k in ("branch_code", "branch_name")}
    updates = {k: clean[k] for k in ("branch_code", "branch_name")}
    repo.update_branch(branch_id, updates)
    am_audit.write_audit(actor, "update", branch_id, previous, updates)
    return repo.get_branch(branch_id)


def set_branch_active(branch_id, active):
    """Soft deactivate or reactivate. Branches are never deleted."""
    actor = require_admin().get("id")
    existing = repo.get_branch(branch_id)
    if existing is None:
        raise ValidationError("Branch not found.")
    if active:
        _active_course(existing["course_id"])
    repo.update_branch(branch_id, {"is_active": bool(active)})
    am_audit.write_audit(actor, "activate" if active else "deactivate", branch_id,
                         {"is_active": existing.get("is_active")},
                         {"is_active": bool(active)})
    return True
