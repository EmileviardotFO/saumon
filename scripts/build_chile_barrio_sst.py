#!/usr/bin/env python3
"""
data/chile_barrio_sst.json : temperature de surface barrio par barrio (ACS) au Chili, methode du bulletin Innovex.

NASA JPL MUR SST v4.1 (1 km) via les ERDDAP de la NOAA : moyenne, sur les 7 derniers jours, des mailles de mer situees
dans le contour officiel de chaque barrio (geoportail Subpesca). Ecart a la normale = anomalie MUR (climatologie
2003-2014). Ecart a l'an dernier = memes 7 jours, 52 semaines plus tot.

Trois requetes par zone (Los Lagos + Aysen, Magallanes) : une grille au pas de ~3 km, pas une requete par barrio.

    python3 scripts/build_chile_barrio_sst.py
"""
import collections
import csv
import datetime as dt
import io
import json
import math
import os
import re
import statistics as st
import time

import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'data', 'chile_barrio_sst.json')
GEO = os.path.join(ROOT, 'data', 'chile_acs.geojson')
G = 'https://geoportal.subpesca.cl/server/rest/services/GEOP_SUB/SRMPUB_STATS/MapServer/7/query'
HOSTS = ['https://upwell.pfeg.noaa.gov/erddap', 'https://coastwatch.pfeg.noaa.gov/erddap']
STRIDE = 3


def norm(a):
    return re.sub(r'[\s\-]', '', str(a or '')).upper()


def region(a):
    n = int(re.match(r'\d+', a).group(0)) if re.match(r'\d+', a) else 0
    return 'Los Lagos' if n <= 17 else 'Aysén' if n <= 41 else 'Magallanes'


def rings_of(g):
    return g['coordinates'] if g['type'] == 'Polygon' else [r for p in g['coordinates'] for r in p]


def inside(lon, lat, rings):
    c = False
    for r in rings:
        j = len(r) - 1
        for i in range(len(r)):
            xi, yi, xj, yj = r[i][0], r[i][1], r[j][0], r[j][1]
            if (yi > lat) != (yj > lat) and lon < (xj - xi) * (lat - yi) / (yj - yi) + xi:
                c = not c
            j = i
    return c


def polygons():
    try:
        r = requests.get(G, params={'where': '1=1', 'outFields': '*', 'outSR': 4326, 'geometryPrecision': 3, 'f': 'geojson'}, headers={'User-Agent': 'Mozilla/5.0'}, timeout=120)
        F = r.json()['features']
        return {norm(f['properties']['AGRUPCONCESIONESID']): rings_of(f['geometry']) for f in F}
    except Exception as e:  # noqa: BLE001
        print('geoportail indisponible, contours du depot :', str(e)[:80])
        return {f['properties']['id']: rings_of(f['geometry']) for f in json.load(open(GEO))['features']}


def grid(ds, var, t0, t1, box):
    """{(lat, lon): moyenne sur la periode} pour une boite (lat0, lat1, lon0, lon1)"""
    q = f'{ds}.csv?{var}[({t0}T09:00:00Z):1:({t1}T09:00:00Z)][({box[0]}):{STRIDE}:({box[1]})][({box[2]}):{STRIDE}:({box[3]})]'
    for i in range(6):
        h = HOSTS[i % 2]
        try:
            r = requests.get(f'{h}/griddap/{q}', timeout=600)
            time.sleep(2)
            if r.ok:
                acc = collections.defaultdict(list)
                for row in list(csv.reader(io.StringIO(r.text)))[2:]:
                    if row[3] not in ('', 'NaN'):
                        acc[(round(float(row[1]), 2), round(float(row[2]), 2))].append(float(row[3]))
                return {k: sum(v) / len(v) for k, v in acc.items() if len(v) >= 4}
            print('  HTTP', r.status_code, h.split('/')[2], r.text[:100].replace('\n', ' '), flush=True)
        except requests.RequestException as e:
            print('  err', str(e)[:80], flush=True)
        time.sleep(15 * (i + 1))
    return {}


def last_day(ds, var):
    for h in HOSTS:
        try:
            r = requests.get(f'{h}/griddap/{ds}.csv?{var}[(last)][(-42.3)][(-73.3)]', timeout=120)
            if r.ok:
                return dt.date.fromisoformat(r.text.strip().splitlines()[-1][:10])
        except requests.RequestException:
            pass
        time.sleep(5)
    raise SystemExit('MUR injoignable')


