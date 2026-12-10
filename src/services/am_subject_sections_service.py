from src.analytics.access import require_admin
from src.database import am_audit
from src.database import am_sections as sections
from src.database import am_subjects as subjects
from src.database import am_subject_sections as repo
from src.services.am_courses_service import ValidationError


def _clean(data):
    section_id = str(data.get("section_id") or "").strip()
    subject_id = str(data.get("subject_id") or "").strip()
    if not section_id or not subject_id:
        raise ValidationError("A section and a subject are required.")
    try:
        periods = int(data.get("weekly_periods"))
    except (TypeError, ValueError):
        raise ValidationError("Weekly periods must be a whole number.")
    if not 0 <= periods <= 30:
        raise ValidationError("Weekly periods must be between 0 and 30.")
    return {"section_id": section_id, "subject_id": subject_id, "weekly_periods": periods,
            "is_mandatory": bool(data.get("is_mandatory", True))}


def _check_match(clean):
    """Mirrors the database triggers am_check_subject_section and am_check_subject_course."""
    section = sections.get_section(clean["section_id"])
    if section is None:
        raise ValidationError("Section not found.")
    if not section.get("is_active"):
        raise ValidationError("Cannot map subjects to an inactive section.")
    subject = subjects.get_subject(clean["subject_id"])
    if subject is None:
        raise ValidationError("Subject not found.")
    if not subject.get("is_active"):
        raise ValidationError("Cannot map an inactive subject.")
    if str(section.get("course_id")) != str(subject.get("course_id")):
        raise ValidationError("Course mismatch: section and subject belong to different courses.")
    if int(section.get("semester_number")) != int(subject.get("semester_number")):
        raise ValidationError(
            f"Semester mismatch: section is semester {section.get('semester_number')}, "
            f"subject is semester {subject.get('semester_number')}.")


def list_mappings(section_id=None, subject_id=None):
    require_admin()
    return repo.list_mappings(section_id, subject_id)


def map_subject(data):
    actor = require_admin().get("id")
    clean = _clean(data)
    _check_match(clean)
    if repo.find_mapping(clean["section_id"], clean["subject_id"]):
        raise ValidationError("This subject is already mapped to this section.")
    inserted = repo.insert_mapping(clean)
    stored = inserted[0] if inserted else repo.find_mapping(clean["section_id"], clean["subject_id"])
    am_audit.write_audit(actor, "create", stored.get("id"), None, clean)
    return stored


def update_mapping(mapping_id, data):
    """Only periods and mandatory flag can change. The section and subject are fixed."""
    actor = require_admin().get("id")
    existing = repo.list_mappings()
    current = next((m for m in existing if str(m.get("id")) == str(mapping_id)), None)
    if current is None:
        raise ValidationError("Mapping not found.")
    merged = {**current, "weekly_periods": data.get("weekly_periods", current.get("weekly_periods")),
              "is_mandatory": data.get("is_mandatory", current.get("is_mandatory"))}
    clean = _clean(merged)
    updates = {"weekly_periods": clean["weekly_periods"], "is_mandatory": clean["is_mandatory"]}
    previous = {k: current.get(k) for k in updates}
    repo.update_mapping(mapping_id, updates)
    am_audit.write_audit(actor, "update", mapping_id, previous, updates)
    return True


def unmap_subject(mapping_id):
    """Removes a mapping that was created in error. Refused once assignments exist (checked by caller)."""
    actor = require_admin().get("id")
    current = next((m for m in repo.list_mappings() if str(m.get("id")) == str(mapping_id)), None)
    if current is None:
        raise ValidationError("Mapping not found.")
    repo.delete_mapping(mapping_id)
    am_audit.write_audit(actor, "delete", mapping_id, current, None)
    return True
