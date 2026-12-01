from src.analytics.access import require_admin
from src.database import am_audit
from src.database import am_courses as repo


class ValidationError(ValueError):
    pass


def _clean(data):
    code = str(data.get("course_code") or "").strip().upper()
    name = str(data.get("course_name") or "").strip()
    try:
        duration = int(data.get("duration_years"))
    except (TypeError, ValueError):
        raise ValidationError("Duration must be a whole number of years.")
    if not code or len(code) > 20:
        raise ValidationError("Course code is required (up to 20 characters).")
    if not name or len(name) > 120:
        raise ValidationError("Course name is required (up to 120 characters).")
    if not 1 <= duration <= 6:
        raise ValidationError("Duration must be between 1 and 6 years.")
    return {"course_code": code, "course_name": name, "duration_years": duration}


def _actor():
    return require_admin().get("id")


def list_courses(active_only=False):
    require_admin()
    return repo.list_courses(active_only)


def create_course(data):
    actor = _actor()
    clean = _clean(data)
    if repo.find_by_code(clean["course_code"]):
        raise ValidationError(f"Course code {clean['course_code']} already exists.")
    repo.insert_course(clean)
    stored = repo.find_by_code(clean["course_code"])
    am_audit.write_audit(actor, "create", clean["course_code"], None, clean)
    return stored


def update_course(course_id, data):
    actor = _actor()
    existing = repo.get_course(course_id)
    if existing is None:
        raise ValidationError("Course not found.")
    merged = {**existing, **{k: v for k, v in data.items()
                             if k in ("course_code", "course_name", "duration_years")}}
    clean = _clean(merged)
    other = repo.find_by_code(clean["course_code"])
    if other and str(other.get("id")) != str(course_id):
        raise ValidationError(f"Course code {clean['course_code']} already exists.")
    previous = {k: existing.get(k) for k in clean}
    repo.update_course(course_id, clean)
    am_audit.write_audit(actor, "update", course_id, previous, clean)
    return repo.get_course(course_id)


def set_course_active(course_id, active):
    """Soft deactivate or reactivate. Courses are never deleted."""
    actor = _actor()
    existing = repo.get_course(course_id)
    if existing is None:
        raise ValidationError("Course not found.")
    repo.update_course(course_id, {"is_active": bool(active)})
    am_audit.write_audit(actor, "activate" if active else "deactivate", course_id,
                         {"is_active": existing.get("is_active")},
                         {"is_active": bool(active)})
    return True
