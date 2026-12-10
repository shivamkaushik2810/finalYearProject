from src.database.config import supabase

TABLE = "am_teacher_eligibility"


def list_eligibility(teacher_id=None, subject_id=None, status=None):
    q = supabase.table(TABLE).select("*")
    if teacher_id:
        q = q.eq("teacher_id", str(teacher_id))
    if subject_id:
        q = q.eq("subject_id", str(subject_id))
    if status:
        q = q.eq("approval_status", status)
    return q.execute().data or []


def get_eligibility(elig_id):
    rows = supabase.table(TABLE).select("*").eq("id", str(elig_id)).limit(1).execute().data or []
    return rows[0] if rows else None


def find_pair(teacher_id, subject_id):
    rows = (supabase.table(TABLE).select("*")
            .eq("teacher_id", str(teacher_id)).eq("subject_id", str(subject_id))
            .limit(1).execute().data or [])
    return rows[0] if rows else None


def insert_eligibility(row):
    return supabase.table(TABLE).insert(row).execute().data or []


def update_eligibility(elig_id, values):
    return supabase.table(TABLE).update(values).eq("id", str(elig_id)).execute().data or []
