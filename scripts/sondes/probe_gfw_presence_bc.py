"""Sonde Colombie-Britannique : les positions horaires de Global Fishing Watch (jeu « presence », AIS satellite
et terrestre, une position par heure et par navire) voient-elles les wellboats AUX FERMES, la ou les escales
(port visits) ne voient presque rien ?

Lit   data/canada_extra.json (fermes de C.-B. avec coordonnees), data/canada_wellboats.json (stations, bateaux connus).
Ecrit sonde_out/gfw_presence_bc.json (heures de presence par site, par navire et par jour) et un resume dans le journal.
Rien n'est publie. La cle GFW vient des secrets (S_GGLOBALFISHING_KEY ou S_GFW_TOKEN).

Methode : un rapport 4Wings par site (carre de +-0,015 degre, environ 1,5 km), group-by MMSI, pas journalier,
sur 150 jours. Le jeu s'arrete 4 jours avant aujourd'hui. Un seul rapport a la fois est permis : on attend entre deux.

    workflow « Sonde ponctuelle », script : probe_gfw_presence_bc.py
"""
import collections
import datetime as dt
import io
import json
import os
import pathlib
import time
import zipfile

import requests

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
OUT = ROOT / 'sonde_out'
B = 'https://gateway.api.globalfishingwatch.org/v3/4wings/report'
tok = next((os.environ[k].strip() for k in ('S_GGLOBALFISHING_KEY', 'GGLOBALFISHING_KEY', 'S_GFW_TOKEN', 'GFW_TOKEN') if os.environ.get(k)), None)
H = {'Authorization': f'Bearer {tok}', 'Content-Type': 'application/json'}
D = 0.015
b = dt.date.today() - dt.timedelta(days=5)
a = b - dt.timedelta(days=150)


def sites():
    S = []
    ex = json.load(open(ROOT / 'data' / 'canada_extra.json', encoding='utf-8'))
    L = ex['carcass']['sites']
    last = max(s['last'] for s in L)
    for s in L:
        if s['last'] == last and s.get('lat') and s['st'] in ('grow', 'harvest'):
            S.append(('farm', s['n'], s['co'], s['st'], s['lat'], s['lon']))
    wb = json.load(open(ROOT / 'data' / 'canada_wellboats.json', encoding='utf-8'))
    for k, v in sorted(wb['stations'].items(), key=lambda x: -x[1]['calls']):
        if k.startswith('BC|') and v['calls'] >= 10:
            S.append(('station', k[3:], '', '', v['pos'][0], v['pos'][1]))
    known = {str(s[1]).upper() for s in wb['stops'] if s[0] == 'BC'}
    return S, known


def rows_of(r):
    """Le rapport arrive en JSON direct ou dans un zip : on rend la liste des lignes."""
    ct = r.headers.get('content-type', '')
    if 'zip' in ct or r.content[:2] == b'PK':
        z = zipfile.ZipFile(io.BytesIO(r.content))
        n = next((x for x in z.namelist() if x.lower().endswith('.json')), None)
        j = json.loads(z.read(n)) if n else {}
    else:
        j = r.json()
    out = []

    def walk(o):
        if isinstance(o, dict):
            if 'hours' in o and ('mmsi' in o or 'shipName' in o or 'vesselId' in o or 'vessel_id' in o):
                out.append(o)
            else:
                for v in o.values():
                    walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(j)
    return out


