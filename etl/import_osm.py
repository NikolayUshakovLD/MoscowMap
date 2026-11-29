"""Import Moscow buildings and streets from OpenStreetMap.

Prereqs — load a Moscow extract into a `staging` schema first:

    # Geofabrik: https://download.geofabrik.de/russia/central-fed-district.html
    osmium extract -p moscow.poly central-fed-district-latest.osm.pbf -o moscow.osm.pbf
    osmium tags-filter moscow.osm.pbf \
        w/building w/highway=residential,unclassified,tertiary,secondary,primary,living_street,pedestrian \
        -o moscow_filtered.osm.pbf
    ogr2ogr -f PostgreSQL PG:"$DATABASE_URL" moscow_filtered.osm.pbf \
        -lco SCHEMA=staging -nlt PROMOTE_TO_MULTI

ogr2ogr's OSM driver produces `staging.multipolygons` (buildings) and
`staging.lines` (roads). Columns not promoted by the driver live in the
`other_tags` hstore; adjust the column list below to your extract.

OSM almost never has construction years, so versions are created with
the widest honest interval and confidence='approximate'. Later sources
(data.mos.ru, manual research) REFINE these rows — they never duplicate.
"""
from __future__ import annotations

import sys

from load import connect, register_source, daterange_lit
from parse_dates import widest

IMPORT_SQL = """
-- buildings: one identity row per OSM way/relation
INSERT INTO buildings (osm_id, address)
SELECT s.osm_id,
       nullif(concat_ws(', ', s."addr:street", s."addr:housenumber"), '')
FROM staging.multipolygons s
WHERE s.building IS NOT NULL
ON CONFLICT (osm_id) DO NOTHING;

-- initial version for buildings that have none yet
INSERT INTO building_versions
    (building_id, geom, built_during, floors, function, confidence, source_id)
SELECT b.id,
       ST_MakeValid(ST_CollectionExtract(s.wkb_geometry, 3)),
       daterange(%(min_date)s, %(max_date)s),
       nullif(s."building:levels", '')::smallint,
       nullif(s.building, 'yes'),
       'approximate',
       %(source_id)s
FROM staging.multipolygons s
JOIN buildings b ON b.osm_id = s.osm_id
WHERE s.building IS NOT NULL
  AND NOT EXISTS (SELECT 1 FROM building_versions v WHERE v.building_id = b.id)
  AND ST_GeometryType(ST_MakeValid(ST_CollectionExtract(s.wkb_geometry, 3))) = 'ST_Polygon';

-- streets + current names
INSERT INTO streets (osm_id, geom)
SELECT s.osm_id, s.wkb_geometry
FROM staging.lines s
WHERE s.highway IS NOT NULL
ON CONFLICT (osm_id) DO NOTHING;

INSERT INTO street_names (street_id, name, valid_during, source_id)
SELECT st.id, s.name, daterange('1991-01-01', '2030-01-01'), %(source_id)s
FROM staging.lines s
JOIN streets st ON st.osm_id = s.osm_id
WHERE s.name IS NOT NULL
  AND NOT EXISTS (SELECT 1 FROM street_names sn WHERE sn.street_id = st.id);
"""


def main() -> None:
    with connect() as conn:
        source_id = register_source(
            conn, 'osm', 'OpenStreetMap contributors',
            url='https://www.openstreetmap.org/', license='ODbL 1.0')
        min_date, max_date = widest()
        with conn.cursor() as cur:
            cur.execute(IMPORT_SQL, {
                'source_id': source_id,
                'min_date': min_date.isoformat(),
                'max_date': max_date.isoformat(),
            })
        counts = conn.execute("""
            SELECT (SELECT count(*) FROM buildings),
                   (SELECT count(*) FROM building_versions),
                   (SELECT count(*) FROM streets)
        """).fetchone()
    print(f'buildings={counts[0]} versions={counts[1]} streets={counts[2]}')


if __name__ == '__main__':
    sys.exit(main())
