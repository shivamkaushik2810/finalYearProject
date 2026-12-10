"""Shared college structure: courses, study years and the sections in each year.
Plain data and helpers (no Streamlit), so registration and reports use the same lists."""

COURSES = ["B.Tech", "M.Tech", "MCA", "BCA", "MBA", "B.Sc", "M.Sc"]
YEARS = ["1", "2", "3", "4"]

SECTIONS_BY_YEAR = {
    "1": ["C1", "C2", "C3", "C4", "P1", "P2", "P3", "P4"],
    "2": ["2A", "2B", "2C", "2D", "2E", "2F"],
    "3": ["3A", "3B", "3C", "3D", "3E", "3F"],
    "4": ["4A", "4B", "4C", "4D", "4E", "4F"],
}


def norm(value):
    return str(value or "").strip().upper()


def sections_for_year(year):
    """Sections for one study year. If the year is blank or unknown, return every section once, in order."""
    key = str(year or "").strip()
    if key in SECTIONS_BY_YEAR:
        return list(SECTIONS_BY_YEAR[key])
    seen, out = set(), []
    for yr in YEARS:
        for sec in SECTIONS_BY_YEAR[yr]:
            if sec not in seen:
                seen.add(sec)
                out.append(sec)
    return out
