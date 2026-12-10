"""Timetable entry CRUD for draft versions (admin only).
Read: load_entries. Create: timetable_add_entry. Update: apply_timetable_change.
Delete: timetable_delete_entry (sql/08_timetable_delete.sql).
Python checks give readable messages; the SQL functions are the final guard."""
from src.database.config import supabase
from src.services import timetable_service as ts
from src.services.timetable_validator import Entry, validate

FIELDS = ("weekday", "period_no", "block_len", "kind", "subject_code",
          "subject_name", "faculty_code", "room")


class CrudError(ValueError):
    """The message is safe to show to the admin."""


def _friendly(exc):
    msg = str(getattr(exc, "message", "") or exc)
    if "CLASH" in msg:
        return "Clash: " + msg.split("CLASH:", 1)[-1].strip()
    if "CONFLICT" in msg:
        return "Another change was saved first. Reload and try again."
    if "not draft" in msg:
        return "Only a draft version can be changed."
    if "not found" in msg:
        return "That class no longer exists. Reload the page."
    print(f"timetable crud failed: {type(exc).__name__}")
    return "The database refused the change. Nothing was saved."


def active_sections():
    return (supabase.table("am_sections").select("id,section_code")
            .eq("is_active", True).order("section_code").execute().data or [])


def version_status(version_id):
    rows = (supabase.table("timetable_versions").select("status")
            .eq("id", int(version_id)).limit(1).execute().data or [])
    if not rows:
        raise CrudError("Version not found.")
    return rows[0]["status"]


def read_entries(version_id):
    return ts.load_entries(int(version_id))


def snapshot(entry):
    """Current values as text, the same form the SQL functions compare against."""
    return {f: (None if getattr(entry, f) is None else str(getattr(entry, f))) for f in FIELDS}


def _require_draft(admin_id, version_id):
    ts.require_admin(admin_id)
    if version_status(version_id) != "draft":
        raise CrudError("This version is not a draft, so it cannot be changed. Create a new draft.")


def _clean(fields):
    return {
        "weekday": int(fields["weekday"]),
        "period_no": int(fields["period_no"]),
        "block_len": int(fields["block_len"]),
        "kind": fields["kind"],
        "subject_code": (fields.get("subject_code") or "").strip() or None,
        "subject_name": (fields.get("subject_name") or "").strip() or None,
        "faculty_code": (fields.get("faculty_code") or "").strip() or None,
        "room": (fields.get("room") or "").strip() or None,
    }


def create_entry(admin_id, version_id, section, fields, actor):
    _require_draft(admin_id, version_id)
    data = _clean(fields)
    candidate = Entry(id=None, section_id=str(section["id"]),
                      section_code=section["section_code"], **data)
    errors = validate(candidate, ts.load_entries(int(version_id)))
    if errors:
        raise CrudError("; ".join(errors))
    try:
        res = supabase.rpc("timetable_add_entry", {
            "p_version_id": int(version_id),
            "p_section_id": str(section["id"]),
            "p_weekday": data["weekday"],
            "p_period_no": data["period_no"],
            "p_block_len": data["block_len"],
            "p_kind": data["kind"],
            "p_subject_code": data["subject_code"] or "",
            "p_subject_name": data["subject_name"] or "",
            "p_faculty_code": data["faculty_code"] or "",
            "p_room": data["room"] or "",
            "p_actor": actor,
        }).execute()
    except Exception as exc:
        raise CrudError(_friendly(exc)) from None
    return res.data


def update_entry(admin_id, version_id, entry, fields, actor):
    """Section is not editable here. To move a class, delete it and add it again."""
    _require_draft(admin_id, version_id)
    result = ts.apply_change(admin_id, int(version_id), entry.id,
                             _clean(fields), actor, snapshot(entry))
    if not result["ok"]:
        raise CrudError("; ".join(result["errors"]))
    return result


def delete_entry(admin_id, version_id, entry, actor):
    _require_draft(admin_id, version_id)
    try:
        supabase.rpc("timetable_delete_entry", {
            "p_entry_id": int(entry.id),
            "p_expected": snapshot(entry),
            "p_actor": actor,
        }).execute()
    except Exception as exc:
        raise CrudError(_friendly(exc)) from None
    return True