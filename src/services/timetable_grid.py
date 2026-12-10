"""Pure timetable-grid logic for the admin timetable editor.

No Streamlit and no database access. Parsing, validation, clipboard,
move/duplicate/clear and undo/redo all work on plain dicts so they can be
unit-tested without a running app.

Grid shape: {(day, period): cell_or_None}
  day    0..5  (Mon..Sat)
  period 1..8  (lecture number)
  cell   {"code": str, "room": str | None, "kind": "L" | "T" | "P"}
"""
import re
from dataclasses import dataclass

DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]
PERIODS = list(range(1, 9))
KINDS = ("L", "T", "P")
MAX_CONSECUTIVE = 3   # placeholder until the continuous-teaching rule is decided
UNDO_LIMIT = 50       # placeholder until the undo depth is decided

_CODE = re.compile(r"^[A-Z0-9][A-Z0-9_-]{1,19}$")
_ROOM = re.compile(r"^[A-Z0-9][A-Z0-9-]{0,9}$")
_CELL = re.compile(r"^([^@/]*)(?:@([^/]*))?(?:/(.*))?$")


@dataclass(frozen=True)
class ClassScope:
    course: str
    year: str
    section: str


def _norm(value):
    return " ".join(str(value or "").split()).upper()


def make_cell(code, room=None, kind=None):
    """Validate the parts of a cell. Returns (cell, error)."""
    code = _norm(code)
    room = _norm(room) or None
    kind = _norm(kind) or "L"
    if not _CODE.match(code):
        return None, f"Invalid subject code '{code}'"
    if room and not _ROOM.match(room):
        return None, f"Invalid room '{room}'"
    if kind not in KINDS:
        return None, f"Type must be L, T or P, not '{kind}'"
    return {"code": code, "room": room, "kind": kind}, None


def parse_cell(text):
    """'CS301 @B202 /P' -> cell. Empty text -> (None, None), meaning clear."""
    raw = str(text or "").strip()
    if not raw:
        return None, None
    m = _CELL.match(raw)
    if not m:
        return None, "Cannot read this entry"
    return make_cell(m.group(1), m.group(2), m.group(3))


def format_cell(cell):
    if not cell:
        return ""
    text = cell["code"]
    if cell.get("room"):
        text += f" @{cell['room']}"
    if cell.get("kind", "L") != "L":
        text += f" /{cell['kind']}"
    return text


def empty_grid():
    return {(d, p): None for d in range(len(DAYS)) for p in PERIODS}


def copy_grid(grid):
    return {k: (dict(v) if v else None) for k, v in grid.items()}


def summary(grid):
    total = len(DAYS) * len(PERIODS)
    assigned = sum(1 for c in grid.values() if c)
    return {
        "total": total,
        "assigned": assigned,
        "empty": total - assigned,
        "completion_pct": round(assigned / total * 100, 1),
    }


def missing_slots(grid):
    return [k for k in sorted(grid) if not grid[k]]


def _scope_match(info, scope):
    return all(
        _norm(info.get(k)) == _norm(getattr(scope, k))
        for k in ("course", "year", "section")
    )


def validate_grid(grid, scope, subjects, rooms=None, other_entries=(),
                  max_consecutive=MAX_CONSECUTIVE):
    """Return a list of issues {day, period, message}, sorted by cell.

    subjects:      {code: {"teacher", "course", "year", "section"}}
    rooms:         {room: {"is_lab": bool}}, or None to skip room checks
    other_entries: entries from other classes, each
                   {"day", "period", "teacher", "room", "section"}
    """
    lookup = {_norm(k): v for k, v in (subjects or {}).items()}
    issues = []

    def add(d, p, msg):
        issues.append({"day": d, "period": p, "message": msg})

    own_teacher = {}
    for (d, p), cell in sorted(grid.items()):
        if not cell:
            continue
        code = cell["code"]
        info = lookup.get(code)
        if info is None:
            add(d, p, f"Subject {code} is not in the system")
            continue
        if not _scope_match(info, scope):
            add(d, p, f"{code} belongs to {info.get('course')} "
                      f"Y{info.get('year')} {info.get('section')}, not this class")
        teacher = _norm(info.get("teacher"))
        if not teacher:
            add(d, p, f"{code} has no teacher assigned")
        else:
            own_teacher[(d, p)] = teacher

        room = _norm(cell.get("room")) or None
        if room and rooms is not None and room not in {_norm(r) for r in rooms}:
            add(d, p, f"Room {room} does not exist")
        if cell["kind"] == "P":
            if not room:
                add(d, p, "Lab (P) needs a lab room")
            elif rooms is not None:
                lab_rooms = {_norm(r): v for r, v in rooms.items()}
                if not lab_rooms.get(room, {}).get("is_lab"):
                    add(d, p, f"Room {room} is not a lab")

        for e in other_entries:
            if (e["day"], e["period"]) != (d, p):
                continue
            if teacher and _norm(e.get("teacher")) == teacher:
                add(d, p, f"Teacher {info.get('teacher')} is already teaching "
                          f"{e.get('section')} at this time")
            if room and _norm(e.get("room")) == room:
                add(d, p, f"Room {room} is already booked by {e.get('section')}")

    occupied = {}
    for key, t in own_teacher.items():
        occupied.setdefault(t, set()).add(key)
    for e in other_entries:
        t = _norm(e.get("teacher"))
        if t:
            occupied.setdefault(t, set()).add((e["day"], e["period"]))

    for t, slots in occupied.items():
        for d in range(len(DAYS)):
            run = 0
            for p in PERIODS:
                if (d, p) in slots:
                    run += 1
                    if run > max_consecutive and own_teacher.get((d, p)) == t:
                        add(d, p, f"Teacher {t} would teach more than "
                                  f"{max_consecutive} lectures in a row")
                else:
                    run = 0

    return sorted(issues, key=lambda i: (i["day"], i["period"]))


