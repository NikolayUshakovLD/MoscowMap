-- Demo seed: landmarks of the Kremlin and historical Kitay-gorod.
-- Footprints are rough rectangles — replace with real OSM geometry later.
-- Kept in sync with frontend/demo.geojson (ids in comments).

INSERT INTO sources (type, title, url, license) VALUES
    ('manual',  'Demo seed (hand-entered)', NULL, NULL),
    ('retromap','Retromap.ru historical overlays', 'https://retromap.ru/', 'see site terms');

-- Helper used below: one statement per building.
-- (id N in comments = demo.geojson feature id)

-- 1. Kremlin walls (ring polygon with courtyard hole)
WITH b AS (INSERT INTO buildings (address, district) VALUES ('Кремль', 'Кремль') RETURNING id)
INSERT INTO building_versions (building_id, geom, built_during, built_date_raw, function, material, confidence, source_id)
SELECT b.id, ST_GeomFromText(
  'POLYGON((37.6096 55.7512, 37.6110 55.7535, 37.6138 55.7558, 37.6175 55.7548, 37.6212 55.7534, 37.6200 55.7508, 37.6178 55.7486, 37.6130 55.7490, 37.6096 55.7512),
           (37.6104 55.7515, 37.6116 55.7533, 37.6141 55.7551, 37.6172 55.7542, 37.6204 55.7531, 37.6193 55.7510, 37.6174 55.7494, 37.6133 55.7498, 37.6104 55.7515))', 4326),
  daterange('1485-01-01','1496-01-01'), '1485–1495 гг.', 'fortification', 'кирпич', 'exact', 1
FROM b;

-- 2–6. Kremlin cathedrals, bell tower, Spasskaya tower
WITH data(name, wkt, b_from, b_to, raw, h) AS (VALUES
  ('Успенский собор',          'POLYGON((37.6160 55.7499, 37.6172 55.7499, 37.6172 55.7506, 37.6160 55.7506, 37.6160 55.7499))', 1475, 1480, '1475–1479 гг.', 40),
  ('Благовещенский собор',     'POLYGON((37.6177 55.7498, 37.6187 55.7498, 37.6187 55.7505, 37.6177 55.7505, 37.6177 55.7498))', 1484, 1490, '1484–1489 гг.', 32),
  ('Архангельский собор',      'POLYGON((37.6190 55.7492, 37.6202 55.7492, 37.6202 55.7499, 37.6190 55.7499, 37.6190 55.7492))', 1505, 1509, '1505–1508 гг.', 39),
  ('Колокольня Ивана Великого','POLYGON((37.6174 55.7511, 37.6182 55.7511, 37.6182 55.7517, 37.6174 55.7517, 37.6174 55.7511))', 1505, 1509, '1505–1508 гг.', 60),
  ('Спасская башня',           'POLYGON((37.6209 55.7520, 37.6219 55.7520, 37.6219 55.7527, 37.6209 55.7527, 37.6209 55.7520))', 1491, 1492, '1491 г.',       50)
), ins AS (
  INSERT INTO buildings (address, district)
  SELECT name, 'Кремль' FROM data RETURNING id, address
)
INSERT INTO building_versions (building_id, geom, built_during, built_date_raw, function, material, confidence, source_id, height_m)
SELECT ins.id, ST_GeomFromText(d.wkt, 4326),
       daterange(make_date(d.b_from,1,1), make_date(d.b_to,1,1)),
       d.raw, 'church', 'кирпич', 'exact', 1, d.h
FROM ins JOIN data d ON d.name = ins.address;

-- 7. Saint Basil's
WITH b AS (INSERT INTO buildings (address, district) VALUES ('Собор Василия Блаженного', 'Китай-город') RETURNING id)
INSERT INTO building_versions (building_id, geom, built_during, built_date_raw, function, style, material, confidence, source_id, height_m)
SELECT b.id, ST_GeomFromText('POLYGON((37.62255 55.75220, 37.62370 55.75220, 37.62370 55.75290, 37.62255 55.75290, 37.62255 55.75220))', 4326),
       daterange('1555-01-01','1562-01-01'), '1555–1561 гг.', 'church', 'шатровый стиль', 'кирпич', 'exact', 1, 30
FROM b;

-- 8. GUM
WITH b AS (INSERT INTO buildings (address, district) VALUES ('ГУМ (Верхние торговые ряды)', 'Китай-город') RETURNING id)
INSERT INTO building_versions (building_id, geom, built_during, built_date_raw, function, style, material, confidence, source_id, height_m)
SELECT b.id, ST_GeomFromText('POLYGON((37.61820 55.75420, 37.62150 55.75420, 37.62150 55.75540, 37.61820 55.75540, 37.61820 55.75420))', 4326),
       daterange('1890-01-01','1894-01-01'), '1890–1893 гг.', 'market', 'псевдорусский стиль', 'кирпич', 'exact', 1, 18
