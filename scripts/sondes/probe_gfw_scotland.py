"""Sonde : escales GFW (port visits) dans la zone salmonicole ecossaise, un mois test, par type de navire."""
import os, json, time, requests, collections
B = 'https://gateway.api.globalfishingwatch.org/v3'
tok = next(os.environ[k].strip() for k in ('S_GGLOBALFISHING_KEY', 'GGLOBALFISHING_KEY', 'S_GLOBALFISHING_KEY') if os.environ.get(k))
H = {'Authorization': f'Bearer {tok}'}
POLY = {'type': 'Polygon', 'coordinates': [[[-8.0, 55.2], [-0.6, 55.2], [-0.6, 61.0], [-8.0, 61.0], [-8.0, 55.2]]]}
WB = ('RONJA', 'INTER ', 'MIGDALE', 'TERNESKJAER', 'GRIP', 'SEIHAV', 'SEIGRUNN', 'STEINAR', 'BOE ', 'AQUA', 'DROTTNING', 'KVITHOLM', 'HORDAFOR', 'FAEROY', 'VOLDNES', 'HAVSTRAUM', 'ORA', 'STRILBAS', 'GUDRUN', 'SVANAUG')
out = {}
for vt in ('CARRIER', 'CARGO', 'OTHER', 'SUPPORT', 'PASSENGER'):
    rows, off = [], 0
    while True:
        r = requests.post(B + '/events', headers=H, params={'limit': 500, 'offset': off}, timeout=180,
                          json={'datasets': ['public-global-port-visits-events:latest'], 'startDate': '2025-03-01', 'endDate': '2025-04-01', 'geometry': POLY, 'vesselTypes': [vt]})
        if not r.ok:
            print(vt, 'HTTP', r.status_code, r.text[:300]); break
        j = r.json(); rows += j.get('entries', [])
        if not j.get('entries') or not j.get('nextOffset') or off > 20000:
            break
        off = j['nextOffset']; time.sleep(0.5)
    names = collections.Counter((e.get('vessel') or {}).get('name') for e in rows)
    wb = {n: c for n, c in names.items() if n and n.upper().startswith(WB)}
    anc = collections.Counter(((e.get('port_visit') or {}).get('intermediateAnchorage') or {}).get('name') for e in rows if (e.get('vessel') or {}).get('name', '').upper().startswith(WB))
    print(f'== {vt}: {len(rows)} escales, {len(names)} navires ; wellboats probables : {wb}')
    print('   ancrages des wellboats :', anc.most_common(25))
    for e in rows:
        if (e.get('vessel') or {}).get('name', '').upper().startswith(WB):
            p = e.get('position') or {}; pv = e.get('port_visit') or {}
            print('   ', e['vessel']['name'], e['start'][:16], e['end'][:16], round(p.get('lat', 0), 4), round(p.get('lon', 0), 4), (pv.get('intermediateAnchorage') or {}).get('name'), pv.get('durationHrs'))
            out.setdefault(vt, []).append(e)
os.makedirs('sonde_out', exist_ok=True)
json.dump(out, open('sonde_out/gfw_scotland.json', 'w'))
