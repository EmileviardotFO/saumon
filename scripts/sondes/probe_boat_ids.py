"""Sonde : identifiants (MMSI, indicatif, IMO) des wellboats canadiens et feroiens suivis, via GFW."""
import os, time, requests
B = 'https://gateway.api.globalfishingwatch.org/v3'
tok = next(os.environ[k].strip() for k in ('S_GGLOBALFISHING_KEY', 'GGLOBALFISHING_KEY') if os.environ.get(k))
H = {'Authorization': f'Bearer {tok}'}
for n in ('ROY KRISTIAN', 'NORCON TRITON', 'COLBY PERCE', 'RONJA CARRIER', 'OCEANPROVIDER1', 'AQUA JEWEL', 'RONJA ISLANDER', 'ORCA CHIEF', 'AMARISSA JOYE', 'AQUA TROMOY', 'HANS A BAKKA', 'VESTHAV', 'STIGABRUGV', 'ROLAND', 'BAKKAFOSSUR'):
    r = requests.get(B + '/vessels/search', headers=H, timeout=60, params={'query': n, 'datasets[0]': 'public-global-vessel-identity:latest', 'limit': 8})
    seen = set()
    for e in (r.json().get('entries', []) if r.ok else []):
        for si in e.get('selfReportedInfo') or []:
            if (si.get('shipname') or '').upper().replace(' ', '') == n.replace(' ', '') and si.get('flag') in ('CAN', 'FRO') and si.get('ssvid') not in seen:
                seen.add(si.get('ssvid'))
                reg = (e.get('registryInfo') or [{}])[0]
                print('ID', n, '| MMSI', si.get('ssvid'), '| call', si.get('callsign'), '| IMO', si.get('imo') or reg.get('imo'), '| flag', si.get('flag'), '| last', (si.get('transmissionDateTo') or '')[:10], '| len', reg.get('lengthM'))
    time.sleep(0.4)
