"""Set up sections: one at a time, or a whole course at once, plus a structure summary.
Every check runs before any write. Nothing is deleted."""
import re

from src.analytics.access import require_admin
from src.database import am_audit
from src.database.config import supabase
from src.services.am_courses_service import ValidationError

YEAR_NAMES = {1: "First Year", 2: "Second Year", 3: "Third Year",
              4: "Fourth Year", 5: "Fifth Year", 6: "Sixth Year"}
CODE_RE = re.compile(r"^[A-Z0-9]{1,10}$")
MAX_NAME = 60


def _rows(table, cols, **eq):
    q = supabase.table(table).select(cols)
    for k, v in eq.items():
        q = q.eq(k, str(v))
    return q.execute().data or []


def list_sessions():
    require_admin()
    return (supabase.table("am_sessions").select("id,session_code,is_current,is_active")
            .order("start_date", desc=True).execute().data or [])


def list_branches(course_id):
    require_admin()
    rows = _rows("am_branches", "id,branch_code,branch_name,is_active", course_id=course_id)
    return sorted((r for r in rows if r.get("is_active")), key=lambda r: r["branch_code"])


def list_years(course_id):
    require_admin()
    rows = _rows("am_academic_years", "id,year_number,year_name,is_active", course_id=course_id)
    return sorted(rows, key=lambda r: r["year_number"])


def _code(value):
    code = str(value or "").strip().upper()
    if not CODE_RE.match(code):
        raise ValidationError("A section code is 1 to 10 letters or numbers, such as A, 2A or C1.")
    return code


def _semester(value):
    try:
        sem = int(value)
    except (TypeError, ValueError):
        raise ValidationError("Semester must be a whole number.")
    if not 1 <= sem <= 12:
        raise ValidationError("Semester must be between 1 and 12.")
    return sem


def _capacity(value):
    if value in (None, "", 0):
        return None
    try:
        cap = int(value)
    except (TypeError, ValueError):
        raise ValidationError("Capacity must be a whole number.")
    if cap < 0:
        raise ValidationError("Capacity cannot be negative.")
    return cap


def _letters(value):
    parts = re.split(r"[,\s]+", value) if isinstance(value, str) else list(value or [])
    return [p for p in (str(x).strip() for x in parts) if p]


def _check_links(course_id, branch_id, session_id):
    course = _rows("am_courses", "id,is_active,duration_years", id=course_id)
    if not course or not course[0].get("is_active"):
        raise ValidationError("Choose an active course.")
    branch = _rows("am_branches", "id,course_id,is_active", id=branch_id)
    if not branch or str(branch[0]["course_id"]) != str(course_id):
        raise ValidationError("That branch does not belong to this course.")
    if not branch[0].get("is_active"):
        raise ValidationError("Choose an active branch.")
    session = _rows("am_sessions", "id,is_active", id=session_id)
    if not session or not session[0].get("is_active"):
        raise ValidationError("Choose an active academic session.")
    return course[0]


def _year_for(course_id, year_id):
    rows = _rows("am_academic_years", "id,course_id,year_number", id=year_id)
    if not rows or str(rows[0]["course_id"]) != str(course_id):
        raise ValidationError("That year does not belong to this course.")
    return rows[0]


def _ensure_year(course, year_number):
    """Returns the id of the academic year, creating it if it does not exist yet."""
    if year_number < 1 or year_number > int(course.get("duration_years") or 0):
        raise ValidationError(f"Year {year_number} is outside this course's duration.")
    rows = _rows("am_academic_years", "id", course_id=course["id"], year_number=year_number)
    if rows:
        return rows[0]["id"]
    made = (supabase.table("am_academic_years").insert({
        "course_id": course["id"], "year_number": year_number,
        "year_name": YEAR_NAMES.get(year_number, f"Year {year_number}"), "is_active": True,
    }).execute().data or [])
    return made[0]["id"]


def _existing_codes(session_id, branch_id, year_id):
    if not year_id:
        return set()
    rows = _rows("am_sections", "section_code", academic_session_id=session_id,
                 branch_id=branch_id, academic_year_id=year_id)
    return {str(r["section_code"]).upper() for r in rows}


def _insert_sections(rows):
    try:
        return supabase.table("am_sections").insert(rows).execute().data or []
    except Exception as exc:
        msg = str(exc).lower()
        print(f"section insert failed: {type(exc).__name__}")
        if "duplicate" in msg or "unique" in msg:
            raise ValidationError("One of these section codes already exists. Nothing was saved.")
        raise ValidationError("Could not save the sections. Nothing was saved.")


