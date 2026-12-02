#!/usr/bin/env python3
"""
data/chile_sst_mur.json : temperature de surface sur les zones d'elevage chiliennes, a 1 km.

Source : NASA JPL MUR SST v4.1 (analyse multi-satellites a 0,01°, quotidienne), servie par les ERDDAP de la NOAA
(upwell / coastwatch.pfeg, miroir EMODnet). C'est la source du bulletin climatique d'Innovex repris par InfoSALMON :
a 1 km on voit l'interieur des fjords et la mer interieure de Chiloe, ce que le point OISST a 25 km (sea_temp.json)
ne voit pas.

  - temperature du jour (analysed_sst) sur ~75 jours, et les memes jours un an plus tot ;
  - anomalie officielle MUR (jplMURSST41anom1day : ecart a la climatologie MUR du jour).

Une maille de mer est cherchee une fois par zone (la plus proche du point dans un carre de ±0,1°), puis gardee.
Les requetes sont espacees : les ERDDAP de la NOAA bannissent les adresses qui enchainent les requetes.

    python3 scripts/build_chile_mur.py
"""
import csv
import datetime as dt
import io
import json
import math
import os
import statistics as st
import time

import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'data', 'chile_sst_mur.json')
HOSTS = ['https://upwell.pfeg.noaa.gov/erddap', 'https://coastwatch.pfeg.noaa.gov/erddap']
DAYS = 75
# zones d'elevage (barrios / ACS), du nord au sud
ZONES = [
    ('cl_m_reloncavi', 'Los Lagos', 'Seno de Reloncaví', -41.65, -72.75),
    ('cl_m_calbuco', 'Los Lagos', 'Calbuco', -41.80, -73.05),
    ('cl_m_hualaihue', 'Los Lagos', 'Hualaihué', -42.10, -72.75),
    ('cl_m_dalcahue', 'Los Lagos', 'Chiloé interior (Dalcahue)', -42.30, -73.45),
    ('cl_m_castro', 'Los Lagos', 'Castro–Chonchi', -42.55, -73.65),
    ('cl_m_quellon', 'Los Lagos', 'Quellón', -43.15, -73.55),
    ('cl_m_melinka', 'Aysén', 'Melinka–Corcovado', -43.90, -73.75),
    ('cl_m_puyuhuapi', 'Aysén', 'Puyuhuapi', -44.40, -72.95),
    ('cl_m_cisnes', 'Aysén', 'Chonos–Cisnes', -44.70, -73.60),
    ('cl_m_moraleda', 'Aysén', 'Canal Moraleda', -45.30, -73.40),
    ('cl_m_aysen', 'Aysén', 'Fiordo Aysén', -45.35, -73.00),
    ('cl_m_natales', 'Magallanes', 'Última Esperanza (Natales)', -51.65, -72.65),
    ('cl_m_riesco', 'Magallanes', 'Isla Riesco', -52.80, -72.80),
    ('cl_m_jeronimo', 'Magallanes', 'Canal Jerónimo', -53.45, -72.35),
]


def get(path):
    for i in range(6):
        h = HOSTS[i % len(HOSTS)]
        try:
            r = requests.get(f'{h}/griddap/{path}', timeout=240)
            time.sleep(2)
            if r.ok:
                return list(csv.reader(io.StringIO(r.text)))[2:]
            if r.status_code == 404 and 'no matching' in r.text.lower():
                return []
            print('  HTTP', r.status_code, h, r.text[:120].replace('\n', ' '))
        except requests.RequestException as e:
            print('  err', h, str(e)[:100])
        time.sleep(15 * (i + 1))
    return None


def fl(x):
    try:
        v = float(x)
        return None if math.isnan(v) else v
    except (TypeError, ValueError):
        return None


def sea_cell(la, lo, day):
    rows = get(f'jplMURSST41.csv?analysed_sst[({day}T09:00:00Z)][({la - 0.1}):({la + 0.1})][({lo - 0.1}):({lo + 0.1})]')
    best = None
    for r in rows or []:
        v = fl(r[3])
        if v is None:
            continue
        d = math.hypot(float(r[1]) - la, (float(r[2]) - lo) * math.cos(math.radians(la)))
        if best is None or d < best[0]:
            best = (d, round(float(r[1]), 3), round(float(r[2]), 3))
    return [best[1], best[2]] if best else None


