"""Sonde : escales GFW a Terre-Neuve (cote sud elargie) pendant la saison d'abattage, dec. 2025 - mai 2026, tous types."""
import os, time, requests, collections
B = 'https://gateway.api.globalfishingwatch.org/v3'
tok = next(os.environ[k].strip() for k in ('S_GGLOBALFISHING_KEY', 'GGLOBALFISHING_KEY') if os.environ.get(k))
H = {'Authorization': f'Bearer {tok}'}
poly = {'type': 'Polygon', 'coordinates': [[[-59.5, 46.6], [-53.0, 46.6], [-53.0, 48.3], [-59.5, 48.3], [-59.5, 46.6]]]}
for vt in ('CARRIER', 'OTHER', 'SUPPORT', 'CARGO', 'FISHING', 'PASSENGER'):
    rows, off = [], 0
    while True:
        r = requests.post(B + '/events', headers=H, params={'limit': 500, 'offset': off}, timeout=180,
                          json={'datasets': ['public-global-port-visits-events:latest'], 'startDate': '2025-12-01', 'endDate': '2026-06-01', 'geometry': poly, 'vesselTypes': [vt]})
        if not r.ok:
            print(vt, 'HTTP', r.status_code, r.text[:150]); break
        j = r.json(); rows += j.get('entries', [])
        if not j.get('entries') or not j.get('nextOffset') or off > 8000:
            break
        off = j['nextOffset']; time.sleep(0.3)
    c = collections.Counter(((e.get('vessel') or {}).get('name'), (e.get('vessel') or {}).get('flag')) for e in rows)
    an = collections.defaultdict(collections.Counter)
    for e in rows:
        an[(e.get('vessel') or {}).get('name')][((e.get('port_visit') or {}).get('intermediateAnchorage') or {}).get('name')] += 1
    print(f'== {vt}: {len(rows)} escales, {len(c)} navires')
    for (n, f), k in c.most_common(25):
        print('   ', n, f, k, dict(an[n].most_common(4)))
    print('   ports :', collections.Counter(((e.get('port_visit') or {}).get('intermediateAnchorage') or {}).get('name') for e in rows).most_common(20))
