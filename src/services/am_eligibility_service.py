from src.analytics.access import require_admin
from src.database import am_audit
from src.database import am_subjects as subjects
from src.database import am_teachers as teachers
from src.database import am_teacher_eligibility as repo
from src.services.am_courses_service import ValidationError

STATUSES = ("pending", "approved", "revoked")


def _check_pair(teacher_id, subject_id):
    teacher = teachers.get_teacher(teacher_id)
    if teacher is None:
        raise ValidationError("Faculty record not found.")
    if not teacher.get("is_active"):
        raise ValidationError("Cannot grant eligibility to an inactive teacher.")
    subject = subjects.get_subject(subject_id)
    if subject is None:
        raise ValidationError("Subject not found.")
    if not subject.get("is_active"):
        raise ValidationError("Cannot grant eligibility for an inactive subject.")


def list_eligibility(teacher_id=None, subject_id=None, status=None):
    require_admin()
    return repo.list_eligibility(teacher_id, subject_id, status)


def request_eligibility(teacher_id, subject_id, notes=None):
    """Creates a pending eligibility. Pending does not allow assignment."""
    actor = require_admin().get("id")
    teacher_id, subject_id = str(teacher_id or "").strip(), str(subject_id or "").strip()
    if not teacher_id or not subject_id:
        raise ValidationError("A teacher and a subject are required.")
    _check_pair(teacher_id, subject_id)
    if repo.find_pair(teacher_id, subject_id):
        raise ValidationError("This teacher already has an eligibility record for this subject.")
    row = {"teacher_id": teacher_id, "subject_id": subject_id,
           "approval_status": "pending", "notes": (notes or "").strip() or None}
    inserted = repo.insert_eligibility(row)
    stored = inserted[0] if inserted else repo.find_pair(teacher_id, subject_id)
    am_audit.write_audit(actor, "create", stored.get("id"), None, row)
    return stored


def set_status(elig_id, status, notes=None):
    """Approve, revoke or return to pending. Every change records who made it."""
    actor = require_admin().get("id")
    if status not in STATUSES:
        raise ValidationError("Status must be pending, approved or revoked.")
    existing = repo.get_eligibility(elig_id)
    if existing is None:
        raise ValidationError("Eligibility record not found.")
    if status == "approved":
        _check_pair(existing["teacher_id"], existing["subject_id"])
    updates = {"approval_status": status, "approved_by": str(actor) if status == "approved" else None}
    if notes is not None:
        updates["notes"] = notes.strip() or None
    previous = {k: existing.get(k) for k in updates}
    repo.update_eligibility(elig_id, updates)
    am_audit.write_audit(actor, f"status:{status}", elig_id, previous, updates)
    return repo.get_eligibility(elig_id)


def is_approved(teacher_id, subject_id):
    """Read helper for the assignment step. True only for an approved row."""
    row = repo.find_pair(teacher_id, subject_id)
    return bool(row and row.get("approval_status") == "approved")