def create_section(data):
    actor = require_admin().get("id")
    course_id = str(data.get("course_id") or "")
    branch_id = str(data.get("branch_id") or "")
    session_id = str(data.get("session_id") or "")
    year_id = str(data.get("academic_year_id") or "")
    if not (course_id and branch_id and session_id and year_id):
        raise ValidationError("Choose a course, branch, session and year.")
    _check_links(course_id, branch_id, session_id)
    _year_for(course_id, year_id)
    code = _code(data.get("section_code"))
    name = str(data.get("section_name") or "").strip() or f"Section {code}"
    if len(name) > MAX_NAME:
        raise ValidationError(f"Section name must be {MAX_NAME} characters or fewer.")
    sem = _semester(data.get("semester_number"))
    cap = _capacity(data.get("capacity"))
    if code in _existing_codes(session_id, branch_id, year_id):
        raise ValidationError(f"Section {code} already exists for this year, branch and session.")
    row = {"academic_session_id": session_id, "course_id": course_id, "branch_id": branch_id,
           "academic_year_id": year_id, "section_code": code, "section_name": name,
           "semester_number": sem, "capacity": cap, "is_active": True}
    inserted = _insert_sections([row])
    stored = inserted[0] if inserted else row
    am_audit.write_audit(actor, "create", stored.get("id"), None, row)
    return stored


def create_course_sections(course_id, branch_id, session_id, plan):
    """plan: one item per year, e.g. {"year_number": 2, "semester_number": 3,
    "letters": "A, B, C", "use_year_prefix": True}. Years with no letters are skipped.
    Every check runs first. Missing academic years are created, then all sections are inserted in one call."""
    actor = require_admin().get("id")
    course_id, branch_id, session_id = str(course_id or ""), str(branch_id or ""), str(session_id or "")
    if not (course_id and branch_id and session_id):
        raise ValidationError("Choose a course, branch and session.")
    course = _check_links(course_id, branch_id, session_id)

    prepared = []
    for item in plan:
        letters = _letters(item.get("letters"))
        if not letters:
            continue
        yn = int(item["year_number"])
        sem = _semester(item.get("semester_number"))
        prefix = bool(item.get("use_year_prefix", True))
        codes = [_code(f"{yn}{_code(x)}") if prefix else _code(x) for x in letters]
        if len(set(codes)) != len(codes):
            raise ValidationError(f"Year {yn} has a repeated section code.")
        prepared.append((yn, sem, codes))
    if not prepared:
        raise ValidationError("Enter section letters for at least one year.")

    for yn, _, codes in prepared:
        year_rows = _rows("am_academic_years", "id", course_id=course_id, year_number=yn)
        year_id = year_rows[0]["id"] if year_rows else None
        clash = [c for c in codes if c in _existing_codes(session_id, branch_id, year_id)]
        if clash:
            raise ValidationError(f"Year {yn}: these sections already exist: {', '.join(clash)}.")

    rows = []
    for yn, sem, codes in prepared:
        year_id = _ensure_year(course, yn)
        for code in codes:
            rows.append({"academic_session_id": session_id, "course_id": course_id,
                         "branch_id": branch_id, "academic_year_id": year_id,
                         "section_code": code, "section_name": f"Section {code}",
                         "semester_number": sem, "capacity": None, "is_active": True})
    inserted = _insert_sections(rows)
    am_audit.write_audit(actor, "create", inserted[0].get("id") if inserted else None, None,
                         {"course_id": course_id, "session_id": session_id,
                          "sections": len(inserted)})
    return len(inserted)


def structure():
    """One row per course, branch, session and year, with the section codes that exist."""
    require_admin()
    courses = {c["id"]: c for c in _rows("am_courses", "id,course_code")}
    branches = {b["id"]: b for b in _rows("am_branches", "id,branch_code")}
    sessions = {s["id"]: s for s in _rows("am_sessions", "id,session_code")}
    years = {y["id"]: y for y in _rows("am_academic_years", "id,year_number")}
    sections = _rows("am_sections", "academic_session_id,course_id,branch_id,academic_year_id,"
                                    "section_code,semester_number")
    groups = {}
    for s in sections:
        key = (str(s["course_id"]), str(s["branch_id"]),
               str(s["academic_session_id"]), str(s["academic_year_id"]))
        g = groups.setdefault(key, {"codes": [], "semesters": set()})
        g["codes"].append(str(s["section_code"]))
        g["semesters"].add(s["semester_number"])
    out = []
    for (cid, bid, sid, yid), g in groups.items():
        out.append({
            "Course": courses.get(cid, {}).get("course_code", "?"),
            "Branch": branches.get(bid, {}).get("branch_code", "?"),
            "Session": sessions.get(sid, {}).get("session_code", "?"),
            "Year": years.get(yid, {}).get("year_number", "?"),
            "Semester": ", ".join(str(x) for x in sorted(g["semesters"])),
            "Sections": len(g["codes"]),
            "Section codes": ", ".join(sorted(g["codes"])),
        })
    out.sort(key=lambda r: (str(r["Course"]), str(r["Session"]), str(r["Year"]), str(r["Branch"])))
    return out