FROM b;

-- 9. Kazan Cathedral: one building, TWO versions (demolished 1936, rebuilt 1993)
WITH b AS (INSERT INTO buildings (address, district) VALUES ('Казанский собор', 'Китай-город') RETURNING id)
INSERT INTO building_versions (building_id, geom, built_during, demolished_during, built_date_raw, function, confidence, source_id, height_m)
SELECT b.id, ST_GeomFromText('POLYGON((37.62380 55.75480, 37.62480 55.75480, 37.62480 55.75540, 37.62380 55.75540, 37.62380 55.75480))', 4326),
       daterange('1636-01-01','1637-01-01'), daterange('1936-01-01','1937-01-01'),
       '1636 г., снесён в 1936', 'church', 'exact', 1, 15
FROM b;
INSERT INTO building_versions (building_id, geom, built_during, built_date_raw, function, confidence, source_id, height_m)
SELECT b.id, ST_GeomFromText('POLYGON((37.62380 55.75480, 37.62480 55.75480, 37.62480 55.75540, 37.62380 55.75540, 37.62380 55.75480))', 4326),
       daterange('1993-01-01','1994-01-01'), 'воссоздан в 1993', 'church', 'exact', 1, 15
FROM buildings b WHERE b.address = 'Казанский собор';

-- 10. Iverian Chapel (demolished 1931)
WITH b AS (INSERT INTO buildings (address, district) VALUES ('Иверская часовня', 'Китай-город') RETURNING id)
INSERT INTO building_versions (building_id, geom, built_during, demolished_during, built_date_raw, function, confidence, source_id, height_m)
SELECT b.id, ST_GeomFromText('POLYGON((37.62140 55.75550, 37.62220 55.75550, 37.62220 55.75600, 37.62140 55.75600, 37.62140 55.75550))', 4326),
       daterange('1669-01-01','1670-01-01'), daterange('1931-01-01','1932-01-01'),
       '1669 г., снесена в 1931', 'church', 'exact', 1, 12
FROM b;

-- 11. Gostiny Dvor: old (approximate dates) replaced by current (exact)
WITH b AS (INSERT INTO buildings (address, district) VALUES ('Гостиный двор', 'Китай-город') RETURNING id)
INSERT INTO building_versions (building_id, geom, built_during, demolished_during, built_date_raw, function, confidence, source_id, height_m)
SELECT b.id, ST_GeomFromText('POLYGON((37.62620 55.75600, 37.62820 55.75600, 37.62820 55.75690, 37.62620 55.75690, 37.62620 55.75600))', 4326),
       daterange('1589-01-01','1594-01-01'), daterange('1805-01-01','1806-01-01'),
       'кон. XVI в., заменён в 1805', 'market', 'approximate', 1, 10
FROM b;
INSERT INTO building_versions (building_id, geom, built_during, built_date_raw, function, style, confidence, source_id, height_m)
SELECT b.id, ST_GeomFromText('POLYGON((37.62620 55.75600, 37.62820 55.75600, 37.62820 55.75690, 37.62620 55.75690, 37.62620 55.75600))', 4326),
       daterange('1805-01-01','1806-01-01'), '1805 г.', 'market', 'классицизм', 'exact', 1, 14
FROM buildings b WHERE b.address = 'Гостиный двор';

-- 12. Kitay-gorod wall segment (demolished 1934)
WITH b AS (INSERT INTO buildings (address, district) VALUES ('Китайгородская стена', 'Китай-город') RETURNING id)
INSERT INTO building_versions (building_id, geom, built_during, demolished_during, built_date_raw, function, material, confidence, source_id, height_m)
SELECT b.id, ST_GeomFromText('POLYGON((37.62760 55.75180, 37.62820 55.75190, 37.63280 55.75560, 37.63240 55.75610, 37.62740 55.75240, 37.62760 55.75180))', 4326),
       daterange('1534-01-01','1539-01-01'), daterange('1934-01-01','1935-01-01'),
       '1534–1538 гг., снесена в 1934', 'fortification', 'кирпич', 'approximate', 1, 9
FROM b;

-- Historical overlay placeholder. Replace tile_template with the real
-- retromap.ru tile URL after agreeing terms with the authors.
INSERT INTO map_layers (title, year_from, year_to, tile_template, min_zoom, max_zoom, attribution, default_opacity)
VALUES ('План Москвы 1817 г. (placeholder)', 1817, 1817,
        'https://TILES-URL-TODO/{z}/{x}/{y}.png', 10, 17,
        'retromap.ru', 0.8);
