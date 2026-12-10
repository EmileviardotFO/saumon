"""Sonde Colombie-Britannique et Ecosse : les positions horaires de Global Fishing Watch (jeu « presence », AIS
satellite et terrestre, une position par heure et par navire) voient-elles les wellboats AUX FERMES et aux
stations d'abattage, la ou les escales (port visits) ne voient presque rien ?
(probe_gfw_presence.py, plus ancien, interrogeait toute la zone ecossaise d'un coup, par navire.)

Lit   data/canada_extra.json et data/canada_wellboats.json (fermes, stations et bateaux de C.-B.) ;
      data/scotland_weekly.json, les releves de poux de farming/donnees_gb (coordonnees des fermes),
      data/scotland_facilities.json (usines) et data/scotland_gfw.json (wellboats deja vus en Ecosse).
Ecrit sonde_out/gfw_presence.json (heures de presence par site, par navire et par jour) et un resume dans le journal.
Rien n'est publie. La cle GFW vient des secrets (S_GGLOBALFISHING_KEY ou S_GFW_TOKEN).

Methode : un rapport 4Wings par site (carre de +-0,015 degre, environ 1,5 km), group-by MMSI, pas journalier.
150 jours en general ; 480 jours pour Scottish Sea Farms et les usines ecossaises, pour comparer aux recoltes
trimestrielles publiees. Le jeu s'arrete 4 jours avant aujourd'hui. Un seul rapport a la fois est permis.
Ordre : C.-B., Scottish Sea Farms, usines ecossaises, puis les autres fermes ecossaises ; arret propre apres
BUDGET secondes (les sites restants sont notes « non interroge »).

    workflow « Sonde ponctuelle », script : probe_gfw_presence_sites.py
"""
import collections
import csv
import datetime as dt
import io
import json
import os
import pathlib
import sys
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
BUDGET = 50 * 60       # le workflow s'arrete a 60 minutes
T0 = time.time()


def sites_bc():
    S = []
    ex = json.load(open(ROOT / 'data' / 'canada_extra.json', encoding='utf-8'))
    L = ex['carcass']['sites']
    last = max(s['last'] for s in L)
    for s in L:
        if s['last'] == last and s.get('lat') and s['st'] in ('grow', 'harvest'):
            S.append(('BC', 'farm', s['n'], s['co'], s['st'], s['lat'], s['lon'], 150))
    wb = json.load(open(ROOT / 'data' / 'canada_wellboats.json', encoding='utf-8'))
    for k, v in sorted(wb['stations'].items(), key=lambda x: -x[1]['calls']):
        if k.startswith('BC|') and v['calls'] >= 10:
            S.append(('BC', 'station', k[3:], '', '', v['pos'][0], v['pos'][1], 150))
    return S, {str(s[1]).upper() for s in wb['stops'] if s[0] == 'BC'}


def sites_gb():
    """Fermes ecossaises avec du poisson (releves de poux), Scottish Sea Farms d'abord, et usines d'abattage."""
    S = []
    try:
        sys.path.insert(0, str(ROOT / 'scripts'))
        from build_scotland_facilities import osgb_to_wgs84
        now = json.load(open(ROOT / 'data' / 'scotland_weekly.json', encoding='utf-8'))['now']
        xy = {}
        for f in ('ms_sea_lice_current.csv', 'ms_sea_lice_archive.csv'):
            p = ROOT / 'farming' / 'donnees_gb' / f
            if p.exists():
                for r in csv.DictReader(open(p, encoding='utf-8-sig')):
                    if r['Site No'] not in xy and r['Easting'] and r['Northing']:
                        try:
                            xy[r['Site No']] = osgb_to_wgs84(float(r['Easting']), float(r['Northing']))
                        except ValueError:
                            pass
        farms = [('GB', 'farm', s['name'], s['co'], f"{round(100 * s['bio'] / s['cap'])} % plein" if s.get('bio') and s.get('cap') else '',
                  round(xy[s['site']][0], 5), round(xy[s['site']][1], 5), 480 if s['co'] == 'Scottish Sea Farms' else 150)
                 for s in now if s['site'] in xy]
        fac = json.load(open(ROOT / 'data' / 'scotland_facilities.json', encoding='utf-8'))
        plants = [('GB', 'station', p['name'][:22], p['co'], '', p['lat'], p['lon'], 480) for p in fac.get('plants', [])
                  if p.get('lat') and p.get('co') and p['kind'].startswith('harvest')]
        S = [x for x in farms if x[3] == 'Scottish Sea Farms'] + plants + [x for x in farms if x[3] != 'Scottish Sea Farms']
        g = json.load(open(ROOT / 'data' / 'scotland_gfw.json', encoding='utf-8'))
        known = {str(x[0]).upper() for x in g['stops'] if x[1] >= '2025-01'}
        return S, known
    except Exception as e:  # noqa: BLE001  une source ecossaise manque : on garde la C.-B.
        print('ATTENTION Ecosse : sites illisibles,', str(e)[:160]); return S, set()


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


