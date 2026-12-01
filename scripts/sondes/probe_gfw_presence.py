"""Sonde : presence horaire des wellboats en Ecosse (GFW 4Wings, public-global-presence), mars-avril 2025."""
import os, json, time, requests, collections
B = 'https://gateway.api.globalfishingwatch.org/v3'
tok = next(os.environ[k].strip() for k in ('S_GGLOBALFISHING_KEY', 'GGLOBALFISHING_KEY') if os.environ.get(k))
H = {'Authorization': f'Bearer {tok}'}
R = json.load(open('data/scotland_gfw_raw.json'))['months']
mm = collections.Counter()
for rows in R.values():
    for n, m, *_ in rows:
        if n and n.upper().startswith(('RONJA', 'AQUA ', 'INTER ', 'MIGDALE', 'TERNESKJAER')):
            mm[(n, m)] += 1
mm[('RONJA SKYE', '257648000')] += 1; mm[('INTER ALBA', '259226000')] += 1; mm[('TERNESKJAER', '258015890')] += 1
ids = {}
for (n, m), _ in mm.most_common():
    r = requests.get(B + '/vessels/search', headers=H, timeout=60, params={'query': m, 'datasets[0]': 'public-global-vessel-identity:latest', 'limit': 5})
    if not r.ok:
        print('search', n, r.status_code, r.text[:200]); continue
    for e in r.json().get('entries', []):
        for si in e.get('selfReportedInfo') or []:
            if str(si.get('ssvid')) == str(m):
                ids.setdefault(n, set()).add(si['id'])
    time.sleep(0.3)
print('ids', {k: len(v) for k, v in ids.items()})
allid = sorted({i for v in ids.values() for i in v})
os.makedirs('sonde_out', exist_ok=True)
json.dump({k: sorted(v) for k, v in ids.items()}, open('sonde_out/ids.json', 'w'))
poly = {'type': 'Polygon', 'coordinates': [[[-8.0, 55.2], [-0.6, 55.2], [-0.6, 61.0], [-8.0, 61.0], [-8.0, 55.2]]]}
for tr in ('HOURLY', 'DAILY'):
    params = {'spatial-resolution': 'HIGH', 'temporal-resolution': tr, 'group-by': 'VESSEL_ID', 'datasets[0]': 'public-global-presence:latest',
              'date-range': '2025-03-01,2025-03-15', 'format': 'JSON',
              'filters[0]': 'vessel_id in (' + ','.join(f"'{i}'" for i in allid) + ')'}
    r = requests.post(B + '/4wings/report', headers=H, params=params, json={'geojson': poly}, timeout=300)
    print(tr, 'HTTP', r.status_code, r.text[:500] if not r.ok else '')
    if r.ok:
        j = r.json(); open(f'sonde_out/presence_{tr}.json', 'w').write(r.text)
        ent = j.get('entries', [])
        rows = [x for e in ent for v in e.values() for x in v]
        print(tr, 'rows', len(rows), 'exemple', rows[:3])
