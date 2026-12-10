"""Raw access to subject_requests and the duplicate checks against subjects."""
from src.database.config import supabase

REQUESTS = "subject_requests"
SUBJECTS = "subjects"


def insert_request(row):
    return supabase.table(REQUESTS).insert(row).execute().data or []


def pending_exists(code, course, year, section):
    rows = (supabase.table(REQUESTS).select("id")
            .eq("status", "pending").eq("subject_code", code)
            .eq("course_name", course).eq("year", year).eq("section", section)
            .limit(1).execute().data or [])
    return bool(rows)


def live_subject_exists(code, course, year, section):
    rows = (supabase.table(SUBJECTS).select("subject_id")
            .eq("subject_code", code).eq("course", course)
            .eq("year", year).eq("section", section)
            .limit(1).execute().data or [])
    return bool(rows)


def list_for_teacher(teacher_id):
    return (supabase.table(REQUESTS).select("*")
            .eq("requested_by", str(teacher_id))
            .order("created_at", desc=True).limit(100)
            .execute().data or [])