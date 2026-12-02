#!/usr/bin/env python3
"""
data/canada_wellboats.json : livraisons des wellboats aux usines canadiennes depuis 400 jours (Global Fishing Watch,
escales detectees a partir de l'AIS, quelques jours de retard).
  Baie de Fundy : Blacks Harbour (usine Cooke, Nouveau-Brunswick), Digby (Nouvelle-Ecosse).
  Colombie-Britannique : Port Hardy (usine Mowi) et mouillages voisins des usines (identifiants GFW gardes tels quels).
  Terre-Neuve : escales a Cashel Cove pendant la saison d'abattage (decembre-mai) ; le reste de la cote sud n'est pas couvert.

    GGLOBALFISHING_KEY=... python3 scripts/build_canada_wellboats.py
"""
import collections, datetime as dt, json, os, time
import requests
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'data', 'canada_wellboats.json')
B = 'https://gateway.api.globalfishingwatch.org/v3'
BOX = {'NB': [-67.3, 44.3, -65.5, 45.4], 'BC': [-128.6, 48.9, -124.5, 51.2], 'NL': [-59.5, 46.6, -53.0, 48.3]}
BOATS = {'NB': ('OCEANPROVIDER1', 'RONJA CARRIER', 'COLBY PERCE', 'ROY KRISTIAN', 'AQUA JEWEL'), 'BC': ('RONJA ISLANDER', 'ORCA CHIEF', 'AMARISSA JOYE', 'AQUA TROMOY'),
         'NL': ('ROY KRISTIAN', 'NORCON TRITON', 'COLBY PERCE', 'RONJA CARRIER', 'OCEANPROVIDER1')}


def main():
    tok = next((os.environ[k].strip() for k in ('GGLOBALFISHING_KEY', 'GFW_TOKEN', 'S_GGLOBALFISHING_KEY') if os.environ.get(k)), None)
    if not tok:
        print('pas de cle GFW'); return
    H = {'Authorization': f'Bearer {tok}'}
    a = (dt.date.today() - dt.timedelta(days=430)).isoformat(); b = (dt.date.today() + dt.timedelta(days=1)).isoformat()
    stops = []
    for reg, (x0, y0, x1, y1) in BOX.items():
        poly = {'type': 'Polygon', 'coordinates': [[[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]]]}
        for vt in ('CARRIER', 'FISHING'):
            off = 0
            while True:
                r = requests.post(B + '/events', headers=H, params={'limit': 500, 'offset': off}, timeout=180,
                                  json={'datasets': ['public-global-port-visits-events:latest'], 'startDate': a, 'endDate': b, 'geometry': poly, 'vesselTypes': [vt]})
                if not r.ok:
                    raise SystemExit(f'{reg} {vt} HTTP {r.status_code} {r.text[:200]}')
                j = r.json()
                for e in j.get('entries', []):
                    v = e.get('vessel') or {}; n = (v.get('name') or '').upper(); pv = e.get('port_visit') or {}; p = e.get('position') or {}
                    if n in BOATS[reg]:
                        an = ((pv.get('intermediateAnchorage') or pv.get('startAnchorage') or {}).get('name') or '?').upper()
                        stops.append([reg, n, e['start'][:16], e['end'][:16], an, round(pv.get('durationHrs') or 0, 1), round(p.get('lat', 0), 3), round(p.get('lon', 0), 3)])
                if not j.get('entries') or not j.get('nextOffset'):
                    break
                off = j['nextOffset']; time.sleep(0.3)
    stops.sort(key=lambda x: x[2])
    wk = collections.defaultdict(lambda: collections.Counter()); pos = {}
    for reg, n, s, e, an, h, la, lo in stops:
        d = dt.date.fromisoformat(s[:10]); y, w, _ = d.isocalendar()
        if h >= 1:
            wk[f'{y}-W{w:02d}'][f'{reg}|{an}'] += 1; pos[f'{reg}|{an}'] = [la, lo]
    tot = collections.Counter()
    for v in wk.values():
        tot.update(v)
    out = {'meta': {'built': dt.date.today().isoformat(), 'last': stops[-1][2] if stops else None, 'source': 'Global Fishing Watch port visits (AIS)',
                    'note': 'A call = a stop of one hour or more by a wellboat at a port or anchorage. Newfoundland: only calls at Cashel Cove are detected (harvest season December-May).'},
           'stations': {k: {'calls': v, 'pos': pos[k]} for k, v in tot.most_common()},
           'weekly': {k: dict(v) for k, v in sorted(wk.items())}, 'stops': stops[-600:]}
    json.dump(out, open(OUT, 'w'), separators=(',', ':'), ensure_ascii=False)
    print('Ecrit', OUT, len(stops), 'escales ;', tot.most_common(12))


if __name__ == '__main__':
    main()
