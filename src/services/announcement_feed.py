"""Recent announcements for the subjects a student is enrolled in. Read-only."""
from datetime import datetime, timedelta, timezone

from src.database.config import supabase

WINDOW_DAYS = 14


def recent_announcements(student_id, limit=20):
    """Only announcements for subjects this student is enrolled in. Filtered in code, because
    the server key bypasses row-level security."""
    subs = (supabase.table("subject_students").select("subject_id")
            .eq("student_id", str(student_id)).execute().data or [])
    ids = [str(s["subject_id"]) for s in subs if s.get("subject_id") is not None]
    if not ids:
        return []
    since = (datetime.now(timezone.utc) - timedelta(days=WINDOW_DAYS)).isoformat()
    rows = (supabase.table("announcements")
            .select("id, subject_id, title, message, created_at")
            .in_("subject_id", ids)
            .gte("created_at", since)
            .order("created_at", desc=True)
            .limit(limit).execute().data or [])
    if not rows:
        return []
    names = {}
    sub_ids = sorted({str(r["subject_id"]) for r in rows})
    for s in (supabase.table("subjects").select("subject_id, name")
              .in_("subject_id", sub_ids).execute().data or []):
        names[str(s["subject_id"])] = s.get("name") or ""
    for r in rows:
        r["subject_name"] = names.get(str(r["subject_id"]), "")
    return rows
