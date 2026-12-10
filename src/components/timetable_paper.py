"""Paper-style timetable: matches the department's printed layout.
Pure HTML built from saved entries. No database access."""
import html

from src.components.timetable_views import DAY_SHORT
from src.services.timetable_validator import DAYS, PERIODS

LUNCH_AFTER = 5
LUNCH_TIME = ("13:30", "14:20")
PERIOD_TIMES = {
    1: ("09:00", "10:00"), 2: ("10:00", "10:50"), 3: ("11:00", "11:50"), 4: ("11:50", "12:40"),
    5: ("12:40", "13:30"), 6: ("14:20", "15:10"), 7: ("15:10", "16:00"), 8: ("16:00", "16:55"),
}
KIND_LABEL = {"theory": "TH", "lab": "LAB", "training": "Training", "activity": "ACTIVITY", "pt": "PT"}
KIND_BG = {"theory": "#E7E6E6", "lab": "#F8CBAD", "training": "#FFFF66", "activity": "#8EA9DB", "pt": "#C6E0B4"}
SHOWS_NAME = {"training", "activity"}
TABLE_CSS = "border-collapse:collapse;width:100%;font-family:Arial,sans-serif;font-size:12px;text-align:center;"
HEAD_CSS = "background:#FBE5D6;border:1px solid #444;padding:6px 4px;font-weight:bold;"
BODY_CSS = "border:1px solid #444;padding:0;vertical-align:middle;"


def kind_key(kind):
    k = str(kind or "").strip().lower()
    if k == "pt" or "physical" in k:
        return "pt"
    if "lab" in k:
        return "lab"
    if "train" in k:
        return "training"
    if "activ" in k:
        return "activity"
    return "theory"


def _text(v):
    return "" if v is None else str(v).strip()


def _esc(v):
    return html.escape(str(v), quote=True)


def cell_lines(e):
    """(kind label, second line, teacher, kind key) for one entry."""
    key = kind_key(e.kind)
    code, room = _text(e.subject_code), _text(e.room)
    if key == "pt":
        second = ""
    elif key in SHOWS_NAME:
        second = _text(e.subject_name) or code
    else:
        second = f"{code} ({room})" if room else code
    return KIND_LABEL[key], second, _text(e.faculty_code), key


def _columns():
    cols = []
    for p in sorted(PERIODS):
        cols.append(("P", p))
        if p == LUNCH_AFTER:
            cols.append(("L", None))
    return cols


def paper_timetable_html(entries, section, *, title="CLASS TIME TABLE",
                         department="DEPARTMENT OF CSE &amp; Allied Branches",
                         coordinator="", semester="", room=""):
    mine = [e for e in entries if e.section_code == section]
    starts = {}
    for e in mine:
        if e.weekday in DAYS and e.period_no in PERIODS:
            starts[(e.weekday, e.period_no)] = e

    cols = _columns()
    col_of = {c: i for i, c in enumerate(cols)}
    last_p_all = max(PERIODS)
    ncols = len(cols) + 1
    out = [f'<table style="{TABLE_CSS}">']

    out.append(f'<tr><th colspan="{ncols}" style="font-size:18px;padding:6px;background:#FBE5D6;">'
               f'{_esc(title)}<br><span style="font-size:13px;">{department}</span></th></tr>')
    out.append(f'<tr><td colspan="{ncols}" style="text-align:left;padding:6px;border:1px solid #444;'
               f'font-size:13px;font-weight:bold;">Section : {_esc(section)} &nbsp;&nbsp; '
               f'Class Coordinator: {_esc(coordinator or "-")} &nbsp;&nbsp; '
               f'Semester: {_esc(semester or "-")} &nbsp;&nbsp; Room: {_esc(room or "-")}</td></tr>')

    head = [f'<th style="{HEAD_CSS}">DAY</th>']
    for kind, p in cols:
        if kind == "L":
            head.append(f'<th style="{HEAD_CSS}">LUNCH<br><span style="font-weight:normal;">'
                        f'{LUNCH_TIME[0]}–{LUNCH_TIME[1]}</span></th>')
        else:
            s, e = PERIOD_TIMES.get(p, ("", ""))
            head.append(f'<th style="{HEAD_CSS}">P{p}<br><span style="font-weight:normal;">{s}–{e}</span></th>')
    out.append("<tr>" + "".join(head) + "</tr>")

    for d in DAYS:
        row = [f'<th style="{HEAD_CSS}">{_esc(DAY_SHORT[d].upper())}</th>']
        skip = set()
        for i, (kind, p) in enumerate(cols):
            if i in skip:
                continue
            if kind == "L":
                if d == DAYS[0]:
                    row.append(f'<td rowspan="{len(DAYS)}" style="background:#FFFFFF;border:1px solid #444;'
                               f'font-size:22px;font-weight:bold;">L<br>U<br>N<br>C<br>H</td>')
                continue
            e = starts.get((d, p))
            if e is None:
                row.append(f'<td style="{BODY_CSS}background:#FFFFFF;height:58px;"></td>')
                continue
            last = min(p + max(int(e.block_len or 1), 1) - 1, last_p_all)
            if p <= LUNCH_AFTER < last:
                last = LUNCH_AFTER
            j = col_of[("P", last)]
            skip.update(range(i + 1, j + 1))
            label, second, teacher, key = cell_lines(e)
            inner = (f'<div style="font-weight:bold;">{_esc(label)}</div>'
                     f'<div>{_esc(second)}</div><div>{_esc(teacher)}</div>')
            span = f' colspan="{j - i + 1}"' if j > i else ""
            row.append(f'<td{span} style="{BODY_CSS}background:{KIND_BG[key]};padding:4px 6px;'
                       f'line-height:1.25;">{inner}</td>')
        out.append("<tr>" + "".join(row) + "</tr>")

    out.append("</table>")
    return "".join(out)
