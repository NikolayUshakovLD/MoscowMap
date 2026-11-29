-- Moscow Time Map — PostGIS schema
-- Core pattern: stable identity (buildings) separated from time-varying
-- state (building_versions). All dates are uncertainty intervals at
-- month resolution; original source strings are kept for display.

CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE EXTENSION IF NOT EXISTS btree_gist;

-- ============================================================
-- Provenance: every fact points here.
-- ============================================================
CREATE TABLE sources (
    id          serial PRIMARY KEY,
    type        text NOT NULL CHECK (type IN
                ('osm','data_mos','retromap','pastvu','archive','book','web','manual')),
    title       text NOT NULL,
    url         text,
    author      text,
    pub_year    int,
    license     text,
    notes       text
);

-- ============================================================
-- Stable identity. One row per house, forever, even if rebuilt.
-- ============================================================
CREATE TABLE buildings (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    osm_id      bigint UNIQUE,
    address     text,                    -- current address, for search/display
    district    text,
    created_at  timestamptz NOT NULL DEFAULT now(),
    updated_at  timestamptz NOT NULL DEFAULT now()
);

-- ============================================================
-- Time-varying state: geometry + attributes + validity intervals.
-- A new version is added on (re)build or when research refines
-- the footprint/attributes.
-- ============================================================
CREATE TABLE building_versions (
    id                bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    building_id       bigint NOT NULL REFERENCES buildings(id) ON DELETE CASCADE,
    geom              geometry(Polygon, 4326) NOT NULL,

    built_during      daterange NOT NULL,   -- uncertainty interval of construction
    demolished_during daterange,            -- NULL = still standing

    built_date_raw      text,               -- "открыт 12 мая 1905 г." — for display
    demolished_date_raw text,

    floors      smallint,
    height_m    real,
    function    text,            -- residential / church / industrial / market...
    style       text,            -- архитектурный стиль
    material    text,            -- дерево / кирпич / камень

    confidence  text NOT NULL DEFAULT 'approximate'
                CHECK (confidence IN ('exact','approximate','district_estimate')),
    source_id   int REFERENCES sources(id),

    CONSTRAINT valid_built      CHECK (NOT isempty(built_during)),
    CONSTRAINT valid_demolished CHECK (demolished_during IS NULL OR NOT isempty(demolished_during))
);

CREATE INDEX bv_geom_gist   ON building_versions USING gist (geom);
CREATE INDEX bv_built_gist  ON building_versions USING gist (built_during);
CREATE INDEX bv_building_fk ON building_versions (building_id);

-- ============================================================
-- Streets: geometry persists, names are versioned separately.
-- ============================================================
CREATE TABLE streets (
    id      bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    osm_id  bigint UNIQUE,
    geom    geometry(LineString, 4326)
);

CREATE TABLE street_names (
    id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    street_id    bigint NOT NULL REFERENCES streets(id) ON DELETE CASCADE,
    name         text NOT NULL,
    valid_during daterange NOT NULL,
    source_id    int REFERENCES sources(id)
);
CREATE INDEX sn_name_trgm ON street_names USING gin (to_tsvector('russian', name));
CREATE INDEX sn_street_fk ON street_names (street_id);

-- ============================================================
-- Address as a time-varying attribute of a building.
-- Name is NOT stored here: it resolves through street_names at
-- query time, so street renames propagate automatically.
-- Multiple concurrent rows allowed (corner buildings).
-- ============================================================
CREATE TABLE building_addresses (
    id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    building_id  bigint NOT NULL REFERENCES buildings(id) ON DELETE CASCADE,
    street_id    bigint REFERENCES streets(id),   -- NULL = known only as raw text
    house_number text,                            -- "13", "13с2", "13/5"
    raw          text,                            -- original spelling, for display
    valid_during daterange NOT NULL,
    source_id    int REFERENCES sources(id),
    CONSTRAINT valid_addr CHECK (NOT isempty(valid_during))
);

CREATE INDEX ba_building_fk ON building_addresses (building_id);
CREATE INDEX ba_street_fk   ON building_addresses (street_id);
CREATE INDEX ba_valid_gist  ON building_addresses USING gist (valid_during);
CREATE INDEX ba_raw_trgm    ON building_addresses USING gin (to_tsvector('russian', raw));

-- ============================================================
-- Photos cache (PastVu et al.)
-- ============================================================
CREATE TABLE photos (
    id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    provider      text NOT NULL CHECK (provider IN ('pastvu','oldmos','manual')),
    external_id   text,
    geom          geometry(Point, 4326),
    taken_during  daterange,
    taken_raw     text,
    title         text,
    url           text NOT NULL,
    thumb_url     text,
    attribution   text,
    fetched_at    timestamptz DEFAULT now(),
    UNIQUE (provider, external_id)
);
CREATE INDEX photos_geom_gist ON photos USING gist (geom);

-- ============================================================
-- Historical raster overlays (retromap.ru & future own tiles)
-- ============================================================
CREATE TABLE map_layers (
    id              serial PRIMARY KEY,
    title           text NOT NULL,
    year_from       int,
    year_to         int,
    tile_template   text NOT NULL,             -- https://.../{z}/{x}/{y}.png
    min_zoom        int DEFAULT 9,
    max_zoom        int DEFAULT 18,
    bounds          geometry(Polygon, 4326),
    attribution     text NOT NULL,
    default_opacity real DEFAULT 0.8
);

-- ============================================================
-- Tile-serving view. Martin/pg_tileserv publish this directly;
-- the slider filters client-side on YYYYMM integers.
-- ============================================================
CREATE OR REPLACE FUNCTION ym(d date) RETURNS int IMMUTABLE LANGUAGE sql AS
$$ SELECT EXTRACT(YEAR FROM d)::int * 100 + EXTRACT(MONTH FROM d)::int $$;

CREATE OR REPLACE VIEW building_tiles AS
SELECT
    v.id,
    v.geom,
    ym(lower(v.built_during))                     AS built_min,
    coalesce(ym(upper(v.demolished_during)), 0)   AS demolished_max,  -- 0 = standing
    v.floors,
    coalesce(v.height_m, v.floors * 3.0, 9.0)     AS render_height,
    v.function,
    v.confidence
FROM building_versions v;

-- Keep buildings.updated_at honest
CREATE OR REPLACE FUNCTION touch_updated_at() RETURNS trigger LANGUAGE plpgsql AS
$$ BEGIN NEW.updated_at := now(); RETURN NEW; END $$;

CREATE TRIGGER buildings_touch BEFORE UPDATE ON buildings
    FOR EACH ROW EXECUTE FUNCTION touch_updated_at();
