from src.database.config import supabase

TABLE = "am_academic_years"


def list_years(course_id=None, active_only=False):
    q = supabase.table(TABLE).select("*").order("year_number")
    if course_id:
        q = q.eq("course_id", str(course_id))
    if active_only:
        q = q.eq("is_active", True)
    return q.execute().data or []


def get_year(year_id):
    rows = supabase.table(TABLE).select("*").eq("id", str(year_id)).limit(1).execute().data or []
    return rows[0] if rows else None


def find_by_number(course_id, year_number):
    rows = (supabase.table(TABLE).select("*")
            .eq("course_id", str(course_id)).eq("year_number", year_number)
            .limit(1).execute().data or [])
    return rows[0] if rows else None


def insert_year(row):
    return supabase.table(TABLE).insert(row).execute().data or []


def update_year(year_id, values):
    return supabase.table(TABLE).update(values).eq("id", str(year_id)).execute().data or []
