"""Values allowed in teacher filters, read from Academic Master (active rows only)."""
from src.database.config import supabase


def allowed_values():
    secs = supabase.table("am_sections").select("section_code").eq("is_active", True).execute().data or []
    yrs = supabase.table("am_academic_years").select("year_number").eq("is_active", True).execute().data or []
    crs = supabase.table("am_courses").select("course_name").eq("is_active", True).execute().data or []
    return {
        "section": {r["section_code"].strip() for r in secs if r.get("section_code")},
        "year": {str(r["year_number"]) for r in yrs},
        "course": {r["course_name"].strip() for r in crs if r.get("course_name")},
    }