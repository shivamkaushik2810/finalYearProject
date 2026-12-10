"""Read-only access to the PUBLISHED timetable for students, parents and teachers.
Drafts are never read here. Publishing is the only way a version becomes visible to portal users."""
import re

from src.database.config import supabase
from src.services.timetable_service import load_entries, require_admin


class PublishError(ValueError):
    """A rule was broken. The message is safe to show to the user."""


def published_version():
    rows = (supabase.table("timetable_versions").select("id,label,published_at")
            .eq("status", "published").limit(1).execute().data or [])
    return rows[0] if rows else None


def published_entries(version_id):
    return load_entries(version_id)


def section_code_for_student(year, section):
    """Maps a student's year and section to the timetable section code.
    Year 1 codes are the section itself (A, C1, P1). Years 2 to 4 are the year digit
    followed by the letter (2A, 3D, 4D). A section already carrying the year digit is used as-is."""
    sec = str(section or "").strip().upper()
    digits = re.sub(r"\D", "", str(year or ""))
    if not digits or not sec:
        return None
    if digits == "1":
        return sec
    if sec.startswith(digits):
        return sec
    return f"{digits}{sec}"


def teacher_code_for(teacher_id):
    from src.services.faculty_codes import code_for_teacher
    return code_for_teacher(teacher_id)


def _norm_section(code):
    return re.sub(r"[^A-Z0-9]", "", str(code or "").upper())


def entries_for_section(entries, section_code):
    want = _norm_section(section_code)
    return [e for e in entries if _norm_section(e.section_code) == want]


def entries_for_teacher(entries, code):
    return [e for e in entries if e.faculty_code == code]


def publish_version(admin_id, version_id):
    """Dry-run first. Publish only when the dry run reports no issues."""
    require_admin(admin_id)
    args = {"p_version_id": int(version_id), "p_admin_id": int(admin_id)}
    try:
        check = supabase.rpc("publish_full_timetable", {**args, "p_dry_run": True}).execute().data
        if isinstance(check, list):
            check = check[0] if check else {}
        issues = (check or {}).get("issues") or []
        if issues:
            rules = ", ".join(sorted({i.get("rule", "unknown") for i in issues}))
            raise PublishError(f"Not published. Fix these first: {rules}.")
        supabase.rpc("publish_full_timetable", {**args, "p_dry_run": False}).execute()
    except PublishError:
        raise
    except Exception as exc:
        msg = str(exc)
        print(f"publish failed: {type(exc).__name__}: {msg[:200]}")
        if "Only a draft" in msg:
            raise PublishError("Only a draft can be published.") from exc
        if "no entries" in msg:
            raise PublishError("An empty timetable cannot be published.") from exc
        raise PublishError("The database refused the publish. Nothing changed.") from exc
    return True