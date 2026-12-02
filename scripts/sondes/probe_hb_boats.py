"""Sonde : bateaux vus a Harbour Breton (MarineTraffic) : type, taille, et escales GFW d'INTER VIKING depuis septembre."""
import os, time, requests
B = 'https://gateway.api.globalfishingwatch.org/v3'
tok = next(os.environ[k].strip() for k in ('S_GGLOBALFISHING_KEY', 'GGLOBALFISHING_KEY') if os.environ.get(k))
H = {'Authorization': f'Bearer {tok}'}
ids = {}
for n in ('INTER VIKING', '360 COMMANDER', '360 CONTENDER', '360 RAMBLER', '360 TITAN', '360 SERVER', '360 SUPPORTER', '360 SUPPLIER', 'MULTI VISION', 'GABRIEL ROBERT II', 'FAMILY DAWN', 'VLADYKOV'):
    r = requests.get(B + '/vessels/search', headers=H, timeout=60, params={'query': n, 'datasets[0]': 'public-global-vessel-identity:latest', 'limit': 6})
    for e in (r.json().get('entries', []) if r.ok else []):
        for si in e.get('selfReportedInfo') or []:
            if (si.get('shipname') or '').upper().replace(' ', '') == n.replace(' ', ''):
                reg = (e.get('registryInfo') or [{}])[0]; ci = (e.get('combinedSourcesInfo') or [{}])[0]
                st = [g.get('name') for g in (ci.get('shiptypes') or [])]
                print('ID', n, '| MMSI', si.get('ssvid'), '| flag', si.get('flag'), '| IMO', si.get('imo') or reg.get('imo'), '| len', reg.get('lengthM'), '| gt', reg.get('tonnageGt'), '| type', st, '| owner', [o.get('name') for o in (e.get('registryOwners') or [])][:2], '| to', (si.get('transmissionDateTo') or '')[:10])
                if n == 'INTER VIKING':
                    ids.setdefault(n, []).append(si['id'])
    time.sleep(0.4)
for vid in ids.get('INTER VIKING', []):
    r = requests.get(B + '/events', headers=H, timeout=120, params={'vessels[0]': vid, 'datasets[0]': 'public-global-port-visits-events:latest', 'start-date': '2026-08-01', 'end-date': '2026-12-03', 'limit': 200, 'offset': 0})
    print('events', vid, r.status_code, r.text[:200] if not r.ok else '')
    if r.ok:
        for e in r.json().get('entries', []):
            pv = e.get('port_visit') or {}; p = e.get('position') or {}
            print('  IV', e['start'][:16], e['end'][:16], (pv.get('intermediateAnchorage') or {}).get('name'), (pv.get('intermediateAnchorage') or {}).get('flag'), round(p.get('lat', 0), 2), round(p.get('lon', 0), 2), round(pv.get('durationHrs') or 0, 1))
