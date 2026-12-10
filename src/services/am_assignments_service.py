from datetime import date

from src.analytics.access import require_admin
from src.database import am_audit
from src.database import am_faculty_assignments as repo
from src.database import am_sections as sections
from src.database import am_subject_sections as mappings
from src.database import am_subjects as subjects
from src.database import am_teachers as teachers
from src.services import am_eligibility_service as eligibility
from src.services.am_courses_service import ValidationError

TYPES = ("primary", "co_teacher", "substitute")


def _parse_date(value, label):
    try:
        return date.fromisoformat(str(value))
    except (TypeError, ValueError):
        raise ValidationError(f"{label} must be a date (YYYY-MM-DD).")


def _clean(data):
    section_id = str(data.get("section_id") or "").strip()
    subject_id = str(data.get("subject_id") or "").strip()
    teacher_id = str(data.get("teacher_id") or "").strip()
    if not (section_id and subject_id and teacher_id):
        raise ValidationError("A section, subject and teacher are required.")
    kind = str(data.get("assignment_type") or "primary").strip()
    if kind not in TYPES:
        raise ValidationError("Assignment type must be primary, co_teacher or substitute.")
    start = _parse_date(data.get("effective_from"), "Start date")
    end = data.get("effective_to")
    end = _parse_date(end, "End date") if end not in (None, "") else None
    if end and end < start:
        raise ValidationError("End date cannot be before the start date.")
    return {"section_id": section_id, "subject_id": subject_id, "teacher_id": teacher_id,
            "assignment_type": kind, "effective_from": start.isoformat(),
            "effective_to": end.isoformat() if end else None,
            "academic_session_id": str(data.get("academic_session_id") or "").strip() or None}


def _check_rules(clean):
    """Mirrors the database trigger am_check_assignment for active rows."""
    teacher = teachers.get_teacher(clean["teacher_id"])
    if teacher is None:
        raise ValidationError("Faculty record not found.")
    if not teacher.get("is_active"):
        raise ValidationError("Teacher is inactive.")
    if not eligibility.is_approved(clean["teacher_id"], clean["subject_id"]):
        raise ValidationError("Teacher is not approved for this subject.")
    section = sections.get_section(clean["section_id"])
    if section is None:
        raise ValidationError("Section not found.")
    if clean["academic_session_id"] and str(section.get("academic_session_id")) != clean["academic_session_id"]:
        raise ValidationError("Session mismatch: the section belongs to a different academic session.")
    if not mappings.list_mappings(clean["section_id"], clean["subject_id"]):
        raise ValidationError("Subject is not mapped to this section.")


def list_assignments(section_id=None, teacher_id=None, status=None):
    require_admin()
    return repo.list_assignments(section_id, teacher_id, status)


def assign(data):
    actor = require_admin().get("id")
    clean = _clean(data)
    section = sections.get_section(clean["section_id"])
    if section is None:
        raise ValidationError("Section not found.")
    # The section already belongs to a session, so read it from the section.
    if not clean.get("academic_session_id"):
        clean["academic_session_id"] = str(section["academic_session_id"])
    _check_rules(clean)
    clean["status"] = "active"
    clean["assigned_by"] = str(actor)
    try:
        inserted = repo.insert_assignment(clean)
    except Exception as exc:
        msg = str(getattr(exc, "message", None) or exc)
        print(f"assignment insert failed: {type(exc).__name__}: {msg[:200]}")
        for phrase, friendly in (
            ("not approved", "This teacher is not approved for this subject yet."),
            ("not mapped", "This subject is not mapped to this section yet."),
            ("inactive", "This teacher's faculty record is inactive."),
            ("am_fa_one_active_primary", "This section already has an active primary teacher for this subject. Choose a different section, or end the current assignment in this section first."),
        ):
            if phrase in msg:
                raise ValidationError(friendly)
        raise ValidationError("Could not save this assignment. Check the details and try again.")
    stored = inserted[0] if inserted else None
    am_audit.write_audit(actor, "assign", stored.get("id") if stored else None, None, clean)
    return stored


def end_assignment(assignment_id, end_date):
    """Ends an active assignment. The row is kept as history, never deleted."""
    actor = require_admin().get("id")
    existing = repo.get_assignment(assignment_id)
    if existing is None:
        raise ValidationError("Assignment not found.")
    if existing.get("status") != "active":
        raise ValidationError("Only an active assignment can be ended.")
    end = _parse_date(end_date, "End date")
    if end < date.fromisoformat(str(existing["effective_from"])):
        raise ValidationError("End date cannot be before the start date.")
    updates = {"status": "ended", "effective_to": end.isoformat()}
    previous = {"status": existing.get("status"), "effective_to": existing.get("effective_to")}
    repo.update_assignment(assignment_id, updates)
    am_audit.write_audit(actor, "end", assignment_id, previous, updates)
    return True