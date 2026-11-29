"""Shared DB helpers: connection, source registration, range literals."""
from __future__ import annotations

import os
from datetime import date
from contextlib import contextmanager

import psycopg

DATABASE_URL = os.environ.get(
    'DATABASE_URL', 'postgresql://postgres:postgres@localhost:5432/moscow_hist')


@contextmanager
def connect():
    with psycopg.connect(DATABASE_URL) as conn:
        yield conn
        conn.commit()


def register_source(conn, type_: str, title: str, **kw) -> int:
    """Idempotent: returns existing id when (type, title) already known."""
    row = conn.execute(
        """INSERT INTO sources (type, title, url, author, pub_year, license, notes)
           VALUES (%s, %s, %s, %s, %s, %s, %s)
           ON CONFLICT DO NOTHING
           RETURNING id""",
        (type_, title, kw.get('url'), kw.get('author'),
         kw.get('pub_year'), kw.get('license'), kw.get('notes')),
    ).fetchone()
    if row:
        return row[0]
    return conn.execute(
        'SELECT id FROM sources WHERE type = %s AND title = %s',
        (type_, title)).fetchone()[0]


def daterange_lit(interval: tuple[date, date] | None) -> str | None:
    """(start, end) -> '[1905-01-01,1906-01-01)' SQL literal."""
    if interval is None:
        return None
    start, end = interval
    return f'[{start.isoformat()},{end.isoformat()})'
