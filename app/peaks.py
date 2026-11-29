"""Named peaks from Wikidata (fallback: OpenStreetMap Overpass), cached on disk per 0.25° cell."""
import os, json, math, threading
import requests
from i18n import tr

URLS = ['https://overpass-api.de/api/interpreter', 'https://overpass.private.coffee/api/interpreter',
        'https://maps.mail.ru/osm/tools/overpass/api/interpreter', 'https://overpass.kumi.systems/api/interpreter']
CELL = 0.25
from dem import CACHE as _CACHE
CACHE = os.path.join(_CACHE, 'peaks')
os.makedirs(CACHE, exist_ok=True)
_lock = threading.Lock()


def _ele(tags):
    v = tags.get('ele', '').replace(',', '.').replace('m', '').strip()
    try:
        return float(v.split(';')[0])
    except ValueError:
        return None


WD = """SELECT ?item ?itemLabel ?coord ?ele WHERE {
  SERVICE wikibase:box { ?item wdt:P625 ?coord .
    bd:serviceParam wikibase:cornerSouthWest "Point(%f %f)"^^geo:wktLiteral .
    bd:serviceParam wikibase:cornerNorthEast "Point(%f %f)"^^geo:wktLiteral . }
  VALUES ?t { wd:Q8502 wd:Q207326 wd:Q8072 wd:Q1595289 }
  ?item wdt:P31 ?t .
  OPTIONAL { ?item p:P2044/psn:P2044/wikibase:quantityAmount ?ele }
  SERVICE wikibase:label { bd:serviceParam wikibase:language "de,en,fr,it,es". }
}"""


def _wikidata(w, s, e, n):
    r = requests.get('https://query.wikidata.org/sparql', params={'query': WD % (w, s, e, n)}, timeout=60,
                     headers={'User-Agent': 'Gelaendeformer/1.0', 'Accept': 'application/sparql-results+json'})
    r.raise_for_status()
    best = {}
    for b in r.json()['results']['bindings']:
        name = b['itemLabel']['value']
        if name.startswith('Q') and name[1:].isdigit():
            continue  # no label
        lon, lat = map(float, b['coord']['value'][6:-1].split())  # "Point(lon lat)"
        ele = float(b['ele']['value']) if 'ele' in b else None
        k = b['item']['value']
        if k not in best or (ele or 0) > (best[k]['ele'] or 0):
            best[k] = dict(id=k.rsplit('/', 1)[1], name=name, ele=ele, lon=lon, lat=lat)
    return list(best.values())


def _query(w, s, e, n):
    try:
        return _wikidata(w, s, e, n)
    except Exception as ex:
        errs = [f'wikidata: {ex.__class__.__name__}']
    return _overpass(w, s, e, n, errs)


def _overpass(w, s, e, n, errs):
    # exact tag matches use the index; a regex makes the public servers time out
    b = f'({s},{w},{n},{e})'
    q = f'[out:json][timeout:80];(node["natural"="peak"]["name"]{b};node["natural"="volcano"]["name"]{b};);out;'

    for url in URLS[:3]:
        try:
            r = requests.post(url, data={'data': q}, headers={'User-Agent': 'Gelaendeformer/1.0'}, timeout=90)
            r.raise_for_status()
            return [dict(id=el['id'], name=el['tags'].get('name:de') or el['tags']['name'], ele=_ele(el['tags']),
                         lon=el['lon'], lat=el['lat']) for el in r.json().get('elements', [])]
        except Exception as ex:  # try the next mirror
            errs.append(f'{url.split("/")[2]}: {ex.__class__.__name__}')
    raise RuntimeError(tr('Gipfel konnten nicht geladen werden ({e})', e='; '.join(errs)))


def fetch_peaks(w, s, e, n):
    cells = [(i, j) for i in range(math.floor(w / CELL), math.floor(e / CELL) + 1)
             for j in range(math.floor(s / CELL), math.floor(n / CELL) + 1)]
    if len(cells) > 64:
        raise ValueError(tr('Ausschnitt zu gross für die Gipfelsuche.'))
    with _lock:
        missing = [c for c in cells if not os.path.exists(os.path.join(CACHE, f'{c[0]}_{c[1]}.json'))]
        if missing:  # one query for the bounding box of all missing cells
            i0, i1 = min(c[0] for c in missing), max(c[0] for c in missing)
            j0, j1 = min(c[1] for c in missing), max(c[1] for c in missing)
            got = _query(i0 * CELL, j0 * CELL, (i1 + 1) * CELL, (j1 + 1) * CELL)
            for c in missing:
                part = [p for p in got if math.floor(p['lon'] / CELL) == c[0] and math.floor(p['lat'] / CELL) == c[1]]
                json.dump(part, open(os.path.join(CACHE, f'{c[0]}_{c[1]}.json'), 'w', encoding='utf-8'), ensure_ascii=False)
    out = []
    for c in cells:
        out += json.load(open(os.path.join(CACHE, f'{c[0]}_{c[1]}.json'), encoding='utf-8'))
    return [p for p in out if w <= p['lon'] <= e and s <= p['lat'] <= n]


if __name__ == '__main__':
    p = fetch_peaks(7.95, 46.53, 8.02, 46.59)
    print(len(p), sorted((x['ele'] or 0, x['name']) for x in p)[-3:])
    assert any(x['name'] == 'Eiger' for x in p)