def report(lat, lon, days):
    a = b - dt.timedelta(days=days)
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
    Sb, kb_ = sites_bc(); Sg, kg_ = sites_gb()
    known = {'BC': kb_, 'GB': kg_}
    S = Sb + Sg
    print(f'{len(Sb)} sites en C.-B., {len(Sg)} en Ecosse, jusqu\'au {b}')
    print('wellboats connus : C.-B.', sorted(kb_), '| Ecosse', sorted(kg_))
    res, first = [], True
    for reg, kind, name, co, st, lat, lon, days in S:
        if time.time() - T0 > BUDGET:
            res.append({'reg': reg, 'kind': kind, 'name': name, 'co': co, 'err': 'non interroge (temps ecoule)'}); continue
        rows, err = report(lat, lon, days)
        if rows is None:
            print(f'ATTENTION {reg} {kind} {name} : {err}'); res.append({'reg': reg, 'kind': kind, 'name': name, 'co': co, 'err': err}); time.sleep(3); continue
        if first and rows:
            print('exemple de ligne :', json.dumps(rows[0], ensure_ascii=False)[:400]); first = False
        V = collections.defaultdict(lambda: {'hours': 0.0, 'days': set(), 'type': '', 'flag': ''})
        for x in rows:
            n = (x.get('shipName') or x.get('shipname') or str(x.get('mmsi') or '?')).upper().strip()
            v = V[n]; v['hours'] += float(x.get('hours') or 0); v['days'].add(str(x.get('date'))[:10])
            v['type'] = x.get('vessel_type') or x.get('vesselType') or v['type']; v['flag'] = x.get('flag') or v['flag']
        boats = sorted(([n, round(v['hours'], 1), len(v['days']), v['type'], v['flag'], n in known[reg], sorted(v['days'])] for n, v in V.items()), key=lambda x: -x[1])
        kb = [x for x in boats if x[5]]
        print(f"{reg} {kind:7} {name[:22]:22} {(co or '')[:14]:14} {st:10} {days:3} j | navires {len(boats):3} | wellboats connus {len(kb)} : "
              + ', '.join(f'{x[0]} {x[1]} h sur {x[2]} j' for x in kb) + ' | autres : ' + ', '.join(f'{x[0]} ({x[3]}) {x[1]} h/{x[2]} j' for x in boats if not x[5])[:220])
        res.append({'reg': reg, 'kind': kind, 'name': name, 'co': co, 'st': st, 'lat': lat, 'lon': lon, 'days': days, 'boats': boats})
        time.sleep(2)
    for reg in ('BC', 'GB'):
        ok = [r for r in res if r['reg'] == reg and 'boats' in r]
        farms = [r for r in ok if r['kind'] == 'farm']
        miss = sum(1 for r in res if r['reg'] == reg and 'boats' not in r)
        print(f"\nRESUME {reg} : {len(farms)} fermes interrogees ({miss} sites sans reponse) ; un navire quelconque vu a {sum(1 for r in farms if r['boats'])} ; "
              f"un wellboat connu vu a {sum(1 for r in farms if any(x[5] for x in r['boats']))}.")
        # jours-bateau de wellboats connus, par mois et par fermier : a comparer aux exportations et aux recoltes publiees
        for kind in ('farm', 'station'):
            mo = collections.defaultdict(collections.Counter)
            for r in ok:
                if r['kind'] == kind:
                    for x in r['boats']:
                        if x[5]:
                            for d in x[6]:
                                mo[r['co'] or '?'][d[:7]] += 1
            for co, c in sorted(mo.items()):
                print(f"  {reg} {kind} {co} : jours-bateau par mois", dict(sorted(c.items())))
    json.dump({'to': str(b), 'box_deg': D, 'known': {k: sorted(v) for k, v in known.items()}, 'sites': res}, open(OUT / 'gfw_presence.json', 'w', encoding='utf-8'), ensure_ascii=False)


if __name__ == '__main__':
    main()
