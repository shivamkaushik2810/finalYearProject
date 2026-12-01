from src.analytics.access import require_admin
from src.database import am_audit
from src.database import am_teachers as repo
from src.services.am_courses_service import ValidationError

EMPLOYMENT = ("regular", "contract", "visiting", "on_leave", "left")


def _clean(data):
    code = str(data.get("faculty_code") or "").strip().upper()
    if not code or len(code) > 20:
        raise ValidationError("Faculty code is required (up to 20 characters).")
    name = str(data.get("full_name") or "").strip()
    if not name or len(name) > 120:
        raise ValidationError("Full name is required (up to 120 characters).")
    email = str(data.get("email") or "").strip() or None
    if email and ("@" not in email or " " in email):
        raise ValidationError("Email address looks invalid.")
    status = str(data.get("employment_status") or "regular").strip()
    if status not in EMPLOYMENT:
        raise ValidationError("Employment status is not recognised.")
    legacy = str(data.get("legacy_teacher_id") or "").strip() or None
    branch = str(data.get("department_branch_id") or "").strip() or None
    return {"faculty_code": code, "full_name": name, "email": email,
            "employment_status": status, "legacy_teacher_id": legacy,
            "department_branch_id": branch, "designation": data.get("designation") or None}


def _check_links(clean):
    if clean["department_branch_id"]:
        from src.database import am_teachers
        branch = am_teachers.get_branch(clean["department_branch_id"])
        if branch is None:
            raise ValidationError("Department not found.")
        if not branch.get("is_active"):
            raise ValidationError("Cannot assign a teacher to an inactive department.")
    if clean["legacy_teacher_id"]:
        other = repo.find_by_legacy_login(clean["legacy_teacher_id"])
        if other:
            raise ValidationError("That login is already linked to another faculty record.")


def list_teachers(active_only=False):
    require_admin()
    return repo.list_teachers(active_only)


def create_teacher(data):
    actor = require_admin().get("id")
    clean = _clean(data)
    if repo.find_by_code(clean["faculty_code"]):
        raise ValidationError(f"Faculty code {clean['faculty_code']} already exists.")
    _check_links(clean)
    inserted = repo.insert_teacher(clean)
    stored = inserted[0] if inserted else repo.find_by_code(clean["faculty_code"])
    am_audit.write_audit(actor, "create", stored.get("id"), None, clean)
    return stored


def update_teacher(teacher_id, data):
    """Name, email, status, department and login link can change. The faculty code is fixed."""
    actor = require_admin().get("id")
    existing = repo.get_teacher(teacher_id)
    if existing is None:
        raise ValidationError("Faculty record not found.")
    merged = {**existing, **{k: v for k, v in data.items()
                             if k in ("full_name", "email", "employment_status",
                                      "department_branch_id", "legacy_teacher_id", "designation")}}
    clean = _clean(merged)
    if clean["legacy_teacher_id"] != (existing.get("legacy_teacher_id") or None):
        _check_links(clean)
    elif clean["department_branch_id"]:
        _check_links({**clean, "legacy_teacher_id": None})
    updates = {k: clean[k] for k in ("full_name", "email", "employment_status",
                                     "department_branch_id", "legacy_teacher_id", "designation")}
    previous = {k: existing.get(k) for k in updates}
    repo.update_teacher(teacher_id, updates)
    am_audit.write_audit(actor, "update", teacher_id, previous, updates)
    return repo.get_teacher(teacher_id)


def set_teacher_active(teacher_id, active):
    """Soft deactivate or reactivate. Faculty records are never deleted."""
    actor = require_admin().get("id")
    existing = repo.get_teacher(teacher_id)
    if existing is None:
        raise ValidationError("Faculty record not found.")
    repo.update_teacher(teacher_id, {"is_active": bool(active)})
    am_audit.write_audit(actor, "activate" if active else "deactivate", teacher_id,
                         {"is_active": existing.get("is_active")},
                         {"is_active": bool(active)})
    return True
