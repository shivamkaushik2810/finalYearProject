"""Academic sessions: list, create and edit codes and dates. Switching the current session is NOT here."""
import re
from datetime import date, datetime
from zoneinfo import ZoneInfo

from src.analytics.access import require_admin
from src.database import am_audit
from src.database.config import supabase
from src.services.am_courses_service import ValidationError

IST = ZoneInfo("Asia/Kolkata")
CODE_RE = re.compile(r"^(\d{4})-(\d{2})$")


def _today():
    return datetime.now(IST).date()


def _parse(value):
    if value in (None, ""):
        return None
    return date.fromisoformat(str(value)[:10])


def validate_session_code(code):
    code = str(code or "").strip()
    m = CODE_RE.match(code)
    if not m:
        raise ValidationError("Session code must look like 2027-28.")
    if int(m.group(2)) != (int(m.group(1)) + 1) % 100:
        raise ValidationError("Session code must cover one year, such as 2027-28.")
    return code


def validate_dates(start, end):
    if start is None or end is None:
        raise ValidationError("Start and end dates are required.")
    if end <= start:
        raise ValidationError("End date must be after the start date.")
    return start, end


def find_overlap(start, end, others):
    """Ranges are inclusive, matching the database constraint."""
    for o in others:
        if o.get("start") is None or o.get("end") is None:
            continue
        if start <= o["end"] and o["start"] <= end:
            return o
    return None


def session_status(is_current, start, end, today):
    if is_current:
        return "Current"
    if start > today:
        return "Upcoming"
    if end < today:
        return "Completed"
    return "In period (not current)"


def _all():
    rows = (supabase.table("am_sessions")
            .select("id,session_code,start_date,end_date,is_current,is_active")
            .order("start_date").execute().data or [])
    out = []
    for r in rows:
        r = dict(r)
        r["start"] = _parse(r.get("start_date"))
        r["end"] = _parse(r.get("end_date"))
        out.append(r)
    return out


def _db_error(exc):
    msg = str(exc).lower()
    print(f"session write failed: {type(exc).__name__}")
    if "no_overlap" in msg or "exclusion" in msg:
        return ValidationError("These dates overlap another session. Nothing was saved.")
    if "dates_valid" in msg:
        return ValidationError("End date must be after the start date. Nothing was saved.")
    if "duplicate" in msg or "unique" in msg:
        return ValidationError("That session code already exists. Nothing was saved.")
    return ValidationError("Could not save the session. Nothing was saved.")


def list_sessions_view(today=None):
    require_admin()
    today = today or _today()
    out = []
    for r in _all():
        out.append({**r, "status": session_status(r["is_current"], r["start"], r["end"], today)})
    return out


def create_session(code, start, end):
    actor = require_admin().get("id")
    code = validate_session_code(code)
    start, end = validate_dates(start, end)
    existing = _all()
    if any(r["session_code"] == code for r in existing):
        raise ValidationError(f"Session {code} already exists.")
    clash = find_overlap(start, end, existing)
    if clash:
        raise ValidationError(
            f"These dates overlap {clash['session_code']} ({clash['start']} to {clash['end']}). Nothing was saved.")
    row = {"session_code": code, "start_date": start.isoformat(), "end_date": end.isoformat(),
           "is_current": False, "is_active": True}
    try:
        inserted = supabase.table("am_sessions").insert(row).execute().data or []
    except Exception as exc:
        raise _db_error(exc) from None
    stored = inserted[0] if inserted else row
    am_audit.write_audit(actor, "create", stored.get("id"), None, row)
    return stored


def update_session(session_id, code, start, end):
    actor = require_admin().get("id")
    everything = _all()
    current = next((r for r in everything if str(r["id"]) == str(session_id)), None)
    if current is None:
        raise ValidationError("Session not found.")
    code = validate_session_code(code)
    start, end = validate_dates(start, end)

    if current["is_current"]:
        if code != current["session_code"]:
            raise ValidationError("The current session's code cannot be changed.")
        if start != current["start"]:
            raise ValidationError("The current session's start date cannot be changed.")
        if end < _today():
            raise ValidationError("The current session cannot end before today. Switch the current session first.")

    others = [r for r in everything if str(r["id"]) != str(session_id)]
    if any(r["session_code"] == code for r in others):
        raise ValidationError(f"Session {code} already exists.")
    clash = find_overlap(start, end, others)
    if clash:
        raise ValidationError(
            f"These dates overlap {clash['session_code']} ({clash['start']} to {clash['end']}). Nothing was saved.")

    previous = {"session_code": current["session_code"],
                "start_date": current["start"].isoformat(), "end_date": current["end"].isoformat()}
    updates = {"session_code": code, "start_date": start.isoformat(), "end_date": end.isoformat()}
    try:
        supabase.table("am_sessions").update(updates).eq("id", str(session_id)).execute()
    except Exception as exc:
        raise _db_error(exc) from None
    am_audit.write_audit(actor, "update", session_id, previous, updates)
    return True