def main():
    P = polygons()
    d1 = last_day('jplMURSST41anom1day', 'sstAnom'); d0 = d1 - dt.timedelta(days=6)
    l1, l0 = d1 - dt.timedelta(days=364), d0 - dt.timedelta(days=364)
    groups = {'north': [a for a in P if region(a) != 'Magallanes'], 'south': [a for a in P if region(a) == 'Magallanes']}
    out = []
    for gname, ids in groups.items():
        if not ids:
            continue
        xs = [q[0] for a in ids for r in P[a] for q in r]; ys = [q[1] for a in ids for r in P[a] for q in r]
        box = (round(min(ys) - 0.05, 2), round(max(ys) + 0.05, 2), round(min(xs) - 0.05, 2), round(max(xs) + 0.05, 2))
        T = grid('jplMURSST41', 'analysed_sst', d0, d1, box)
        A = grid('jplMURSST41anom1day', 'sstAnom', d0, d1, box)
        L = grid('jplMURSST41', 'analysed_sst', l0, l1, box)
        print(gname, box, len(T), len(A), len(L), 'mailles', flush=True)
        for a in ids:
            rg = P[a]; x0, x1 = min(q[0] for r in rg for q in r), max(q[0] for r in rg for q in r); y0, y1 = min(q[1] for r in rg for q in r), max(q[1] for r in rg for q in r)
            cells = [k for k in A if y0 <= k[0] <= y1 and x0 <= k[1] <= x1 and inside(k[1], k[0], rg)]
            if not cells:      # barrio etroit : maille de mer la plus proche du centre, a moins de 6 km
                cy, cx = (y0 + y1) / 2, (x0 + x1) / 2
                near = sorted(A, key=lambda k: math.hypot(k[0] - cy, (k[1] - cx) * math.cos(math.radians(cy))))[:1]
                cells = [k for k in near if math.hypot(k[0] - cy, (k[1] - cx) * math.cos(math.radians(cy))) * 111 < 6]
            if not cells:
                continue
            t = [T[k] for k in cells if k in T]; ly = [L[k] for k in cells if k in L and k in T]
            z = {'id': a, 'region': region(a), 'n': len(cells), 'anom': round(st.mean(A[k] for k in cells), 2), 'max': round(max(A[k] for k in cells), 2),
                 't': round(st.mean(t), 2) if t else None, 'vs_ly': round(st.mean(T[k] - L[k] for k in cells if k in L and k in T), 2) if ly else None}
            out.append(z)
    out.sort(key=lambda z: -z['anom'])
    for i, z in enumerate(out):
        z['rank'] = i + 1
    reg = {}
    for r in ('Los Lagos', 'Aysén', 'Magallanes'):
        v = [z for z in out if z['region'] == r]
        if v:
            reg[r] = {'n': len(v), 'anom': round(st.mean(z['anom'] for z in v), 2), 'over2': sum(1 for z in v if z['anom'] >= 2),
                      'vs_ly': round(st.mean(z['vs_ly'] for z in v if z['vs_ly'] is not None), 2) if any(z['vs_ly'] is not None for z in v) else None}
    if not out:
        raise SystemExit('aucun barrio calcule : fichier laisse tel quel')
    json.dump({'meta': {'built': dt.datetime.now(dt.timezone.utc).isoformat(timespec='minutes'), 'from': d0.isoformat(), 'to': d1.isoformat(),
                        'source': 'NASA JPL MUR SST v4.1 (1 km) via NOAA ERDDAP; barrio outlines from the Subpesca geoportal',
                        'note': 'Average over seven days of the sea cells inside each barrio (ACS), sampled every 3 km. Gap to normal = MUR anomaly (2003–2014 climatology), the method of the Innovex climate bulletin. Last year = same seven days, 52 weeks earlier.'},
               'regions': reg, 'acs': out}, open(OUT, 'w'), separators=(',', ':'), ensure_ascii=False)
    print('Ecrit', OUT, len(out), 'barrios sur', len(P), '|', reg)
    print('top', [(z['id'], z['anom'], z['vs_ly']) for z in out[:8]])


if __name__ == '__main__':
    main()
