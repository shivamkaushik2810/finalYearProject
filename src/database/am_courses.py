from src.database.config import supabase

TABLE = "am_courses"


def list_courses(active_only=False):
    q = supabase.table(TABLE).select("*").order("course_code")
    if active_only:
        q = q.eq("is_active", True)
    return q.execute().data or []


def get_course(course_id):
    rows = supabase.table(TABLE).select("*").eq("id", str(course_id)).limit(1).execute().data or []
    return rows[0] if rows else None


def find_by_code(course_code):
    rows = (supabase.table(TABLE).select("*").eq("course_code", course_code)
            .limit(1).execute().data or [])
    return rows[0] if rows else None


def insert_course(row):
    return supabase.table(TABLE).insert(row).execute().data or []


def update_course(course_id, values):
    return supabase.table(TABLE).update(values).eq("id", str(course_id)).execute().data or []
