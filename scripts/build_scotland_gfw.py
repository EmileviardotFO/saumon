#!/usr/bin/env python3
"""
Wellboats en Ecosse depuis 2021, d'apres Global Fishing Watch (API v3, escales detectees a partir de l'AIS).

  data/scotland_gfw_raw.json  : escales des navires classes 'carrier' par GFW (les wellboats y sont) dans la zone
                                salmonicole ecossaise (ouest, Orcades, Shetland), mois par mois. Cache : seuls les
                                deux derniers mois sont relus.
  data/scotland_gfw.json      : escales des wellboats rattachees a une ferme (moins de 1,5 km d'un site des releves
                                de poux) et croisement avec les mises a l'eau et les fins de cycle (scotland_cycles.json).

    GGLOBALFISHING_KEY=... python3 scripts/build_scotland_gfw.py      # telecharge puis analyse
    python3 scripts/build_scotland_gfw.py --analyse                   # analyse seule, sur le cache
"""
import collections
import csv
import datetime as dt
import json
import math
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, 'data', 'scotland_gfw_raw.json')
OUT = os.path.join(ROOT, 'data', 'scotland_gfw.json')
GB = os.path.join(ROOT, 'farming', 'donnees_gb')
B = 'https://gateway.api.globalfishingwatch.org/v3'
PV = 'public-global-port-visits-events:latest'
POLY = {'type': 'Polygon', 'coordinates': [[[-8.0, 55.2], [-0.6, 55.2], [-0.6, 61.0], [-8.0, 61.0], [-8.0, 55.2]]]}
START = (2021, 1)
WB = ('RONJA', 'INTER ', 'MIGDALE', 'TERNESKJAER', 'AQUA ', 'GRIP', 'SEIHAV', 'SEIGRUNN', 'STEINAR', 'BOE ', 'DROTTNING', 'KVITHOLM',
      'HORDAFOR', 'FAEROY', 'VOLDNES', 'HAVSTRAUM', 'STRILBAS', 'GUDRUN', 'SVANAUG', 'RONJAFISK', 'BJORGVIN', 'OHAV', 'LADY ')


def fetch():
    import requests
    tok = next((os.environ[k].strip() for k in ('GGLOBALFISHING_KEY', 'GFW_TOKEN', 'S_GGLOBALFISHING_KEY') if os.environ.get(k)), None)
    if not tok:
        print('pas de cle GFW : analyse du cache seulement'); return
    H = {'Authorization': f'Bearer {tok}'}

    def month(y, m):
        a = dt.date(y, m, 1); b = (a + dt.timedelta(days=32)).replace(day=1)
        rows, off = [], 0
        while True:
            for i in range(5):
                try:
                    r = requests.post(B + '/events', headers=H, params={'limit': 500, 'offset': off}, timeout=180,
                                      json={'datasets': [PV], 'startDate': a.isoformat(), 'endDate': b.isoformat(), 'geometry': POLY, 'vesselTypes': ['CARRIER']})
                    if r.status_code in (429, 500, 502, 503, 504):
                        time.sleep(10 * (i + 1)); continue
                    break
                except requests.RequestException:
                    time.sleep(10 * (i + 1))
            if not r.ok:
                raise RuntimeError(f'{y}-{m} HTTP {r.status_code} {r.text[:200]}')
            j = r.json()
            for e in j.get('entries', []):
                v = e.get('vessel') or {}; pv = e.get('port_visit') or {}; p = e.get('position') or {}
                an = pv.get('intermediateAnchorage') or pv.get('startAnchorage') or {}
                if e.get('start', '')[:7] != f'{y}-{m:02d}':
                    continue
                rows.append([v.get('name'), v.get('ssvid'), e.get('start', '')[:16], e.get('end', '')[:16], round(p.get('lat', 0), 4), round(p.get('lon', 0), 4),
                             an.get('name'), round(pv.get('durationHrs') or 0, 1)])
            if not j.get('entries') or not j.get('nextOffset'):
                return rows
            off = j['nextOffset']

    old = json.load(open(RAW)) if os.path.exists(RAW) else {'months': {}}
    months = old.get('months', {})
    today = dt.date.today(); keep = (today.replace(day=1) - dt.timedelta(days=1)).replace(day=1)
    y, m = START
    while (y, m) <= (today.year, today.month):
        k = f'{y}-{m:02d}'
        if k not in months or dt.date(y, m, 1) >= keep:
            months[k] = month(y, m); print(k, len(months[k]), 'escales')
        m += 1
        if m == 13:
            y, m = y + 1, 1
    json.dump({'meta': {'source': 'Global Fishing Watch API v3, public-global-port-visits-events, vessels typed carrier (AIS)', 'built': today.isoformat(),
                        'fields': ['name', 'mmsi', 'start', 'end', 'lat', 'lon', 'anchorage', 'hours']}, 'months': months}, open(RAW, 'w'), separators=(',', ':'))


