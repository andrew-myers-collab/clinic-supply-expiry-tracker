"""Date parsing, day counts, and expiry states."""
import calendar
import re
from datetime import date

from .errors import CseError

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
          "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
DEFAULT_WINDOWS = (30, 60, 90)
FAR_YEARS = 15

_FULL = re.compile(r"(\d{4})-(\d{2})-(\d{2})")
_MONTH = re.compile(r"(\d{4})-(\d{2})")


def last_day(year, month):
    return calendar.monthrange(year, month)[1]


def parse_date(text, allow_month=False):
    """Read YYYY-MM-DD. With allow_month, YYYY-MM means the last day of the month."""
    s = str(text).strip()
    try:
        m = _FULL.fullmatch(s)
        if m:
            return date(*map(int, m.groups()))
        m = _MONTH.fullmatch(s) if allow_month else None
        if m:
            year, month = map(int, m.groups())
            return date(year, month, last_day(year, month))  # month 0 or 13 raises
    except ValueError:
        pass
    want = "YYYY-MM-DD or YYYY-MM" if allow_month else "YYYY-MM-DD"
    raise CseError("CSE004", f"'{s}' is not a real calendar date. Write it as {want}.")


def parse_expiry(value):
    """Return a date, or None for 'none' (an item with no expiry)."""
    if value is None or (isinstance(value, str) and value.strip().lower() == "none"):
        return None
    if isinstance(value, date):
        return value
    return parse_date(value, allow_month=True)


def parse_qty(value):
    s = str(value).strip()
    if not re.fullmatch(r"\d+", s) or int(s) <= 0:
        raise CseError("CSE005", f"The quantity '{s}' must be a whole number greater than 0.")
    return int(s)


def add_years(d, years):
    try:
        return d.replace(year=d.year + years)
    except ValueError:  # Feb 29
        return d.replace(year=d.year + years, day=28)


def check_far(expiry, today, confirm=False):
    if not confirm and expiry > add_years(today, FAR_YEARS):
        raise CseError("CSE006", f"The expiry date {expiry.isoformat()} is more than "
                       f"{FAR_YEARS} years away. Check for a typing error. "
                       "Add --confirm-far if the date is right.")


def days_left(expiry, today):
    return (expiry - today).days


def state(expiry, today, windows=DEFAULT_WINDOWS):
    """EXPIRED, TODAY, SOON<n> (smallest window that fits), OK, or NOEXP."""
    if expiry is None:
        return "NOEXP"
    n = days_left(expiry, today)
    if n < 0:
        return "EXPIRED"
    if n == 0:
        return "TODAY"
    for w in sorted(windows):
        if n <= w:
            return f"SOON{w}"
    return "OK"


def is_expired(expiry, today):
    return expiry is not None and expiry < today


def _days(n):
    return f"{n} day" if n == 1 else f"{n} days"


def days_text(expiry, today):
    if expiry is None:
        return "no expiry"
    n = days_left(expiry, today)
    if n < 0:
        return f"expired {_days(-n)} ago"
    if n == 0:
        return "expires today"
    return f"{_days(n)} left"


def fmt_long(d):
    return f"{MONTHS[d.month - 1]} {d.day:02d}, {d.year}"


def fmt_date(d, today):
    """Short date. The year is left out when it is the current year."""
    if d is None:
        return "no expiry"
    s = f"{MONTHS[d.month - 1]} {d.day}"
    return s if d.year == today.year else f"{s}, {d.year}"
