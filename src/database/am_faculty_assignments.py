from src.database.config import supabase

TABLE = "am_faculty_assignments"


def list_assignments(section_id=None, teacher_id=None, status=None):
    q = supabase.table(TABLE).select("*").order("effective_from")
    if section_id:
        q = q.eq("section_id", str(section_id))
    if teacher_id:
        q = q.eq("teacher_id", str(teacher_id))
    if status:
        q = q.eq("status", status)
    return q.execute().data or []


def get_assignment(assignment_id):
    rows = supabase.table(TABLE).select("*").eq("id", str(assignment_id)).limit(1).execute().data or []
    return rows[0] if rows else None


def find_active_primary(section_id, subject_id):
    rows = (supabase.table(TABLE).select("*")
            .eq("section_id", str(section_id)).eq("subject_id", str(subject_id))
            .eq("assignment_type", "primary").eq("status", "active")
            .limit(1).execute().data or [])
    return rows[0] if rows else None


def insert_assignment(row):
    row = {"status": "active", **row}
    return supabase.table(TABLE).insert(row).execute().data or []


def update_assignment(assignment_id, values):
    return supabase.table(TABLE).update(values).eq("id", str(assignment_id)).execute().data or []
