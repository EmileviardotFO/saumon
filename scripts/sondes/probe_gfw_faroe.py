"""Sonde : escales GFW aux Feroe (tous types), 8 dernieres semaines : quels navires, quels ports/usines."""
import os, json, time, requests, collections, datetime as dt
B = 'https://gateway.api.globalfishingwatch.org/v3'
tok = next(os.environ[k].strip() for k in ('S_GGLOBALFISHING_KEY', 'GGLOBALFISHING_KEY') if os.environ.get(k))
H = {'Authorization': f'Bearer {tok}'}
POLY = {'type': 'Polygon', 'coordinates': [[[-7.8, 61.3], [-6.2, 61.3], [-6.2, 62.5], [-7.8, 62.5], [-7.8, 61.3]]]}
a = (dt.date.today() - dt.timedelta(days=60)).isoformat(); b = dt.date.today().isoformat()
for vt in ('CARRIER', 'OTHER', 'SUPPORT', 'CARGO'):
    rows, off = [], 0
    while True:
        r = requests.post(B + '/events', headers=H, params={'limit': 500, 'offset': off}, timeout=180,
                          json={'datasets': ['public-global-port-visits-events:latest'], 'startDate': a, 'endDate': b, 'geometry': POLY, 'vesselTypes': [vt]})
        if not r.ok:
            print(vt, 'HTTP', r.status_code, r.text[:200]); break
        j = r.json(); rows += j.get('entries', [])
        if not j.get('entries') or not j.get('nextOffset'):
            break
        off = j['nextOffset']; time.sleep(0.3)
    names = collections.Counter(((e.get('vessel') or {}).get('name'), (e.get('vessel') or {}).get('flag')) for e in rows)
    print('==', vt, len(rows), names.most_common(40))
    for e in rows:
        v = e.get('vessel') or {}; p = e.get('position') or {}; pv = e.get('port_visit') or {}
        n = (v.get('name') or '').upper()
        if any(k in n for k in ('BAKKA', 'ROLAND', 'RÓLAND', 'MARTIN', 'STIGA', 'HANS A', 'GRIP', 'RONJA', 'AQUA', 'TANGI', 'VIKING', 'SILVER', 'LUNA', 'TUMMAS', 'VESTUR', 'AMALIA')):
            print('  ', v.get('name'), e['start'][:16], e['end'][:16], round(p.get('lat', 0), 3), round(p.get('lon', 0), 3), (pv.get('intermediateAnchorage') or {}).get('name'), round(pv.get('durationHrs') or 0, 1))
