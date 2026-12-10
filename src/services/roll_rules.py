"""Roll number rule: exactly 13 digits ."""
import re

ROLL_RE = re.compile(r"^\d{13}$")


def validate_roll_no(roll):
    """Return an error message, or None when the roll number is valid."""
    value = str(roll or "").strip()
    if not value:
        return "Enter your roll number."
    if not ROLL_RE.match(value):
        return "Roll number must be exactly 13 digits ."
    return None