def ll(E, N):
    sys.path.insert(0, os.path.join(ROOT, 'scripts'))
    from build_scotland_facilities import osgb_to_wgs84
    return osgb_to_wgs84(E, N)


def km(a, b, c, d):
    return 6371 * math.hypot(math.radians(d - b) * math.cos(math.radians((a + c) / 2)), math.radians(c - a))


def analyse():
    R = json.load(open(RAW))
    C = json.load(open(os.path.join(ROOT, 'data', 'scotland_cycles.json')))
    sites = C['sites']
    xy = {}
    for f in ('ms_sea_lice_archive.csv', 'ms_sea_lice_current.csv'):
        p = os.path.join(GB, f)
        if os.path.exists(p):
            for r in csv.DictReader(open(p, encoding='utf-8-sig')):
                if r['Site No'] in sites and r['Site No'] not in xy and r['Easting'] and r['Northing']:
                    try:
                        xy[r['Site No']] = ll(float(r['Easting']), float(r['Northing']))
                    except ValueError:
                        pass
    grid = collections.defaultdict(list)
    for s, (la, lo) in xy.items():
        grid[(round(la, 1), round(lo, 1))].append(s)
    FAC = json.load(open(os.path.join(ROOT, 'data', 'scotland_facilities.json')))
    plants = [(p['lat'], p['lon'], p['name']) for p in FAC.get('plants', []) if p.get('lat')]
    stops = []
    for k, rows in R['months'].items():
        for name, mmsi, a, b, la, lo, anc, h in rows:
            if not name or not name.upper().startswith(WB):
                continue
            best = None
            for dla in (-0.1, 0, 0.1):
                for dlo in (-0.1, 0, 0.1):
                    for s in grid.get((round(la + dla, 1), round(lo + dlo, 1)), []):
                        d = km(la, lo, *xy[s])
                        if d < 1.5 and (best is None or d < best[0]):
                            best = (d, s)
            pl = next((n for pla, plo, n in plants if km(la, lo, pla, plo) < 3), None)
            stops.append({'boat': name, 'a': a, 'b': b, 'h': h, 'site': best[1] if best else None, 'port': anc, 'plant': pl})
    stops.sort(key=lambda x: x['a'])
    by_site = collections.defaultdict(list)
    for x in stops:
        if x['site']:
            by_site[x['site']].append(x)
    # croisement avec les mises a l'eau et les fins de cycle (releves de poux)
    lw = C['meta']['last_week']
    res = {'stock': [], 'end': []}
    for site, a, b, left, open_, wd, months in C['cycles']:
        S = by_site.get(site, [])
        if not left and a >= '2021-03-01':
            d0 = dt.date.fromisoformat(a)
            v = [x for x in S if -28 <= (dt.date.fromisoformat(x['a'][:10]) - d0).days <= 35]
            res['stock'].append([site, a, len(v), round(sum(x['h'] for x in v), 1), sorted({x['boat'] for x in v})])
        if not open_:
            d1 = dt.date.fromisoformat(b)
            v = [x for x in S if -70 <= (dt.date.fromisoformat(x['a'][:10]) - d1).days <= 10]
            res['end'].append([site, b, len(v), round(sum(x['h'] for x in v), 1), sorted({x['boat'] for x in v})])
    # stats par fermier
    stat = {}
    for kind in ('stock', 'end'):
        g = collections.defaultdict(list)
        for site, d, n, h, boats in res[kind]:
            g[(sites[site]['co'])].append(n)
        stat[kind] = {c: {'events': len(v), 'with_boat': sum(1 for n in v if n), 'median_stops': sorted(v)[len(v) // 2]} for c, v in g.items() if c != 'Other'}
    # escales par mois et par fermier (sur ferme)
    mo = collections.defaultdict(lambda: collections.Counter())
    for x in stops:
        if x['site']:
            mo[sites[x['site']]['co']][x['a'][:7]] += 1
    out = {'meta': {'built': dt.date.today().isoformat(), 'first': stops[0]['a'] if stops else None, 'last': stops[-1]['a'] if stops else None,
                    'source': 'Global Fishing Watch port visits (AIS), vessels typed carrier, wellboats by name; farms from the Scottish sea-lice reports',
                    'note': 'A farm stop = a GFW port visit less than 1.5 km from a sea farm. Stocking window: 4 weeks before to 5 weeks after the first week with fish; end window: 10 weeks before to 10 days after the last week with fish.'},
           'stats': stat, 'monthly': {c: dict(sorted(v.items())) for c, v in mo.items()},
           'cross': res, 'stops': [[x['boat'], x['a'], x['h'], x['site'], x['plant'] or x['port']] for x in stops]}
    json.dump(out, open(OUT, 'w'), separators=(',', ':'), ensure_ascii=False)
    n_site = sum(1 for x in stops if x['site'])
    print('Ecrit', OUT, len(stops), 'escales de wellboats,', n_site, 'sur une ferme ;', json.dumps(stat))


if __name__ == '__main__':
    if '--analyse' not in sys.argv:
        fetch()
    analyse()
