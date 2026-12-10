from datetime import date
from src.database.config import supabase


def list_sessions():
    """Academic sessions from the Academic Master, newest first.
    Returns [{'code': '2027-28', 'start': date, 'end': date}]."""
    rows = supabase.table("academic_sessions") \
        .select("code, start_date, end_date") \
        .order("start_date", desc=True).execute().data or []
    out = []
    for r in rows:
        try:
            out.append({
                "code": str(r["code"]),
                "start": date.fromisoformat(str(r["start_date"])[:10]),
                "end": date.fromisoformat(str(r["end_date"])[:10]),
            })
        except (KeyError, TypeError, ValueError):
            continue
    return out


def in_session(ts, session):
    """True if a timestamp string falls inside the session's dates (inclusive)."""
    try:
        day = date.fromisoformat(str(ts)[:10])
    except ValueError:
        return False
    return session["start"] <= day <= session["end"]