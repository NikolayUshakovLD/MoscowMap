"""Convert free-text historical dates to uncertainty intervals.

Single funnel for all sources: every date string becomes a half-open
[start, end) interval at MONTH resolution (day is dropped by design —
it is kept in the *_raw columns for display).

Returns plain date tuples so this module has no dependencies and can
be unit-tested standalone; load.py turns tuples into daterange SQL.
"""
from __future__ import annotations

import re
from datetime import date

MONTHS = {
    'январ': 1, 'феврал': 2, 'март': 3, 'апрел': 4, 'мая': 5, 'май': 5,
    'июн': 6, 'июл': 7, 'август': 8, 'сентябр': 9, 'октябр': 10,
    'ноябр': 11, 'декабр': 12,
}

YEAR_RE = re.compile(r'(1[0-9]{3}|20\d{2})')
YEAR_RANGE_RE = re.compile(r'(1[0-9]{3}|20\d{2})\s*[-–—]\s*(1[0-9]{3}|20\d{2})')


def to_range(raw: str) -> tuple[date, date] | None:
    """'1905'          -> (1905-01-01, 1906-01-01)
    'март 1905'        -> (1905-03-01, 1905-04-01)
    '12 мая 1905'      -> (1905-05-01, 1905-06-01)   # day dropped
    '1890-1893'        -> (1890-01-01, 1894-01-01)   # spanning range
    returns None when no year can be found."""
    if not raw:
        return None
    text = raw.strip().lower()

    span = YEAR_RANGE_RE.search(text)
    if span:
        return date(int(span.group(1)), 1, 1), date(int(span.group(2)) + 1, 1, 1)

    m = YEAR_RE.search(text)
    if not m:
        return None
    y = int(m.group(1))

    month = next((num for stem, num in MONTHS.items() if stem in text), None)
    if month:
        start = date(y, month, 1)
        end = date(y + (month == 12), month % 12 + 1, 1)
    else:
        start, end = date(y, 1, 1), date(y + 1, 1, 1)
    return start, end


def widest() -> tuple[date, date]:
    """Interval for 'we know nothing' — widest honest range."""
    return date(1400, 1, 1), date(2030, 1, 1)
