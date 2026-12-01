"""Gender analytics maths. Pure functions: no Streamlit, no database.
Only aggregates leave this module; groups smaller than MIN_GROUP are suppressed."""
import math

GENDERS = ("female", "male", "other", "prefer_not_to_say")
NOT_RECORDED = "not_recorded"
LABELS = {"female": "Female", "male": "Male", "other": "Other",
          "prefer_not_to_say": "Prefer not to say", NOT_RECORDED: "Not recorded"}
MIN_GROUP = 5
PASS_PCT = 75.0


def normalise_gender(value):
    v = str(value or "").strip().lower().replace(" ", "_")
    return v if v in GENDERS else None


def _num(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return 0.0
    return f if math.isfinite(f) else 0.0


def coverage(students):
    students = [s for s in (students or []) if s.get("student_id") is not None]
    total = len(students)
    recorded = sum(1 for s in students if normalise_gender(s.get("gender")))
    return {"total": total, "recorded": recorded,
            "pct": round(recorded / total * 100, 1) if total else 0.0}


def gender_breakdown(students, pairs, min_group=MIN_GROUP, pass_pct=PASS_PCT):
    """students: dicts with student_id and gender.
    pairs: rows with student_id, total, present (one row per subject; several per student are summed).
    Returns one dict per non-empty group in display order. Hidden groups have shown=False and no counts."""
    per_student = {}
    for p in pairs or []:
        sid = p.get("student_id")
        if sid is None:
            continue
        total = _num(p.get("total"))
        present = min(_num(p.get("present")), total)
        acc = per_student.setdefault(str(sid), [0.0, 0.0])
        acc[0] += total
        acc[1] += present

    order = GENDERS + (NOT_RECORDED,)
    agg = {g: {"students": 0, "classes": 0.0, "present": 0.0, "defaulters": 0} for g in order}
    seen = set()
    for s in students or []:
        sid = s.get("student_id")
        if sid is None or str(sid) in seen:
            continue
        seen.add(str(sid))
        a = agg[normalise_gender(s.get("gender")) or NOT_RECORDED]
        a["students"] += 1
        total, present = per_student.get(str(sid), (0.0, 0.0))
        if total > 0:
            a["classes"] += total
            a["present"] += present
            if present / total * 100 < pass_pct:
                a["defaulters"] += 1

    out = []
    for g in order:
        a = agg[g]
        if a["students"] == 0:
            continue
        shown = a["students"] >= min_group
        pct = round(a["present"] / a["classes"] * 100, 1) if a["classes"] > 0 else None
        out.append({
            "group": g, "label": LABELS[g], "shown": shown,
            "students": a["students"] if shown else None,
            "classes": a["classes"] if shown else None,
            "present": a["present"] if shown else None,
            "pct": pct if shown else None,
            "defaulters": a["defaulters"] if shown else None,
        })
    return out