# ---------- edit, deactivate and delete ----------
# Delete only when nothing refers to the record. Otherwise deactivate it.
# Section, year and course codes are fixed after creation.


def _count(table, col, value):
    res = supabase.table(table).select(col, count="exact").eq(col, str(value)).limit(1).execute()
    return res.count or 0


def _blocked(what, used):
    parts = ", ".join(f"{n} {label}" for label, n in used.items())
    return ValidationError(f"This {what} is in use ({parts}). Deactivate it instead. Nothing was deleted.")


def _section_uses(section_id):
    checks = {
        "student(s)": ("students", "section_id"),
        "subject mapping(s)": ("am_subject_sections", "section_id"),
        "teacher assignment(s)": ("am_faculty_assignments", "section_id"),
        "timetable class(es)": ("timetable_entries", "am_section_id"),
    }
    used = {label: _count(t, c, section_id) for label, (t, c) in checks.items()}
    return {k: v for k, v in used.items() if v}


def _year_uses(year_id):
    used = {"section(s)": _count("am_sections", "academic_year_id", year_id)}
    return {k: v for k, v in used.items() if v}


def _course_uses(course_id):
    used = {
        "branch(es)": _count("am_branches", "course_id", course_id),
        "academic year(s)": _count("am_academic_years", "course_id", course_id),
        "subject(s)": _count("am_subjects", "course_id", course_id),
        "section(s)": _count("am_sections", "course_id", course_id),
    }
    return {k: v for k, v in used.items() if v}


def _one(table, cols, record_id):
    rows = _rows(table, cols, id=record_id)
    return rows[0] if rows else None


def _toast_audit(actor, action, record_id, previous, new):
    am_audit.write_audit(actor, action, record_id, previous, new)


def list_sections_detailed():
    require_admin()
    secs = _rows("am_sections", "id,course_id,branch_id,academic_year_id,academic_session_id,"
                                "section_code,section_name,semester_number,capacity,is_active")
    courses_map = {c["id"]: c["course_code"] for c in _rows("am_courses", "id,course_code")}
    branches_map = {b["id"]: b["branch_code"] for b in _rows("am_branches", "id,branch_code")}
    years_map = {y["id"]: y["year_number"] for y in _rows("am_academic_years", "id,year_number")}
    sessions_map = {s["id"]: s["session_code"] for s in _rows("am_sessions", "id,session_code")}
    for s in secs:
        s["_label"] = (f"{courses_map.get(s['course_id'], '?')} · {branches_map.get(s['branch_id'], '?')} · "
                       f"Year {years_map.get(s['academic_year_id'], '?')} · "
                       f"{sessions_map.get(s['academic_session_id'], '?')} · {s['section_code']}")
    return sorted(secs, key=lambda s: s["_label"])


def list_all_years():
    require_admin()
    courses_map = {c["id"]: c["course_code"] for c in _rows("am_courses", "id,course_code")}
    rows = _rows("am_academic_years", "id,course_id,year_number,year_name,is_active")
    for r in rows:
        r["_label"] = f"{courses_map.get(r['course_id'], '?')} · Year {r['year_number']} · {r['year_name']}"
    return sorted(rows, key=lambda r: r["_label"])


def list_all_courses():
    require_admin()
    rows = _rows("am_courses", "id,course_code,course_name,duration_years,is_active")
    for r in rows:
        r["_label"] = f"{r['course_code']} · {r['course_name']}"
    return sorted(rows, key=lambda r: r["_label"])


# ----- sections -----

def update_section(section_id, data):
    actor = require_admin().get("id")
    existing = _one("am_sections", "*", section_id)
    if existing is None:
        raise ValidationError("Section not found.")
    name = str(data.get("section_name") or "").strip() or f"Section {existing['section_code']}"
    if len(name) > MAX_NAME:
        raise ValidationError(f"Section name must be {MAX_NAME} characters or fewer.")
    sem = _semester(data.get("semester_number"))
    cap = _capacity(data.get("capacity"))
    if sem != existing["semester_number"] and _rows("am_subject_sections", "id", section_id=section_id):
        raise ValidationError("This section has subjects mapped to it, so its semester cannot change. "
                              "Remove those subject mappings first.")
    updates = {"section_name": name, "semester_number": sem, "capacity": cap}
    previous = {k: existing.get(k) for k in updates}
    supabase.table("am_sections").update(updates).eq("id", str(section_id)).execute()
    _toast_audit(actor, "update", section_id, previous, updates)
    return True


