from src.database.config import supabase

TABLE = "am_subjects"


def list_subjects(course_id=None, active_only=False):
    q = supabase.table(TABLE).select("*").order("subject_code")
    if course_id:
        q = q.eq("course_id", str(course_id))
    if active_only:
        q = q.eq("is_active", True)
    return q.execute().data or []


def get_subject(subject_id):
    rows = supabase.table(TABLE).select("*").eq("id", str(subject_id)).limit(1).execute().data or []
    return rows[0] if rows else None


def find_by_code(course_id, subject_code):
    rows = (supabase.table(TABLE).select("*")
            .eq("course_id", str(course_id)).eq("subject_code", subject_code)
            .limit(1).execute().data or [])
    return rows[0] if rows else None


def insert_subject(row):
    return supabase.table(TABLE).insert(row).execute().data or []


def update_subject(subject_id, values):
    return supabase.table(TABLE).update(values).eq("id", str(subject_id)).execute().data or []
