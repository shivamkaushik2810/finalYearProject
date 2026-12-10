from src.database.config import supabase

TABLE = "am_teachers"


def list_teachers(active_only=False):
    q = supabase.table(TABLE).select("*").order("faculty_code")
    if active_only:
        q = q.eq("is_active", True)
    return q.execute().data or []


def get_teacher(teacher_id):
    rows = supabase.table(TABLE).select("*").eq("id", str(teacher_id)).limit(1).execute().data or []
    return rows[0] if rows else None


def find_by_code(faculty_code):
    rows = (supabase.table(TABLE).select("*").eq("faculty_code", faculty_code)
            .limit(1).execute().data or [])
    return rows[0] if rows else None


def find_by_legacy_login(legacy_teacher_id):
    rows = (supabase.table(TABLE).select("*")
            .eq("legacy_teacher_id", str(legacy_teacher_id)).limit(1).execute().data or [])
    return rows[0] if rows else None


def get_branch(branch_id):
    """Read-only lookup, used to check the department exists."""
    rows = (supabase.table("am_branches").select("id,is_active")
            .eq("id", str(branch_id)).limit(1).execute().data or [])
    return rows[0] if rows else None


def insert_teacher(row):
    return supabase.table(TABLE).insert(row).execute().data or []


def update_teacher(teacher_id, values):
    return supabase.table(TABLE).update(values).eq("id", str(teacher_id)).execute().data or []
