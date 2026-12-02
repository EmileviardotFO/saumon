#!/usr/bin/env python3
"""
data/faroe_wellboats.json : escales des wellboats et navires de service feroiens (Bakkafrost surtout) depuis 120 jours,
d'apres Global Fishing Watch (API v3, escales detectees a partir de l'AIS, quelques jours de retard).
Aux Feroe les stations d'abattage sont dans des ports connus de GFW : une escale du wellboat = une livraison.
  Toftir / Strendur / Runavik = Glyvrar (usine Bakkafrost, Skalafjordur) ; Vagur = station de Suduroy.

    GGLOBALFISHING_KEY=... python3 scripts/build_faroe_wellboats.py
"""
import collections, datetime as dt, json, os, time
import requests
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'data', 'faroe_wellboats.json')
B = 'https://gateway.api.globalfishingwatch.org/v3'
POLY = {'type': 'Polygon', 'coordinates': [[[-7.8, 61.3], [-6.2, 61.3], [-6.2, 62.5], [-7.8, 62.5], [-7.8, 61.3]]]}
BOATS = {'HANS A BAKKA': ('Bakkafrost', 'wellboat'), 'BAKKANES': ('Bakkafrost', 'wellboat'), 'STIGABRUGV': ('Bakkafrost', 'service'), 'ROLAND': ('Bakkafrost', 'service'),
         'BAKKAFOSSUR': ('Bakkafrost', 'service'), 'MARTIN': ('Bakkafrost', 'service'), 'VESTHAV': ('other', 'wellboat')}
PLANT = {'TOFTIR': 'Glyvrar plant', 'STRENDUR': 'Glyvrar plant', 'RUNAVIK': 'Glyvrar plant', 'GLYVRAR': 'Glyvrar plant', 'VAGUR': 'Vágur plant (Suðuroy)'}


def main():
    tok = next((os.environ[k].strip() for k in ('GGLOBALFISHING_KEY', 'GFW_TOKEN', 'S_GGLOBALFISHING_KEY') if os.environ.get(k)), None)
    if not tok:
        print('pas de cle GFW'); return
    H = {'Authorization': f'Bearer {tok}'}
    a = (dt.date.today() - dt.timedelta(days=400)).isoformat(); b = (dt.date.today() + dt.timedelta(days=1)).isoformat()
    stops = []
    for vt in ('CARRIER', 'CARGO'):
        off = 0
        while True:
            r = requests.post(B + '/events', headers=H, params={'limit': 500, 'offset': off}, timeout=180,
                              json={'datasets': ['public-global-port-visits-events:latest'], 'startDate': a, 'endDate': b, 'geometry': POLY, 'vesselTypes': [vt]})
            if not r.ok:
                raise SystemExit(f'{vt} HTTP {r.status_code} {r.text[:200]}')
            j = r.json()
            for e in j.get('entries', []):
                v = e.get('vessel') or {}; n = (v.get('name') or '').upper(); pv = e.get('port_visit') or {}; p = e.get('position') or {}
                if n in BOATS:
                    an = ((pv.get('intermediateAnchorage') or pv.get('startAnchorage') or {}).get('name') or '').upper()
                    stops.append([n, e['start'][:16], e['end'][:16], an, round(pv.get('durationHrs') or 0, 1), round(p.get('lat', 0), 3), round(p.get('lon', 0), 3)])
            if not j.get('entries') or not j.get('nextOffset'):
                break
            off = j['nextOffset']; time.sleep(0.3)
    stops.sort(key=lambda x: x[1])
    wk = collections.defaultdict(lambda: collections.Counter())
    for n, s, e, an, h, la, lo in stops:
        d = dt.date.fromisoformat(s[:10]); y, w, _ = d.isocalendar()
        if BOATS[n][1] == 'wellboat' and an in PLANT and h >= 2:
            wk[f'{y}-W{w:02d}'][PLANT[an]] += 1
    # chargements : escale courte (moins de 10 h) d'un wellboat dans un port voisin d'une ferme, avant de livrer
    LOAD = {'LEIRVIK': 'Gøtuvík'}
    ld = collections.defaultdict(lambda: collections.Counter())
    for n, s, e, an, h, la, lo in stops:
        if BOATS[n][1] == 'wellboat' and an in LOAD and h < 10:
            d = dt.date.fromisoformat(s[:10]); y, w, _ = d.isocalendar(); ld[f'{y}-W{w:02d}'][LOAD[an]] += 1
    out = {'meta': {'built': dt.date.today().isoformat(), 'last': stops[-1][1] if stops else None, 'source': 'Global Fishing Watch port visits (AIS)',
                    'note': 'A delivery = a call of 2 hours or more by a wellboat at a harvest station. Positions arrive a few days late.'},
           'boats': {k: {'co': v[0], 'kind': v[1]} for k, v in BOATS.items()},
           'weekly': {k: dict(v) for k, v in sorted(wk.items())}, 'loadings': {k: dict(v) for k, v in sorted(ld.items())}, 'stops': stops[-400:]}
    json.dump(out, open(OUT, 'w'), separators=(',', ':'), ensure_ascii=False)
    print('Ecrit', OUT, len(stops), 'escales ;', dict(list(out['weekly'].items())[-6:]))


if __name__ == '__main__':
    main()