def copy_block(grid, day, period, n_rows, n_cols):
    """Text matrix of a block, ready for paste_block or the clipboard."""
    days = range(day, min(day + n_cols, len(DAYS)))
    periods = [p for p in PERIODS if period <= p < period + n_rows]
    return [[format_cell(grid.get((d, p))) for d in days] for p in periods]


def paste_block(grid, day, period, matrix):
    """Paste text matrix at (day, period). Returns (new_grid, errors).
    Cells that fail to parse keep their old value and are reported."""
    new = copy_grid(grid)
    errors = []
    for i, row in enumerate(matrix):
        for j, text in enumerate(row):
            d, p = day + j, period + i
            if d >= len(DAYS) or p not in PERIODS:
                errors.append({"day": d, "period": p, "message": "Outside the timetable"})
                continue
            cell, err = parse_cell(text)
            if err:
                errors.append({"day": d, "period": p, "message": err})
                continue
            new[(d, p)] = cell
    return new, errors


def clear_cells(grid, cells):
    new = copy_grid(grid)
    for key in cells:
        if key in new:
            new[key] = None
    return new


def move_cell(grid, src, dst):
    """Returns (new_grid, error_or_None). Target must be empty."""
    if src not in grid or dst not in grid:
        return grid, "Cell is outside the timetable"
    if not grid.get(src):
        return grid, "Nothing to move"
    if grid.get(dst):
        return grid, "Target cell is not empty"
    new = copy_grid(grid)
    new[dst] = new[src]
    new[src] = None
    return new, None


def duplicate_cell(grid, src, dst):
    """Copy src into an empty dst. Returns (new_grid, error_or_None)."""
    if src not in grid or dst not in grid:
        return grid, "Cell is outside the timetable"
    if not grid.get(src):
        return grid, "Nothing to duplicate"
    if grid.get(dst):
        return grid, "Target cell is not empty"
    new = copy_grid(grid)
    new[dst] = dict(new[src])
    return new, None


class History:
    """Snapshot undo/redo. Treat `current` as read-only; copy before editing."""

    def __init__(self, grid, limit=UNDO_LIMIT):
        self.current = copy_grid(grid)
        self.limit = limit
        self._past = []
        self._future = []

    def commit(self, grid):
        if grid == self.current:
            return False
        self._past.append(self.current)
        if len(self._past) > self.limit:
            self._past.pop(0)
        self.current = copy_grid(grid)
        self._future.clear()
        return True

    def undo(self):
        if not self._past:
            return False
        self._future.append(self.current)
        self.current = self._past.pop()
        return True

    def redo(self):
        if not self._future:
            return False
        self._past.append(self.current)
        self.current = self._future.pop()
        return True

    @property
    def can_undo(self):
        return bool(self._past)

    @property
    def can_redo(self):
        return bool(self._future)


def grid_to_rows(grid):
    """Flat rows for draft storage (JSON-friendly)."""
    return [{"day": d, "period": p, **cell}
            for (d, p), cell in sorted(grid.items()) if cell]


def grid_from_rows(rows):
    """Rebuild a grid from stored rows. Returns (grid, skipped_count)."""
    grid, skipped = empty_grid(), 0
    for r in rows or []:
        try:
            key = (int(r["day"]), int(r["period"]))
        except (KeyError, TypeError, ValueError):
            skipped += 1
            continue
        if key not in grid or not r.get("code"):
            skipped += 1
            continue
        cell, err = make_cell(r.get("code"), r.get("room"), r.get("kind"))
        if err:
            skipped += 1
            continue
        grid[key] = cell
    return grid, skipped
