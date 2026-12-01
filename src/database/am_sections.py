from src.database.config import supabase

TABLE = "am_sections"


def list_sections(session_id=None, course_id=None, active_only=False):
    q = supabase.table(TABLE).select("*").order("section_code")
    if session_id:
        q = q.eq("academic_session_id", str(session_id))
    if course_id:
        q = q.eq("course_id", str(course_id))
    if active_only:
        q = q.eq("is_active", True)
    return q.execute().data or []


def get_section(section_id):
    rows = supabase.table(TABLE).select("*").eq("id", str(section_id)).limit(1).execute().data or []
    return rows[0] if rows else None


def get_session(session_id):
    """Read-only lookup of an academic session (am_sessions is managed elsewhere)."""
    rows = (supabase.table("am_sessions").select("*")
            .eq("id", str(session_id)).limit(1).execute().data or [])
    return rows[0] if rows else None


def find_section(session_id, branch_id, year_id, section_code):
    rows = (supabase.table(TABLE).select("*")
            .eq("academic_session_id", str(session_id))
            .eq("branch_id", str(branch_id))
            .eq("academic_year_id", str(year_id))
            .eq("section_code", section_code)
            .limit(1).execute().data or [])
    return rows[0] if rows else None


def insert_section(row):
    return supabase.table(TABLE).insert(row).execute().data or []


def update_section(section_id, values):
    return supabase.table(TABLE).update(values).eq("id", str(section_id)).execute().data or []
