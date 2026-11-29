"""Street name / house number normalization.

Sources spell the same street many ways ("ул. Большая Ордынка",
"Б. Ордынка", "Большая Ордынка улица"). We normalize to a canonical
key and match against street_names via pg_trgm similarity in SQL;
anything below the threshold goes to a review log instead of guessing.
"""
from __future__ import annotations

import re

PREFIXES = re.compile(
    r'\b(ул\.?|улица|пер\.?|переулок|пр-кт|проспект|пл\.?|площадь|'
    r'бул\.?|бульвар|наб\.?|набережная|ш\.?|шоссе|туп\.?|тупик)\b'
)
ABBREV = {
    'б': 'большая', 'м': 'малая', 'ст': 'старая', 'нов': 'новая',
}
HOUSE_RE = re.compile(r'(\d+(?:/\d+)?)\s*(?:с\s*(\d+)|строение\s*(\d+)|к\s*(\d+)|корп\.?\s*(\d+))?')


def normalize_street(name: str) -> str:
    text = name.lower().replace('ё', 'е')
    text = PREFIXES.sub(' ', text)
    text = re.sub(r'[^\w\s-]', ' ', text)
    words = [ABBREV.get(w, w) for w in text.split()]
    return ' '.join(words).strip()


def split_house(raw: str) -> tuple[str | None, str | None]:
    """'13с2' -> ('13', '2'); '13/5' stays '13/5' (corner house);
    returns (house_number, building_block) with block folded into
    the number as '13с2' for storage."""
    if not raw:
        return None, None
    m = HOUSE_RE.search(raw.lower().replace(' ', ''))
    if not m:
        return raw.strip() or None, None
    num = m.group(1)
    block = next((g for g in m.groups()[1:] if g), None)
    return (f'{num}с{block}' if block else num), block


MATCH_THRESHOLD = 0.6  # pg_trgm similarity; below this -> manual review


def match_street_sql() -> str:
    """SQL fragment: best street_names match for a normalized name."""
    return """
        SELECT sn.street_id, sn.name, similarity(sn.name, %(street)s) AS sim
        FROM street_names sn
        WHERE lower(replace(sn.name, 'ё', 'е')) %% %(street)s
        ORDER BY sim DESC
        LIMIT 1
    """
