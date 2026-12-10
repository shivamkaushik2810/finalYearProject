"""Switch for routine notification emails (attendance, weekly reports, defaulter alerts).
DEFAULT IS OFF. Set EMAILS_ENABLED=1 to turn them on. OTP and approval emails are unaffected."""
import os


def notification_emails_enabled():
    return os.environ.get("EMAILS_ENABLED", "0").strip().lower() in ("1", "on", "true", "yes")
