"""Shared utility functions for Grocy core modules."""

from __future__ import annotations

import calendar
import re
from datetime import UTC, date, datetime

from grocy_mcp.exceptions import GrocyValidationError

_DATETIME_FORMATS = [
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%d",
]


def parse_datetime(value: str | None) -> datetime | None:
    """Parse a datetime string from Grocy, returning None if unparseable."""
    if not value:
        return None
    for fmt in _DATETIME_FORMATS:
        try:
            return datetime.strptime(value, fmt).replace(tzinfo=UTC)
        except ValueError:
            continue
    return None


_MONTH_RE = re.compile(r"^(\d{4})-(\d{2})$")


def normalize_due_date(value: str) -> str:
    """Normalize a user-supplied due date to ``YYYY-MM-DD``.

    Accepts ``YYYY-MM-DD`` or ``YYYY-MM``; a bare month resolves to the *last* day of that
    month (the conservative reading of a "best before 12/2028" label).

    Raises:
        GrocyValidationError: If the value is not a valid date.
    """
    text = value.strip()
    month = _MONTH_RE.match(text)
    try:
        if month:
            year, mon = int(month.group(1)), int(month.group(2))
            return date(year, mon, calendar.monthrange(year, mon)[1]).isoformat()
        return datetime.strptime(text, "%Y-%m-%d").date().isoformat()
    except ValueError:
        raise GrocyValidationError(f"Invalid date '{value}'. Use YYYY-MM-DD or YYYY-MM.") from None