def report(lat, lon):
    gj = {'type': 'FeatureCollection', 'features': [{'type': 'Feature', 'properties': {}, 'geometry': {'type': 'Polygon', 'coordinates': [[
        [lon - D * 1.5, lat - D], [lon + D * 1.5, lat - D], [lon + D * 1.5, lat + D], [lon - D * 1.5, lat + D], [lon - D * 1.5, lat - D]]]}}]}
    P = {'format': 'JSON', 'group-by': 'MMSI', 'temporal-resolution': 'DAILY', 'datasets[0]': 'public-global-presence:latest',
         'date-range': f'{a},{b}', 'spatial-aggregation': 'true'}
    for i in range(6):
        r = requests.post(B, headers=H, params=P, json={'geojson': gj}, timeout=300)
        if r.status_code == 429 or r.status_code >= 500:      # un rapport a la fois, ou delai depasse : on attend
            time.sleep(20 + 20 * i); continue
        if not r.ok:
            return None, f'HTTP {r.status_code} {r.text[:200]}'
        try:
            return rows_of(r), ''
        except Exception as e:  # noqa: BLE001
            return None, f'reponse illisible : {str(e)[:120]} | {r.content[:200]!r}'
    return None, f'HTTP {r.status_code} apres 6 essais {r.text[:150]}'


def main():
    if not tok:
        print('pas de cle GFW'); return
    OUT.mkdir(exist_ok=True)
    S, known = sites()
    print(f'{len(S)} sites, du {a} au {b} ; wellboats connus en C.-B. : {sorted(known)}')
    res, first = [], True
    for kind, name, co, st, lat, lon in S:
        rows, err = report(lat, lon)
        if rows is None:
            print(f'ATTENTION {kind} {name} : {err}'); res.append({'kind': kind, 'name': name, 'err': err}); time.sleep(3); continue
        if first and rows:
            print('exemple de ligne :', json.dumps(rows[0], ensure_ascii=False)[:400]); first = False
        V = collections.defaultdict(lambda: {'hours': 0.0, 'days': set(), 'type': '', 'flag': ''})
        for x in rows:
            n = (x.get('shipName') or x.get('shipname') or str(x.get('mmsi') or '?')).upper().strip()
            v = V[n]; v['hours'] += float(x.get('hours') or 0); v['days'].add(str(x.get('date'))[:10])
            v['type'] = x.get('vessel_type') or x.get('vesselType') or v['type']; v['flag'] = x.get('flag') or v['flag']
        boats = sorted(([n, round(v['hours'], 1), len(v['days']), v['type'], v['flag'], n in known, sorted(v['days'])] for n, v in V.items()), key=lambda x: -x[1])
        kb = [x for x in boats if x[5]]
        print(f"{kind:7} {name[:22]:22} {co[:14]:14} {st:8} navires {len(boats):3} | wellboats connus {len(kb)} : "
              + ', '.join(f'{x[0]} {x[1]} h sur {x[2]} j' for x in kb) + ' | autres : ' + ', '.join(f'{x[0]} ({x[3]}) {x[1]} h/{x[2]} j' for x in boats if not x[5])[:260])
        res.append({'kind': kind, 'name': name, 'co': co, 'st': st, 'lat': lat, 'lon': lon, 'boats': boats})
        time.sleep(2)
    ok = [r for r in res if 'boats' in r]
    farms = [r for r in ok if r['kind'] == 'farm']
    seen = [r for r in farms if any(x[5] for x in r['boats'])]
    anyb = [r for r in farms if r['boats']]
    print(f"\nRESUME : {len(farms)} fermes interrogees ; un navire quelconque vu a {len(anyb)} ; un wellboat connu vu a {len(seen)}.")
    harv = [r for r in farms if r['st'] == 'harvest']
    print(f"Fermes en recolte (juin) : {len(harv)}, dont wellboat connu vu : {sum(1 for r in harv if any(x[5] for x in r['boats']))}.")
    # jours de presence des wellboats connus aux fermes, par mois : a comparer aux exportations mensuelles
    mo = collections.Counter()
    for r in farms:
        for x in r['boats']:
            if x[5]:
                for d in x[6]:
                    mo[d[:7]] += 1
    print('Jours-bateau de wellboats connus aux fermes, par mois :', dict(sorted(mo.items())))
    json.dump({'from': str(a), 'to': str(b), 'box_deg': D, 'known': sorted(known), 'sites': res}, open(OUT / 'gfw_presence_bc.json', 'w', encoding='utf-8'), ensure_ascii=False)


if __name__ == '__main__':
    main()
