"""Sonde : evenements 'loitering' (navire quasi immobile en mer) des wellboats en Ecosse, mars 2025, rapproches des fermes."""
import os, json, time, requests, collections, csv, math, sys
sys.path.insert(0, 'scripts')
from build_scotland_facilities import osgb_to_wgs84
B = 'https://gateway.api.globalfishingwatch.org/v3'
tok = next(os.environ[k].strip() for k in ('S_GGLOBALFISHING_KEY', 'GGLOBALFISHING_KEY') if os.environ.get(k))
H = {'Authorization': f'Bearer {tok}'}
POLY = {'type': 'Polygon', 'coordinates': [[[-8.0, 55.2], [-0.6, 55.2], [-0.6, 61.0], [-8.0, 61.0], [-8.0, 55.2]]]}
xy = {}
for f in ('ms_sea_lice_archive.csv', 'ms_sea_lice_current.csv'):
    for r in csv.DictReader(open('farming/donnees_gb/' + f, encoding='utf-8-sig')):
        if r['Site No'] not in xy and r['Easting']:
            xy[r['Site No']] = (r['Site Name'], *osgb_to_wgs84(float(r['Easting']), float(r['Northing'])))
km = lambda a, b, c, d: 6371 * math.hypot(math.radians(d - b) * math.cos(math.radians((a + c) / 2)), math.radians(c - a))
for ds in ('public-global-loitering-events:latest', 'public-global-encounters-events:latest'):
    rows, off = [], 0
    while True:
        r = requests.post(B + '/events', headers=H, params={'limit': 500, 'offset': off}, timeout=180,
                          json={'datasets': [ds], 'startDate': '2025-03-01', 'endDate': '2025-04-01', 'geometry': POLY})
        if not r.ok:
            print(ds, 'HTTP', r.status_code, r.text[:300]); break
        j = r.json(); rows += j.get('entries', [])
        if not j.get('entries') or not j.get('nextOffset'):
            break
        off = j['nextOffset']
    print('==', ds, len(rows), collections.Counter((e.get('vessel') or {}).get('type') for e in rows))
    near = collections.Counter()
    for e in rows:
        v = e.get('vessel') or {}; p = e.get('position') or {}
        d, s = min((km(p.get('lat', 0), p.get('lon', 0), la, lo), n) for n, la, lo in xy.values())
        near[min(int(d), 5)] += 1
        if d < 1.5:
            print('  ', v.get('name'), v.get('type'), e['start'][:16], e['end'][:16], s, round(d, 2), json.dumps(e.get('loitering') or {})[:150])
    print('  distance a la ferme la plus proche (km):', sorted(near.items()))
