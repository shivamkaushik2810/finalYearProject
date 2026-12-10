"""Teacher edit/delete requests for subjects. Changes are applied only when an admin approves them."""
from src.analytics.access import require_admin
from src.database.config import supabase
from src.services.authz import teacher_owns_subject


class ChangeError(ValueError):
    """Message is safe to show to the user."""


def _subject(subject_id):
    rows = (supabase.table("subjects").select("subject_id,name,subject_code,course,year,section")
            .eq("subject_id", str(subject_id)).limit(1).execute().data or [])
    if not rows:
        raise ChangeError("Subject not found.")
    return rows[0]


def pending_for_subject(subject_id):
    rows = (supabase.table("subject_change_requests").select("id,request_type,status")
            .eq("subject_id", str(subject_id)).eq("status", "pending").limit(1).execute().data or [])
    return rows[0] if rows else None


def impact(subject_id):
    sid = str(subject_id)
    att = (supabase.table("attendance_logs").select("student_id", count="exact")
           .eq("subject_id", sid).limit(1).execute().count or 0)
    marks = (supabase.table("marks").select("id", count="exact")
             .eq("subject_id", sid).limit(1).execute().count or 0)
    return {"attendance": att, "marks": marks}


def _submit(teacher_id, subject_id, request_type, reason, row_extra):
    if not teacher_owns_subject(teacher_id, subject_id):
        raise ChangeError("You can only change your own subjects.")
    if pending_for_subject(subject_id):
        raise ChangeError("A change for this subject is already waiting for admin approval.")
    reason = (reason or "").strip()
    if len(reason) < 5:
        raise ChangeError("Give a reason (at least 5 characters).")
    sub = _subject(subject_id)
    row = {
        "subject_id": str(subject_id), "requested_by": str(teacher_id),
        "request_type": request_type, "reason": reason,
        "snapshot": {"name": sub["name"], "subject_code": sub["subject_code"],
                     "course": sub.get("course"), "year": sub.get("year"),
                     "section": sub.get("section"), "impact": impact(subject_id)},
        **row_extra,
    }
    try:
        supabase.table("subject_change_requests").insert(row).execute()
    except Exception as exc:
        print(f"subject change insert failed: {type(exc).__name__}")
        raise ChangeError("Could not send the request. Please try again.") from None


def request_edit(teacher_id, subject_id, new_code, new_name, reason):
    code = (new_code or "").strip().upper()
    name = (new_name or "").strip()
    sub = _subject(subject_id)
    if not code and not name:
        raise ChangeError("Enter a new code or name.")
    if code and not (2 <= len(code) <= 20):
        raise ChangeError("The subject code must be 2 to 20 characters.")
    if name and not (2 <= len(name) <= 120):
        raise ChangeError("The subject name must be 2 to 120 characters.")
    if code and code != (sub["subject_code"] or "").upper():
        # the code must stay unique within the same course, year and section
        others = (supabase.table("subjects").select("subject_id,subject_code")
                  .eq("course", sub.get("course")).eq("year", sub.get("year"))
                  .eq("section", sub.get("section")).execute().data or [])
        if any((o["subject_code"] or "").upper() == code and str(o["subject_id"]) != str(subject_id)
               for o in others):
            raise ChangeError(f"Another subject in this class already uses the code {code}.")
    _submit(teacher_id, subject_id, "edit", reason,
            {"new_subject_code": code or None, "new_subject_name": name or None})


def request_delete(teacher_id, subject_id, reason):
    _submit(teacher_id, subject_id, "delete", reason, {})


def list_pending():
    require_admin()
    return (supabase.table("subject_change_requests").select("*")
            .eq("status", "pending").order("created_at").execute().data or [])


def approve(request_id):
    admin = require_admin()
    try:
        res = supabase.rpc("approve_subject_change", {
            "p_request_id": int(request_id), "p_admin_id": int(admin["id"]),
            "p_note": "approved"}).execute()
    except Exception as exc:
        print(f"approve_subject_change failed: {type(exc).__name__}: {exc}")
        raise ChangeError("The change could not be applied. Nothing was deleted.") from None
    return res.data


def reject(request_id, note):
    admin = require_admin()
    note = (note or "").strip()
    if len(note) < 5:
        raise ChangeError("Give a reason for rejecting (at least 5 characters).")
    supabase.table("subject_change_requests").update({
        "status": "rejected", "reviewed_by": str(admin["id"]),
        "review_note": note, "reviewed_at": "now()"}).eq("id", int(request_id)).eq("status", "pending").execute()