def series(ds, var, la, lo, d0, d1):
    end = 'last' if d1 == 'last' else f'{d1}T09:00:00Z'
    rows = get(f'{ds}.csv?{var}[({d0}T09:00:00Z):1:({end})][({la})][({lo})]')
    return {r[0][:10]: fl(r[3]) for r in rows or [] if fl(r[3]) is not None}


def main():
    try:
        r = requests.get(HOSTS[0] + '/info/jplMURSST41anom1day/index.csv', timeout=60)
        for row in csv.reader(io.StringIO(r.text)):
            if len(row) > 4 and row[2] in ('summary', 'title', 'comment', 'climatology', 'references'):
                print('INFO', row[2], ':', row[4][:400])
        time.sleep(2)
    except requests.RequestException:
        pass
    old = json.load(open(OUT)) if os.path.exists(OUT) else {}
    cells = {z['id']: z['cell'] for z in old.get('zones', []) if z.get('cell')}
    last = get('jplMURSST41.csv?analysed_sst[(last)][(-42.3)][(-73.3)]')
    if not last:
        raise SystemExit('MUR injoignable')
    d1 = dt.date.fromisoformat(last[0][0][:10])
    d0 = d1 - dt.timedelta(days=DAYS - 1)
    ly = lambda d: d - dt.timedelta(days=364)      # meme jour de semaine un an plus tot
    out, errs = [], []
    for zid, reg, name, la, lo in ZONES:
        c = cells.get(zid) or sea_cell(la, lo, (d1 - dt.timedelta(days=3)).isoformat())
        if not c:
            errs.append(f'{name}: no sea cell'); print(name, 'pas de maille de mer'); continue
        t = series('jplMURSST41', 'analysed_sst', c[0], c[1], d0.isoformat(), d1.isoformat())
        a = series('jplMURSST41anom1day', 'sstAnom', c[0], c[1], d0.isoformat(), 'last')     # l'anomalie a un jour de retard
        p = series('jplMURSST41', 'analysed_sst', c[0], c[1], ly(d0).isoformat(), ly(d1).isoformat())
        if not t:
            errs.append(f'{name}: no data'); continue
        days = []
        for i in range(DAYS):
            d = d0 + dt.timedelta(days=i); k = d.isoformat()
            if k in t:
                days.append([k, round(t[k], 2), None if a.get(k) is None else round(a[k], 2), None if p.get(ly(d).isoformat()) is None else round(p[ly(d).isoformat()], 2)])
        w = [x for x in days if x[2] is not None][-7:] or days[-7:]
        f = lambda j: round(st.mean(x[j] for x in w if x[j] is not None), 2) if any(x[j] is not None for x in w) else None
        out.append({'id': zid, 'region': reg, 'name': name, 'lat': la, 'lon': lo, 'cell': c, 'days': days,
                    'w': {'t': f(1), 'anom': f(2), 'ly': f(3), 'vs_ly': round(f(1) - f(3), 2) if f(3) is not None else None,
                          'hot': sum(1 for x in w if x[1] >= 16.5)}})
        print(f"{name:28s} {c} 7 j {out[-1]['w']}")
    reg = {}
    for r in ('Los Lagos', 'Aysén', 'Magallanes'):
        zs = [z['w'] for z in out if z['region'] == r and z['w']['anom'] is not None]
        if zs:
            reg[r] = {'anom': round(st.mean(z['anom'] for z in zs), 2), 'max': round(max(z['anom'] for z in zs), 2),
                      'vs_ly': round(st.mean(z['vs_ly'] for z in zs if z['vs_ly'] is not None), 2) if any(z['vs_ly'] is not None for z in zs) else None,
                      't': round(st.mean(z['t'] for z in zs), 2), 'n': len(zs)}
    json.dump({'meta': {'built': dt.datetime.now(dt.timezone.utc).isoformat(timespec='minutes'), 'to': d1.isoformat(),
                        'source': 'NASA JPL MUR SST v4.1 (multi-satellite analysis, 0.01° ≈ 1 km, daily), via NOAA ERDDAP; anomaly = jplMURSST41anom1day (gap to the MUR daily climatology 2003-2014)',
                        'note': 'Same satellite product as the Innovex climate bulletin. One sea cell per farming area; 7-day averages. Last year = same days 52 weeks earlier.',
                        'errors': errs},
               'regions': reg, 'zones': out}, open(OUT, 'w'), separators=(',', ':'), ensure_ascii=False, allow_nan=False)
    print('Ecrit', OUT, len(out), 'zones ;', reg)


if __name__ == '__main__':
    main()
