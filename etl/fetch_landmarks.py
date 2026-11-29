"""Regenerate frontend/demo.geojson with REAL footprints from OpenStreetMap.

Fetches building ways/relations in the Kremlin/Kitay-gorod bbox from
Overpass, matches them to our historical landmarks by name, and writes
demo.geojson with true geometry + heights (OSM `height`, else
`building:levels` * 3, else a per-function fallback).

Landmarks that no longer exist (Iverian chapel, Kitay-gorod wall) and
the Kremlin wall ring are kept as hand-drawn placeholders — OSM only
maps what stands today.

Usage:  python fetch_landmarks.py
"""
from __future__ import annotations

import io
import json
import sys
import time
import urllib.parse
import urllib.request

OVERPASS = [
    'https://overpass-api.de/api/interpreter',
    'https://overpass.kumi.systems/api/interpreter',
    'https://overpass.private.coffee/api/interpreter',
]
BBOX = '55.746,37.606,55.758,37.636'
QUERY = f"""[out:json][timeout:60];
(way["building"]["name"]({BBOX});relation["building"]["name"]({BBOX}););
out geom;"""

# match: any of the substrings (lowercase) in the OSM name
LANDMARKS = [
    dict(key='uspensky',    match=['собор успения'],        built_min=147501, demolished_max=0, confidence='exact', name='Успенский собор', height=46),
    dict(key='blagovesh',   match=['благовещенск'],         built_min=148401, demolished_max=0, confidence='exact', name='Благовещенский собор', height=33),
    dict(key='arkhangelsk', match=['михаила архангела'],    built_min=150501, demolished_max=0, confidence='exact', name='Архангельский собор', height=39),
    dict(key='ivan',        match=['иоанна лествичника'],   built_min=150501, demolished_max=0, confidence='exact', name='Колокольня Ивана Великого', height=81),
    dict(key='spasskaya',   match=['спасская'],             built_min=149101, demolished_max=0, confidence='exact', name='Спасская башня'),
    dict(key='vasily',      match=['василия блаженного', 'покровский собор'], built_min=155501, demolished_max=0, confidence='exact', name='Собор Василия Блаженного'),
    dict(key='gum',         match=['гум', 'верхние торговые'], built_min=189001, demolished_max=0, confidence='exact', name='ГУМ (Верхние торговые ряды)', height=20),
    dict(key='kazan_old',   match=['казанский собор'],      built_min=163601, demolished_max=193612, confidence='exact', name='Казанский собор (первый, снесён в 1936)', shared='kazan', height=15),
    dict(key='kazan_new',   match=['казанский собор'],      built_min=199301, demolished_max=0, confidence='exact', name='Казанский собор (воссоздан, 1993)', shared='kazan', height=15),
    dict(key='gostiny_old', match=['гостиный двор'],        built_min=158901, demolished_max=180512, confidence='approximate', name='Старый Гостиный двор (заменён в 1805)', shared='gostiny', height=14),
    dict(key='gostiny_new', match=['гостиный двор'],        built_min=180501, demolished_max=0, confidence='exact', name='Гостиный двор (нынешний, 1805)', shared='gostiny', height=14),
]

FALLBACK_HEIGHT = {'church': 25, 'market': 15, 'default': 12}


def overpass(query: str) -> dict:
    body = urllib.parse.urlencode({'data': query}).encode()
    for attempt in range(6):
        url = OVERPASS[attempt % len(OVERPASS)]
        try:
            req = urllib.request.Request(url, data=body,
                                         headers={'User-Agent': 'moscow-time-map-dev/0.1'})
            with urllib.request.urlopen(req, timeout=90) as r:
                return json.loads(r.read().decode('utf-8'))
        except Exception as e:
            wait = 5 * (attempt + 1)
            print(f'  {url} failed ({e}); retry in {wait}s', file=sys.stderr)
            time.sleep(wait)
    sys.exit('Overpass unavailable after retries')


