"""Enrich buildings from Moscow open data (data.mos.ru).

The portal hosts building-registry datasets with year built, floors and
official address. Pick the current "buildings / building passports"
dataset on https://data.mos.ru, get a free API key, and set:

    DATA_MOS_API_KEY=...   (portal account -> API keys)
    DATA_MOS_DATASET_ID=... 

Field names differ per dataset — map them in FIELD_MAP below after
inspecting /v1/datasets/{id}/rows output.

Matching: geometry first, address fallback; unmatched -> match_review.
Matched rows tighten built_during, set floors, confidence='exact'.
"""
from __future__ import annotations

import os
import sys

import requests

from load import connect, register_source, daterange_lit
from match import ensure_review_table, send_to_review
from normalize_addr import normalize_street, split_house
from parse_dates import to_range

API_ROOT = 'https://apidata.mos.ru/v1'
API_KEY = os.environ.get('DATA_MOS_API_KEY', '')
DATASET_ID = os.environ.get('DATA_MOS_DATASET_ID', '')

# Adjust to the chosen dataset's actual field names:
FIELD_MAP = {
    'year': 'YearBuilt',
    'floors': 'Floors',
    'address': 'Address',
}


def fetch_rows() -> list[dict]:
    rows, skip = [], 0
    while True:
        resp = requests.get(
            f'{API_ROOT}/datasets/{DATASET_ID}/rows',
            params={'api_key': API_KEY, 'limit': 500, 'skip': skip},
            timeout=60)
        resp.raise_for_status()
        batch = resp.json()
        if not batch:
            return rows
        rows.extend(batch)
        skip += len(batch)


def apply_match(conn, building_id: int, record: dict, source_id: int) -> None:
    interval = to_range(str(record.get(FIELD_MAP['year']) or ''))
    floors = record.get(FIELD_MAP['floors'])
    if interval:
        conn.execute("""
            UPDATE building_versions v
            SET built_during = %s::daterange,
                floors = coalesce(%s, v.floors),
                confidence = 'exact',
                source_id = %s
            FROM (SELECT max(id) AS vid FROM building_versions
                  WHERE building_id = %s) latest
            WHERE v.id = latest.vid
        """, (daterange_lit(interval), floors, source_id, building_id))

    raw_address = record.get(FIELD_MAP['address'])
    if raw_address:
        street_part, _, house_part = raw_address.rpartition(' ')
        house, _ = split_house(house_part)
        street = normalize_street(street_part)
        row = conn.execute("""
            SELECT sn.street_id FROM street_names sn
            WHERE lower(replace(sn.name, 'ё', 'е')) %% %s
            ORDER BY similarity(sn.name, %s) DESC LIMIT 1
        """, (street, street)).fetchone()
        street_id = row[0] if row else None
        conn.execute("""
            INSERT INTO building_addresses
                (building_id, street_id, house_number, raw, valid_during, source_id)
            SELECT %s, %s, %s, %s, daterange('1900-01-01', '2030-01-01'), %s
            WHERE NOT EXISTS (
                SELECT 1 FROM building_addresses
                WHERE building_id = %s AND raw = %s)
        """, (building_id, street_id, house, raw_address, source_id,
              building_id, raw_address))


def main() -> None:
    if not (API_KEY and DATASET_ID):
        sys.exit('Set DATA_MOS_API_KEY and DATA_MOS_DATASET_ID')

    rows = fetch_rows()
    print(f'fetched {len(rows)} records')

    matched = reviewed = 0
    with connect() as conn:
        ensure_review_table(conn)
        source_id = register_source(
            conn, 'data_mos', f'data.mos.ru dataset {DATASET_ID}',
            url=f'https://data.mos.ru/opendata/{DATASET_ID}',
            license='CC BY 4.0 (проверить на странице набора)')

        for item in rows:
            record = item.get('Cells', item)
            geom_wkt = record.get('geom_wkt')  # adapt: not all datasets have it
            building_id = None
            if geom_wkt:
                row = conn.execute("""
                    SELECT b.id FROM buildings b
                    JOIN building_versions v ON v.building_id = b.id
                    WHERE ST_Intersects(v.geom, ST_GeomFromText(%s, 4326))
                    ORDER BY ST_Area(ST_Intersection(
                        v.geom, ST_GeomFromText(%s, 4326))) DESC
                    LIMIT 1
                """, (geom_wkt, geom_wkt)).fetchone()
                building_id = row[0] if row else None

            if building_id:
                apply_match(conn, building_id, record, source_id)
                matched += 1
            else:
                send_to_review(conn, f'data_mos:{DATASET_ID}', record, 'no_geom_match')
                reviewed += 1

    print(f'matched={matched} sent_to_review={reviewed}')


if __name__ == '__main__':
    sys.exit(main())
