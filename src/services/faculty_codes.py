"""One source of truth for faculty codes: the `faculty` table.

Returns each active faculty row with its code, display name and optional login link.
Used by the timetable editor, the published-timetable reader and faculty availability.
Blank codes are dropped; a code is listed once.
"""
from src.database.config import supabase


def active_faculty():
    """[{code, name, teacher_id, admin_id}] for active faculty, sorted by code."""
    rows = (supabase.table("faculty")
            .select("faculty_code,name,teacher_id,admin_id,is_active")
            .eq("is_active", True).order("faculty_code")
            .execute().data or [])
    out, seen = [], set()
    for r in rows:
        code = str(r.get("faculty_code") or "").strip()
        if not code or code in seen:
            continue
        seen.add(code)
        out.append({
            "code": code,
            "name": (r.get("name") or "").strip() or code,
            "teacher_id": r.get("teacher_id"),
            "admin_id": r.get("admin_id"),
        })
    return out


def code_names():
    """{code: display name}. A blank name shows the code instead."""
    return {f["code"]: ((f.get("name") or "").strip() or f["code"])
            for f in active_faculty()}


def teacher_for_code(code):
    """teacher_id linked to this code, or None (timetable-only faculty, or an admin)."""
    for f in active_faculty():
        if f["code"] == code:
            return f["teacher_id"]
    return None


def code_for_teacher(teacher_id):
    """Faculty code linked to a teacher login, or None."""
    if not teacher_id:
        return None
    for f in active_faculty():
        if f["teacher_id"] and str(f["teacher_id"]) == str(teacher_id):
            return f["code"]
    return None
