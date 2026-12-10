"""Promotion wizard backend. Thin wrappers over the database functions.
Nothing here writes directly to students; the commit function does, in one transaction."""
from src.analytics.access import require_admin
from src.database.config import supabase
from src.services.am_courses_service import ValidationError


def _rpc(name, params):
    try:
        return supabase.rpc(name, params).execute().data
    except Exception as exc:
        msg = str(exc)
        print(f"{name} failed: {type(exc).__name__}")
        if "Could not find the function" in msg or "does not exist" in msg:
            raise ValidationError("Promotion functions are not installed in the database yet.")
        raise ValidationError(msg[:300] if msg else "The database refused the promotion.")


def function_installed():
    try:
        supabase.rpc("promotion_preview", {"p_from": None, "p_to": None}).execute()
        return True
    except Exception as exc:
        return "does not exist" not in str(exc) and "Could not find" not in str(exc)


def preview(from_id, to_id):
    require_admin()
    rows = _rpc("promotion_preview", {"p_from": str(from_id), "p_to": str(to_id)}) or []
    return rows


def commit(from_id, to_id, assignments, actor):
    require_admin()
    res = _rpc("promotion_commit", {
        "p_from": str(from_id), "p_to": str(to_id),
        "p_assignments": assignments, "p_actor": str(actor)})
    return res


def rollback(batch_id, actor):
    require_admin()
    return _rpc("promotion_rollback", {"p_batch": str(batch_id), "p_actor": str(actor)})


def target_sections(to_id):
    """Active sections in the new session, grouped by year number, for the assignment dropdowns."""
    require_admin()
    secs = (supabase.table("am_sections")
            .select("id,section_code,course_id,academic_year_id,is_active")
            .eq("academic_session_id", str(to_id)).eq("is_active", True)
            .execute().data or [])
    return secs

def batches():
    """One row per committed promotion batch, newest first. Read-only."""
    require_admin()
    rows = (supabase.table("promotion_log")
            .select("batch_id,action,from_session_id,to_session_id,actor,committed_at")
            .in_("action", ["promote", "graduate"])
            .order("committed_at", desc=True)
            .limit(500).execute().data or [])
    seen, out = set(), []
    for r in rows:
        b = str(r["batch_id"])
        if b in seen:
            continue
        seen.add(b)
        out.append(r)
    rolled = {str(r["batch_id"]) for r in (supabase.table("promotion_log")
              .select("batch_id").eq("action", "rollback_restore").execute().data or [])}
    for r in out:
        r["rolled_back"] = str(r["batch_id"]) in rolled
    return out