def stitch_rings(ways: list[list[tuple[float, float]]]) -> list[list[list[float]]]:
    """Join way segments into closed rings by matching endpoints."""
    rings = []
    pool = [list(w) for w in ways]
    while pool:
        ring = pool.pop(0)
        changed = True
        while changed and ring[0] != ring[-1]:
            changed = False
            for i, seg in enumerate(pool):
                if ring[-1] == seg[0]:
                    ring += seg[1:]
                elif ring[-1] == seg[-1]:
                    ring += seg[-2::-1]
                elif ring[0] == seg[-1]:
                    ring = seg[:-1] + ring
                elif ring[0] == seg[0]:
                    ring = seg[1:][::-1] + ring
                else:
                    continue
                pool.pop(i)
                changed = True
                break
        if len(ring) >= 4 and ring[0] == ring[-1]:
            rings.append([[round(x, 6), round(y, 6)] for x, y in ring])
    return rings


def element_polygons(el: dict) -> list[list]:
    """GeoJSON Polygon coordinates for a way or relation element."""
    if el['type'] == 'way':
        pts = [(p['lon'], p['lat']) for p in el.get('geometry', [])]
        rings = stitch_rings([pts]) if pts else []
        return [[r] for r in rings]
    # relation: group outer members, stitch each contiguous group
    outers = [[(p['lon'], p['lat']) for p in m['geometry']]
              for m in el.get('members', [])
              if m.get('role') in ('outer', '') and m.get('geometry')]
    rings = stitch_rings(outers)
    return [[r] for r in rings]


def height_of(tags: dict, function: str) -> float:
    try:
        if tags.get('height'):
            return float(str(tags['height']).replace(',', '.').split()[0])
    except ValueError:
        pass
    try:
        if tags.get('building:levels'):
            return float(tags['building:levels']) * 3.0
    except ValueError:
        pass
    return FALLBACK_HEIGHT.get(function, FALLBACK_HEIGHT['default'])


def fetch_kremlin_wall() -> dict | None:
    """Real Kremlin wall ring: outer boundary of relation 1360641
    (Московский Кремль) minus an 8 m inward buffer, extruded as the wall."""
    try:
        from shapely.geometry import Polygon
        from shapely.ops import unary_union
    except ImportError:
        print('  !! shapely not installed, keeping hand-drawn wall')
        return None
    import math
    url = 'https://api.openstreetmap.org/api/0.6/relation/1360641/full.json'
    req = urllib.request.Request(url, headers={'User-Agent': 'moscow-time-map-dev/0.1'})
    with urllib.request.urlopen(req, timeout=120) as r:
        data = json.loads(r.read().decode('utf-8'))

    nodes = {e['id']: (e['lon'], e['lat']) for e in data['elements'] if e['type'] == 'node'}
    rel = next(e for e in data['elements'] if e['type'] == 'relation' and e['id'] == 1360641)
    way_nodes = {e['id']: e['nodes'] for e in data['elements'] if e['type'] == 'way'}
    outers = [[nodes[n] for n in way_nodes[m['ref']] if n in nodes]
              for m in rel['members'] if m['type'] == 'way' and m.get('role') == 'outer']
    rings = stitch_rings([o for o in outers if len(o) >= 2])
    if not rings:
        return None
    outer = max(rings, key=lambda r: abs(Polygon(r).area))

    lat0 = sum(p[1] for p in outer) / len(outer)
    kx = 111320 * math.cos(math.radians(lat0))
    ky = 110540
    to_m = lambda ring: [(x * kx, y * ky) for x, y in ring]
    to_deg = lambda ring: [[round(x / kx, 6), round(y / ky, 6)] for x, y in ring]

    poly = Polygon(to_m(outer))
    inner = poly.buffer(-8)          # 8 m wall thickness
    if inner.is_empty or inner.geom_type != 'Polygon':
        return None
    coords = [to_deg(list(poly.exterior.coords)),
              to_deg(list(inner.exterior.coords))]
    return {
        'type': 'Feature',
        'properties': {'id': 1, 'built_min': 148501, 'demolished_max': 0,
                       'render_height': 12, 'function': 'fortification',
                       'confidence': 'exact',
                       'name': 'Московский Кремль (стены и башни)',
                       'osm': 'relation/1360641'},
        'geometry': {'type': 'Polygon', 'coordinates': coords},
    }


