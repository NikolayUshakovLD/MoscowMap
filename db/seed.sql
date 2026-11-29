-- Demo seed: three well-known buildings near Red Square so the slider
-- works before any ETL runs. Footprints are rough rectangles — replace
-- with real OSM geometry later.

INSERT INTO sources (type, title, url, license) VALUES
    ('manual',  'Demo seed (hand-entered)', NULL, NULL),
    ('retromap','Retromap.ru historical overlays', 'https://retromap.ru/', 'see site terms');

-- 1. Saint Basil's Cathedral, built 1555–1561 (exact)
WITH b AS (
    INSERT INTO buildings (address, district)
    VALUES ('Красная площадь, 2', 'Китай-город') RETURNING id
)
INSERT INTO building_versions
    (building_id, geom, built_during, built_date_raw, floors, function, style, material, confidence, source_id)
SELECT b.id,
       ST_GeomFromText('POLYGON((37.62255 55.75220, 37.62370 55.75220, 37.62370 55.75290, 37.62255 55.75290, 37.62255 55.75220))', 4326),
       daterange('1555-01-01','1562-01-01'),
       'построен в 1555–1561 гг.',
       4, 'church', 'шатровый стиль', 'кирпич', 'exact', 1
FROM b;

-- 2. GUM, built 1890–1893 (exact)
WITH b AS (
    INSERT INTO buildings (address, district)
    VALUES ('Красная площадь, 3', 'Китай-город') RETURNING id
)
INSERT INTO building_versions
    (building_id, geom, built_during, built_date_raw, floors, function, style, material, confidence, source_id)
SELECT b.id,
       ST_GeomFromText('POLYGON((37.61820 55.75420, 37.62150 55.75420, 37.62150 55.75540, 37.61820 55.75540, 37.61820 55.75420))', 4326),
       daterange('1890-01-01','1894-01-01'),
       'Верхние торговые ряды, 1890–1893 гг.',
       3, 'market', 'псевдорусский стиль', 'кирпич', 'exact', 1
FROM b;

-- 3. Hypothetical 18th-century estate, dates uncertain (district_estimate)
WITH b AS (
    INSERT INTO buildings (address, district)
    VALUES ('Мясницкая ул., 13', 'Китай-город') RETURNING id
)
INSERT INTO building_versions
    (building_id, geom, built_during, demolished_during, built_date_raw, floors, function, material, confidence, source_id)
SELECT b.id,
       ST_GeomFromText('POLYGON((37.63200 55.76300, 37.63280 55.76300, 37.63280 55.76360, 37.63200 55.76360, 37.63200 55.76300))', 4326),
       daterange('1750-01-01','1801-01-01'),
       daterange('1931-01-01','1932-01-01'),
       'вторая половина XVIII в. (по косвенным данным)',
       2, 'residential', 'кирпич', 'district_estimate', 1
FROM b;

-- 4. Its replacement: a 1930s constructivist building on the same spot (approximate)
WITH b AS (
    INSERT INTO buildings (address, district)
    VALUES ('Мясницкая ул., 13с1', 'Китай-город') RETURNING id
)
INSERT INTO building_versions
    (building_id, geom, built_during, built_date_raw, floors, function, style, material, confidence, source_id)
SELECT b.id,
       ST_GeomFromText('POLYGON((37.63200 55.76300, 37.63280 55.76300, 37.63280 55.76360, 37.63200 55.76360, 37.63200 55.76300))', 4326),
       daterange('1931-01-01','1934-01-01'),
       'нач. 1930-х гг.',
       5, 'residential', 'конструктивизм', 'кирпич', 'approximate', 1
FROM b;

-- Historical overlay placeholder. Replace tile_template with the real
-- retromap.ru tile URL after agreeing terms with the authors.
INSERT INTO map_layers (title, year_from, year_to, tile_template, min_zoom, max_zoom, attribution, default_opacity)
VALUES ('План Москвы 1817 г. (placeholder)', 1817, 1817,
        'https://TILES-URL-TODO/{z}/{x}/{y}.png', 10, 17,
        'retromap.ru', 0.8);