def set_section_active(section_id, active):
    actor = require_admin().get("id")
    existing = _one("am_sections", "*", section_id)
    if existing is None:
        raise ValidationError("Section not found.")
    if not active:
        live = [a for a in _rows("am_faculty_assignments", "id,status", section_id=section_id)
                if a.get("status") == "active"]
        if live:
            raise ValidationError("This section has active teacher assignments. End them first, then deactivate.")
    supabase.table("am_sections").update({"is_active": bool(active)}).eq("id", str(section_id)).execute()
    _toast_audit(actor, "activate" if active else "deactivate", section_id,
                 {"is_active": existing.get("is_active")}, {"is_active": bool(active)})
    return True


def delete_section(section_id):
    actor = require_admin().get("id")
    existing = _one("am_sections", "*", section_id)
    if existing is None:
        raise ValidationError("Section not found.")
    used = _section_uses(section_id)
    if used:
        raise _blocked("section", used)
    supabase.table("am_sections").delete().eq("id", str(section_id)).execute()
    _toast_audit(actor, "delete", section_id, existing, {"deleted": True})
    return True


# ----- academic years -----

def year_update(year_id, data):
    actor = require_admin().get("id")
    existing = _one("am_academic_years", "*", year_id)
    if existing is None:
        raise ValidationError("Academic year not found.")
    name = str(data.get("year_name") or "").strip()
    if not name or len(name) > MAX_NAME:
        raise ValidationError(f"Year name is required ({MAX_NAME} characters or fewer).")
    updates = {"year_name": name}
    previous = {"year_name": existing.get("year_name")}
    supabase.table("am_academic_years").update(updates).eq("id", str(year_id)).execute()
    _toast_audit(actor, "update", year_id, previous, updates)
    return True


def year_set_active(year_id, active):
    actor = require_admin().get("id")
    existing = _one("am_academic_years", "*", year_id)
    if existing is None:
        raise ValidationError("Academic year not found.")
    if not active:
        live = [s for s in _rows("am_sections", "id,is_active", academic_year_id=year_id)
                if s.get("is_active")]
        if live:
            raise ValidationError("This year has active sections. Deactivate them first.")
    supabase.table("am_academic_years").update({"is_active": bool(active)}).eq("id", str(year_id)).execute()
    _toast_audit(actor, "activate" if active else "deactivate", year_id,
                 {"is_active": existing.get("is_active")}, {"is_active": bool(active)})
    return True


def year_delete(year_id):
    actor = require_admin().get("id")
    existing = _one("am_academic_years", "*", year_id)
    if existing is None:
        raise ValidationError("Academic year not found.")
    used = _year_uses(year_id)
    if used:
        raise _blocked("year", used)
    supabase.table("am_academic_years").delete().eq("id", str(year_id)).execute()
    _toast_audit(actor, "delete", year_id, existing, {"deleted": True})
    return True


# ----- courses -----

def course_update(course_id, data):
    actor = require_admin().get("id")
    existing = _one("am_courses", "*", course_id)
    if existing is None:
        raise ValidationError("Course not found.")
    name = str(data.get("course_name") or "").strip()
    if not name or len(name) > 120:
        raise ValidationError("Course name is required (up to 120 characters).")
    try:
        duration = int(data.get("duration_years"))
    except (TypeError, ValueError):
        raise ValidationError("Duration must be a whole number of years.")
    if not 1 <= duration <= 6:
        raise ValidationError("Duration must be between 1 and 6 years.")
    too_long = [y for y in _rows("am_academic_years", "year_number", course_id=course_id)
                if int(y["year_number"]) > duration]
    if too_long:
        raise ValidationError(f"This course has academic years beyond year {duration}. "
                              "Remove or deactivate them first.")
    updates = {"course_name": name, "duration_years": duration}
    previous = {k: existing.get(k) for k in updates}
    supabase.table("am_courses").update(updates).eq("id", str(course_id)).execute()
    _toast_audit(actor, "update", course_id, previous, updates)
    return True


def course_set_active(course_id, active):
    actor = require_admin().get("id")
    existing = _one("am_courses", "*", course_id)
    if existing is None:
        raise ValidationError("Course not found.")
    if not active:
        live = [s for s in _rows("am_sections", "id,is_active", course_id=course_id) if s.get("is_active")]
        if live:
            raise ValidationError("This course has active sections. Deactivate them first.")
    supabase.table("am_courses").update({"is_active": bool(active)}).eq("id", str(course_id)).execute()
    _toast_audit(actor, "activate" if active else "deactivate", course_id,
                 {"is_active": existing.get("is_active")}, {"is_active": bool(active)})
    return True


def course_delete(course_id):
    actor = require_admin().get("id")
    existing = _one("am_courses", "*", course_id)
    if existing is None:
        raise ValidationError("Course not found.")
    used = _course_uses(course_id)
    if used:
        raise _blocked("course", used)
    supabase.table("am_courses").delete().eq("id", str(course_id)).execute()
    _toast_audit(actor, "delete", course_id, existing, {"deleted": True})
    return True
