"""Cross-source matching: link external records to existing buildings.

Strategy: geometry overlap first (largest intersection wins), address
as a fallback for records without usable geometry. Unmatched records
are written to a review table instead of being silently dropped —
courtyard stroyeniya are the classic case.
"""
from __future__ import annotations

MATCH_BY_GEOM_SQL = """
SELECT m.ctid::text AS staging_ref, b.id AS building_id
FROM {staging} m
JOIN LATERAL (
    SELECT b.id
    FROM buildings b
    JOIN building_versions v ON v.building_id = b.id
    WHERE ST_Intersects(v.geom, m.geom)
    ORDER BY ST_Area(ST_Intersection(v.geom, m.geom)) DESC
    LIMIT 1
) b ON true
"""

MATCH_BY_ADDRESS_SQL = """
SELECT m.ctid::text AS staging_ref, ba.building_id
FROM {staging} m
JOIN street_names sn
  ON lower(replace(sn.name, 'ё', 'е')) %% %(street)s
JOIN building_addresses ba
  ON ba.street_id = sn.street_id
 AND ba.house_number = %(house_number)s
LIMIT 1
"""

CREATE_REVIEW_TABLE = """
CREATE TABLE IF NOT EXISTS match_review (
    id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    run_at     timestamptz NOT NULL DEFAULT now(),
    source     text NOT NULL,
    payload    jsonb NOT NULL,          -- original record, untouched
    reason     text NOT NULL            -- 'no_geom_match', 'no_addr_match', ...
);
"""


def ensure_review_table(conn) -> None:
    conn.execute(CREATE_REVIEW_TABLE)


def send_to_review(conn, source: str, payload: dict, reason: str) -> None:
    import json
    conn.execute(
        'INSERT INTO match_review (source, payload, reason) VALUES (%s, %s, %s)',
        (source, json.dumps(payload, ensure_ascii=False, default=str), reason))
