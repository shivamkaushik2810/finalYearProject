"""Duplicate checks for student registration. Read-only."""
from src.database.config import supabase


def roll_taken(roll_no):
    roll = (roll_no or "").strip()
    if not roll:
        return False
    rows = (supabase.table("students").select("student_id")
            .ilike("roll_no", roll).limit(1).execute().data or [])
    return bool(rows)


def email_taken(email):
    addr = (email or "").strip()
    if not addr:
        return False
    rows = (supabase.table("students").select("student_id")
            .ilike("email", addr).limit(1).execute().data or [])
    return bool(rows)