def main() -> None:
    data = overpass(QUERY)
    print(f"fetched {len(data['elements'])} named buildings")

    # index candidates by lowercase name
    by_name: dict[str, list[dict]] = {}
    for el in data['elements']:
        name = el.get('tags', {}).get('name', '').lower()
        by_name.setdefault(name, []).append(el)

    features, used = [], set()
    shared_geom: dict[str, tuple[dict, list]] = {}   # pair key -> (element, polys)
    next_id = 100

    # placeholders for what OSM cannot know (demolished buildings)
    wall = fetch_kremlin_wall()
    features.append(wall if wall else PLACEHOLDERS[0])
    features.extend(PLACEHOLDERS[1:])

    for lm in LANDMARKS:
        hit, polys = None, None
        if lm.get('shared') and lm['shared'] in shared_geom:
            hit, polys = shared_geom[lm['shared']]     # reuse for the pair
        else:
            for name, els in by_name.items():
                if any(m in name for m in lm['match']):
                    for el in sorted(els, key=lambda e: -bbox_area(e)):
                        if el['id'] not in used:
                            hit = el
                            break
                if hit:
                    break
            if hit:
                used.add(hit['id'])
                polys = element_polygons(hit)
                if lm.get('shared'):
                    shared_geom[lm['shared']] = (hit, polys)
        if not hit:
            print(f"  !! no OSM match for {lm['name']}")
            continue
        tags = hit.get('tags', {})
        function = 'church' if 'собор' in lm['name'].lower() or 'церков' in lm['name'].lower() else \
                   'market' if 'гум' in lm['key'] or 'гостин' in lm['key'] else 'landmark'
        if not polys:
            print(f"  !! no geometry for {lm['name']} ({hit['type']} {hit['id']})")
            continue
        for poly in polys:
            features.append({
                'type': 'Feature',
                'properties': {
                    'id': next_id, 'built_min': lm['built_min'],
                    'demolished_max': lm['demolished_max'],
                    'render_height': lm.get('height') or height_of(tags, function),
                    'function': function, 'confidence': lm['confidence'],
                    'name': lm['name'],
                    'osm': f"{hit['type']}/{hit['id']}",
                },
                'geometry': {'type': 'Polygon', 'coordinates': poly},
            })
            next_id += 1
        print(f"  ok {lm['name']}: {hit['type']}/{hit['id']} h={lm.get('height') or height_of(tags, function)}")

    out = {'type': 'FeatureCollection', 'features': features}
    with io.open('../frontend/demo.geojson', 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print(f'wrote {len(features)} features')


def bbox_area(el: dict) -> float:
    b = el.get('bounds')
    if not b:
        return 0.0
    return (b['maxlat'] - b['minlat']) * (b['maxlon'] - b['minlon'])


# --- hand-drawn placeholders (not in modern OSM) -------------------------
PLACEHOLDERS = [
    {
        'type': 'Feature',
        'properties': {'id': 1, 'built_min': 148501, 'demolished_max': 0,
                       'render_height': 12, 'function': 'fortification',
                       'confidence': 'exact', 'name': 'Московский Кремль (стены и башни)'},
        'geometry': {'type': 'Polygon', 'coordinates': [
            [[37.6096, 55.7512], [37.6110, 55.7535], [37.6138, 55.7558], [37.6175, 55.7548], [37.6212, 55.7534], [37.6200, 55.7508], [37.6178, 55.7486], [37.6130, 55.7490], [37.6096, 55.7512]],
            [[37.6104, 55.7515], [37.6116, 55.7533], [37.6141, 55.7551], [37.6172, 55.7542], [37.6204, 55.7531], [37.6193, 55.7510], [37.6174, 55.7494], [37.6133, 55.7498], [37.6104, 55.7515]]]},
    },
    {
        'type': 'Feature',
        'properties': {'id': 10, 'built_min': 166901, 'demolished_max': 193112,
                       'render_height': 12, 'function': 'church',
                       'confidence': 'exact', 'name': 'Иверская часовня (снесена в 1931)'},
        'geometry': {'type': 'Polygon', 'coordinates': [[[37.62140, 55.75550], [37.62220, 55.75550], [37.62220, 55.75600], [37.62140, 55.75600], [37.62140, 55.75550]]]},
    },
    {
        'type': 'Feature',
        'properties': {'id': 12, 'built_min': 153401, 'demolished_max': 193412,
                       'render_height': 9, 'function': 'fortification',
                       'confidence': 'approximate', 'name': 'Китайгородская стена (снесена в 1934)'},
        'geometry': {'type': 'Polygon', 'coordinates': [[[37.62760, 55.75180], [37.62820, 55.75190], [37.63280, 55.75560], [37.63240, 55.75610], [37.62740, 55.75240], [37.62760, 55.75180]]]},
    },
]

if __name__ == '__main__':
    main()
