"""In-portal notifications. Written when attendance is confirmed, read by the student portal."""
import logging
from datetime import datetime, timezone

from src.database.config import supabase

log = logging.getLogger("snapclass.notify")
MAX_BATCH = 500


def _subject_name(subject_id, cache):
    if subject_id not in cache:
        try:
            r = supabase.table("subjects").select("name").eq("subject_id", subject_id).limit(1).execute()
            cache[subject_id] = (r.data or [{}])[0].get("name") or "your class"
        except Exception:
            cache[subject_id] = "your class"
    return cache[subject_id]


def notify_portal(inserted):
    """One notification per NEWLY inserted attendance row. Returns True on success, False on failure.
    Never raises, so attendance is never rolled back because of a notification error."""
    if not inserted:
        return True
    try:
        names, rows = {}, []
        for r in inserted:
            present = bool(r.get("is_present"))
            when = str(r.get("timestamp") or "")[:16].replace("T", " ")
            name = _subject_name(r.get("subject_id"), names)
            rows.append({
                "student_id": str(r["student_id"]),
                "subject_id": str(r.get("subject_id")),
                "kind": "present" if present else "absent",
                "title": f"{'Present' if present else 'Absent'} in {name}",
                "body": f"Recorded at {when}" if when else None,
            })
        for i in range(0, len(rows), MAX_BATCH):
            supabase.table("student_notifications").insert(rows[i:i + MAX_BATCH]).execute()
        return True
    except Exception as e:
        log.exception("portal notifications failed: %s", type(e).__name__)
        return False


def unread_for_student(student_id, limit=20):
    res = (supabase.table("student_notifications")
           .select("id, kind, title, body, created_at")
           .eq("student_id", str(student_id))
           .is_("read_at", "null")
           .order("created_at", desc=True)
           .limit(limit).execute())
    return res.data or []


def mark_all_read(student_id):
    (supabase.table("student_notifications")
     .update({"read_at": datetime.now(timezone.utc).isoformat()})
     .eq("student_id", str(student_id))
     .is_("read_at", "null").execute())
