"""Read-only comparison of a timetable version with master data. Never writes."""
from src.analytics.access import require_admin
from src.database.config import supabase


def _rows(table, cols, **eq):
    q = supabase.table(table).select(cols)
    for k, v in eq.items():
        q = q.eq(k, v)
    return q.execute().data or []


def compare(entries, legacy_sections, am_sections, am_subjects, am_teachers, mappings, assignments):
    """Pure comparison. Returns lists of differences; changes nothing."""
    legacy_code = {str(s["id"]): s.get("code") for s in legacy_sections}
    am_sec = {str(s["id"]): s.get("section_code") for s in am_sections}
    am_sub = {str(s["id"]): s.get("subject_code") for s in am_subjects}
    active_teachers = {t.get("faculty_code") for t in am_teachers if t.get("is_active")}

    mapped = {(am_sec.get(str(m["section_id"])), am_sub.get(str(m["subject_id"]))) for m in mappings}
    assigned = {(am_sec.get(str(a["section_id"])), am_sub.get(str(a["subject_id"])))
                for a in assignments if a.get("status") == "active"}

    draft = {}
    for e in entries:
        key = (legacy_code.get(str(e["section_id"])), e.get("subject_code"))
        draft.setdefault(key, set()).add(e.get("faculty_code"))

    return {
        "draft_pairs": len(draft),
        "not_in_master": sorted(k for k in draft if k not in mapped),
        "no_active_assignment": sorted(k for k in draft if k not in assigned),
        "unknown_faculty": sorted({f for fs in draft.values() for f in fs
                                   if f and f not in active_teachers}),
    }


def build_report(version_id):
    """Reads everything it needs with select only, then compares. Writes nothing."""
    require_admin()
    entries = _rows("timetable_entries", "section_id,subject_code,faculty_code", version_id=version_id)
    return compare(
        entries,
        _rows("sections", "id,code"),
        _rows("am_sections", "id,section_code"),
        _rows("am_subjects", "id,subject_code"),
        _rows("am_teachers", "faculty_code,is_active"),
        _rows("am_subject_sections", "section_id,subject_id"),
        _rows("am_faculty_assignments", "section_id,subject_id,status"),
    )
