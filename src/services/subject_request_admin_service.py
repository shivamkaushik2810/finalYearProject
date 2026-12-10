"""Admin decisions on teacher subject requests. The database function does the writes atomically."""
from src.analytics.access import require_admin
from src.database.config import supabase
from src.services.subject_request_service import RequestError

SUBJECT_TYPES = ("Theory", "Practical", "Lab", "Elective", "Project", "Other")
KNOWN = ("Request is", "Request not found", "Semester", "Weekly periods", "Invalid subject type",
         "Section not found", "Year ", "Course ", "No active faculty", "Actor is required")


def _friendly(exc):
    msg = str(getattr(exc, "message", None) or exc).strip()
    low = msg.lower()
    if "duplicate key" in low or "unique" in low:
        return "This subject code already exists in the chosen class."
    if any(k in msg for k in KNOWN):
        return msg[:300]
    print(f"subject request admin failed: {type(exc).__name__}")
    return "Could not complete this change. Nothing was saved."


def list_pending():
    require_admin()
    return (supabase.table("subject_requests").select("*")
            .eq("status", "pending").order("created_at")
            .execute().data or [])


def approve_request(request_id, section_id, semester, subject_type, credits, weekly_periods):
    admin = require_admin()
    actor = str(admin.get("id") or "")
    try:
        semester, weekly = int(semester), int(weekly_periods)
    except (TypeError, ValueError):
        raise RequestError("Semester and weekly periods must be whole numbers.")
    if not 1 <= semester <= 12:
        raise RequestError("Semester must be 1 to 12.")
    if not 0 <= weekly <= 30:
        raise RequestError("Weekly periods must be 0 to 30.")
    if subject_type not in SUBJECT_TYPES:
        raise RequestError("Choose a valid subject type.")
    if not section_id:
        raise RequestError("Choose a section.")
    if credits in (None, ""):
        credits = None
    else:
        try:
            credits = float(credits)
        except (TypeError, ValueError):
            raise RequestError("Credits must be a number.")
        if credits < 0:
            raise RequestError("Credits cannot be negative.")
    try:
        res = supabase.rpc("approve_subject_request", {
            "p_request_id": int(request_id), "p_section_id": str(section_id),
            "p_semester": semester, "p_subject_type": subject_type,
            "p_credits": credits, "p_weekly_periods": weekly, "p_actor": actor,
        }).execute()
    except Exception as exc:
        raise RequestError(_friendly(exc)) from exc
    return res.data


def reject_request(request_id, note):
    admin = require_admin()
    note = str(note or "").strip()
    if not 5 <= len(note) <= 300:
        raise RequestError("Give a reason of 5 to 300 characters.")
    try:
        supabase.rpc("reject_subject_request", {
            "p_request_id": int(request_id), "p_note": note,
            "p_actor": str(admin.get("id") or ""),
        }).execute()
    except Exception as exc:
        raise RequestError(_friendly(exc)) from exc
    return True