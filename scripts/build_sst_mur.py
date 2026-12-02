#!/usr/bin/env python3
"""
data/sst_mur.json : temperature de surface a 1 km sur les zones d'elevage de tous les bassins.

Source : NASA JPL MUR SST v4.1 (analyse multi-satellites a 0,01°, quotidienne et mensuelle), via les ERDDAP de la NOAA.
C'est la source du bulletin climatique d'Innovex (Chili). A 1 km on voit les fjords, les lochs et les mers interieures,
ce que le point OISST a 25 km (sea_temp.json) ne voit pas.

Chaque zone = quelques fermes reelles (Norvege : les plus grands sites en mer de la zone de production, BarentsWatch ;
Ecosse : les plus grands sites des releves de poux ; Feroe : sites de l'Agence veterinaire ; Chili : barrios ; ailleurs :
baies d'elevage connues). Pour chaque ferme, la maille de mer MUR la plus proche ; la zone = moyenne des fermes.

  days     : 60 derniers jours, temperature et ecart a la normale MUR (climatologie 2003-2014, comme Innovex)
  monthly  : moyennes mensuelles depuis 2016 (produit mensuel MUR), pour comparer a l'an dernier et aux 5 annees d'avant
  autumn   : degres-jours des 3 derniers mois complets, par annee (la chaleur d'automne fait le poids du 1er trimestre)
  check    : Norvege seulement, ecart MUR - temperature mesuree dans les cages (declarations hebdomadaires BarentsWatch)

Les requetes sont espacees : les ERDDAP de la NOAA bannissent les adresses qui enchainent les requetes.

    python3 scripts/build_sst_mur.py
"""
import calendar
import collections
import csv
import datetime as dt
import io
import json
import math
import os
import statistics as st
import sys
import time

import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'data', 'sst_mur.json')
HOSTS = ['https://upwell.pfeg.noaa.gov/erddap', 'https://coastwatch.pfeg.noaa.gov/erddap']
DAYS = 60
HOT = 16.5

# zones fixes : (bassin, id, libelle, [(ferme ou baie, lat, lon)])
FIXED = [
    ('FO', 'fo', 'Faroe Islands', None),        # rempli depuis data/faroe.json
    ('IS', 'is_west', 'Iceland · Westfjords', [('Patreksfjörður', 65.58, -23.95), ('Arnarfjörður', 65.74, -23.55), ('Dýrafjörður', 65.93, -23.55)]),
    ('IS', 'is_east', 'Iceland · East fjords', [('Reyðarfjörður', 65.02, -14.05), ('Berufjörður', 64.74, -14.35), ('Fáskrúðsfjörður', 64.93, -13.85)]),
    ('IE', 'ie_west', 'Ireland · West coast', [('Clew Bay', 53.84, -9.75), ('Killary', 53.61, -9.83), ('Bantry Bay', 51.66, -9.65)]),
    ('CA', 'ca_bc', 'Canada · British Columbia (Broughton–Quatsino)', [('Broughton', 50.72, -126.55), ('Quatsino', 50.50, -127.70), ('Discovery Islands', 50.25, -125.30)]),
    ('CA', 'ca_bc_west', 'Canada · British Columbia (Clayoquot–Nootka)', [('Clayoquot Sound', 49.25, -125.95), ('Nootka Sound', 49.70, -126.55)]),
    ('CA', 'ca_nb', 'Canada · New Brunswick (Bay of Fundy)', [('Passamaquoddy', 45.03, -66.98), ('Grand Manan', 44.72, -66.80), ('Back Bay', 45.05, -66.85)]),
    ('CA', 'ca_nl', 'Canada · Newfoundland (south coast)', [("Bay d'Espoir", 47.62, -55.90), ('Fortune Bay', 47.48, -55.75), ('Belle Bay', 47.62, -55.30)]),
    ('CL', 'cl_loslagos', 'Chile · Los Lagos', [('Seno de Reloncaví', -41.65, -72.75), ('Calbuco', -41.80, -73.05), ('Hualaihué', -42.10, -72.75),
                                               ('Chiloé interior (Dalcahue)', -42.30, -73.45), ('Castro–Chonchi', -42.55, -73.65), ('Quellón', -43.15, -73.55)]),
    ('CL', 'cl_aysen', 'Chile · Aysén', [('Melinka–Corcovado', -43.90, -73.75), ('Puyuhuapi', -44.40, -72.95), ('Chonos–Cisnes', -44.70, -73.60),
                                       ('Canal Moraleda', -45.30, -73.40), ('Fiordo Aysén', -45.35, -73.00)]),
    ('CL', 'cl_magallanes', 'Chile · Magallanes', [('Última Esperanza (Natales)', -51.65, -72.65), ('Isla Riesco', -52.80, -72.80), ('Canal Jerónimo', -53.45, -72.35)]),
    ('AU', 'au_storm', "Tasmania · Huon / D'Entrecasteaux / Storm Bay", [('Huon estuary', -43.20, 147.10), ("D'Entrecasteaux", -43.25, 147.25), ('Storm Bay', -43.05, 147.55)]),
    ('AU', 'au_east', 'Tasmania · East coast', [('Okehampton Bay', -42.55, 147.98)]),
    ('AU', 'au_macq', 'Tasmania · Macquarie Harbour (west)', [('Macquarie Harbour', -42.30, 145.40)]),
]
NO_ZONES = {1: 'Svenskegrensen–Jæren', 2: 'Ryfylket', 3: 'Karmøy–Sotra', 4: 'Nordhordland–Stadt', 5: 'Stadt–Hustadvika', 6: 'Nordmøre–Sør-Trøndelag',
            7: 'Nord-Trøndelag–Bindal', 8: 'Helgeland–Bodø', 9: 'Vestfjorden–Vesterålen', 10: 'Andøya–Senja', 11: 'Kvaløya–Loppa', 12: 'Vest-Finnmark', 13: 'Øst-Finnmark'}
GB_ZONES = [('gb_argyll', 'Scotland · Argyll & Clyde', 56.20, -5.90), ('gb_west', 'Scotland · West Highlands & Skye', 57.30, -6.40),
            ('gb_hebrides', 'Scotland · Outer Hebrides', 57.90, -7.20), ('gb_orkney', 'Scotland · Orkney', 58.85, -3.00), ('gb_shetland', 'Scotland · Shetland', 60.30, -1.10)]


def km(a, b, c, d):
    return 6371 * math.hypot(math.radians(d - b) * math.cos(math.radians((a + c) / 2)), math.radians(c - a))


def spread(cands, n, mind=15):
    """les n plus grands sites, distants d'au moins mind km les uns des autres"""
    out = []
    for c in sorted(cands, key=lambda x: -x[3]):
        if all(km(c[1], c[2], o[1], o[2]) >= mind for o in out):
            out.append(c)
        if len(out) == n:
            break
    return [(c[0], round(c[1], 4), round(c[2], 4)) for c in out]


def zones():
    Z = []
    B = json.load(open(os.path.join(ROOT, 'data', 'bw_sites.json')))['sites']
    for po, nm in NO_ZONES.items():
        c = [(s['name'], s['lat'], s['lon'], s.get('cap') or 0) for s in B.values()
             if s.get('po') == po and s.get('placement') == 'SJØ' and s.get('salmonoid') and s.get('lat') and not s.get('onLand')]
        Z.append(('NO', f'no_po{po}', f'Norway · zone {po} {nm}', spread(c, 3, 25)))
    # Ecosse : sites des releves de poux, rattaches a la zone la plus proche
    sys.path.insert(0, os.path.join(ROOT, 'scripts'))
    from build_scotland_facilities import osgb_to_wgs84
    S = json.load(open(os.path.join(ROOT, 'data', 'scotland_cycles.json')))['sites']
    xy = {}
    for f in ('ms_sea_lice_current.csv', 'ms_sea_lice_archive.csv'):
        p = os.path.join(ROOT, 'farming', 'donnees_gb', f)
        if os.path.exists(p):
            for r in csv.DictReader(open(p, encoding='utf-8-sig')):
                if r['Site No'] in S and r['Site No'] not in xy and r['Easting'] and r['Northing']:
                    try:
                        xy[r['Site No']] = osgb_to_wgs84(float(r['Easting']), float(r['Northing']))
                    except ValueError:
                        pass
    g = collections.defaultdict(list)
    for no, (la, lo) in xy.items():
        z = min(GB_ZONES, key=lambda q: km(la, lo, q[2], q[3]))
        g[z[0]].append((S[no]['name'], la, lo, S[no].get('cap') or 0))
    for zid, lab, _, _ in GB_ZONES:
        Z.append(('GB', zid, lab, spread(g[zid], 3, 15)))
    F = json.load(open(os.path.join(ROOT, 'data', 'faroe.json')))['sites']
    fc = [(s['name'], s['lat'], s['lon'], max(s.get('fish') or [0]) or 0) for s in F if s.get('lat')]
    for b, zid, lab, pts in FIXED:
        Z.append((b, zid, lab, spread(fc, 4, 12) if zid == 'fo' else pts))
    return Z


def get(path, quiet=False):
    for i in range(6):
        h = HOSTS[i % len(HOSTS)]
        try:
            r = requests.get(f'{h}/griddap/{path}', timeout=240)
            time.sleep(1.5)
            if r.ok:
                return list(csv.reader(io.StringIO(r.text)))[2:]
            if r.status_code in (400, 404) and ('no matching' in r.text.lower() or 'outside' in r.text.lower()):
                return []
            if not quiet:
                print('  HTTP', r.status_code, h.split('/')[2], r.text[:100].replace('\n', ' '), flush=True)
        except requests.RequestException as e:
            print('  err', h.split('/')[2], str(e)[:80], flush=True)
        time.sleep(12 * (i + 1))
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
        if fl(r[3]) is None:
            continue
        d = km(la, lo, float(r[1]), float(r[2]))
        if best is None or d < best[0]:
            best = (d, round(float(r[1]), 3), round(float(r[2]), 3))
    return [best[1], best[2]] if best else None


def series(ds, var, c, a, b='last'):
    end = 'last' if b == 'last' else f'{b}T09:00:00Z'
    rows = get(f'{ds}.csv?{var}[({a}):1:({end})][({c[0]})][({c[1]})]')
    return {r[0][:10]: fl(r[3]) for r in rows or [] if fl(r[3]) is not None}


def bw_check():
    """temperature moyenne declaree par les sites norvegiens, par zone et par semaine ISO : {(po, 'YYYY-Www'): °C}"""
    try:
        rows = json.load(open(os.path.join(ROOT, 'data', 'data.json')))['bw_weekly']['rows']
    except (OSError, KeyError, ValueError):
        return {}
    return {(r['po'], f"{r['y']}-W{r['w']:02d}"): r['t'] for r in rows if r.get('t') is not None and r.get('nt', 0) >= 3}


def main():
    old = json.load(open(OUT)) if os.path.exists(OUT) else {}
    oldz = {z['id']: z for z in old.get('zones', [])}
    last = get('jplMURSST41.csv?analysed_sst[(last)][(-42.3)][(-73.3)]')
    if not last:
        raise SystemExit('MUR injoignable')
    d1 = dt.date.fromisoformat(last[0][0][:10])
    d0 = d1 - dt.timedelta(days=DAYS - 1)
    lm = get('jplMURSST41mday.csv?sst[(last)][(-42.3)][(-73.3)]', quiet=True)
    mvar = 'sst'
    if not lm:
        lm = get('jplMURSST41mday.csv?analysed_sst[(last)][(-42.3)][(-73.3)]'); mvar = 'analysed_sst'
    last_month = lm[0][0][:7] if lm else None
    print('MUR jour', d1, '| mois', last_month, mvar, flush=True)
    BW = bw_check()
    out, errs = [], []
    for b, zid, lab, pts in zones():
        oz = oldz.get(zid, {})
        ocell = {p['name']: p for p in oz.get('points', [])}
        P = []
        for name, la, lo in pts:
            op = ocell.get(name, {})
            c = op.get('cell') or sea_cell(la, lo, (d1 - dt.timedelta(days=3)).isoformat())
            if not c:
                errs.append(f'{lab} / {name}: no sea cell'); continue
            t = series('jplMURSST41', 'analysed_sst', c, f'{d0}T09:00:00Z')
            a = series('jplMURSST41anom1day', 'sstAnom', c, f'{d0}T09:00:00Z')
            mon = op.get('monthly') or {}
            if last_month and (not mon or max(mon) < last_month):
                m = series('jplMURSST41mday', mvar, c, '2016-01-01T00:00:00Z')
                mon = {k[:7]: round(v, 2) for k, v in m.items()} or mon
            if not t:
                errs.append(f'{lab} / {name}: no data'); continue
            P.append({'name': name, 'lat': la, 'lon': lo, 'cell': c, 't': t, 'a': a, 'monthly': mon})
        if not P:
            continue
        days = []
        for i in range(DAYS):
            k = (d0 + dt.timedelta(days=i)).isoformat()
            tv = [p['t'][k] for p in P if k in p['t']]
            av = [p['a'][k] for p in P if k in p['a']]
            if tv:
                days.append([k, round(st.mean(tv), 2), round(st.mean(av), 2) if len(av) == len(tv) else None])
        months = sorted({k for p in P for k in p['monthly']})
        monthly = {k: round(st.mean(p['monthly'][k] for p in P if k in p['monthly']), 2) for k in months
                   if all(k in p['monthly'] for p in P)}
        w = [x for x in days if x[2] is not None][-7:]
        z = {'id': zid, 'basin': b, 'label': lab, 'days': days, 'monthly': monthly,
             'w': {'t': round(st.mean(x[1] for x in w), 2) if w else None, 'anom': round(st.mean(x[2] for x in w), 2) if w else None,
                   'hot': sum(1 for x in days[-7:] if x[1] >= HOT), 'to': w[-1][0] if w else None},
             'points': [{'name': p['name'], 'lat': p['lat'], 'lon': p['lon'], 'cell': p['cell'], 'monthly': p['monthly'],
                         't7': round(st.mean(list(p['t'].values())[-7:]), 2)} for p in P]}
        # mois complets : dernier mois, meme mois l'an dernier, moyenne des 5 annees precedentes
        if monthly:
            mk = max(monthly); y, m = int(mk[:4]), int(mk[5:])
            prev = [monthly.get(f'{y - i}-{m:02d}') for i in range(1, 6)]
            z['month'] = {'k': mk, 't': monthly[mk], 'ly': prev[0], 'avg5': round(st.mean(v for v in prev if v is not None), 2) if any(v is not None for v in prev) else None,
                          'rank': 1 + sum(1 for v in prev if v is not None and v > monthly[mk]), 'n': 1 + sum(1 for v in prev if v is not None)}
            # degres-jours des 3 derniers mois complets, annee par annee (meme trois mois)
            ks = []
            for i in range(3):
                yy, mm = divmod(y * 12 + m - 1 - i, 12); ks.append((yy, mm + 1))
            dd = {}
            for back in range(0, 9):
                tot = 0
                for yy, mm in ks:
                    v = monthly.get(f'{yy - back}-{mm:02d}')
                    if v is None:
                        tot = None; break
                    tot += v * calendar.monthrange(yy - back, mm)[1]
                if tot is not None:
                    dd[str(y - back)] = round(tot)
            z['autumn'] = {'months': [f'{yy}-{mm:02d}' for yy, mm in reversed(ks)], 'dd': dd}
        if b == 'NO' and BW:
            po = int(zid[5:]); diffs = []
            for k, tv in [(x[0], x[1]) for x in days]:
                iy, iw, _ = dt.date.fromisoformat(k).isocalendar()
                bw = BW.get((po, f'{iy}-W{iw:02d}'))
                if bw is not None:
                    diffs.append((tv, bw))
            if len(diffs) >= 14:
                z['check'] = {'mur': round(st.mean(x[0] for x in diffs), 2), 'cages': round(st.mean(x[1] for x in diffs), 2),
                              'diff': round(st.mean(x[0] - x[1] for x in diffs), 2), 'days': len(diffs)}
        out.append(z)
        print(f"{lab:52s} {len(P)} fermes | 7 j {z['w']} | mois {z.get('month')} | {z.get('check', '')}", flush=True)
    json.dump({'meta': {'built': dt.datetime.now(dt.timezone.utc).isoformat(timespec='minutes'), 'to': d1.isoformat(), 'last_month': last_month,
                        'source': 'NASA JPL MUR SST v4.1 (multi-satellite analysis, 0.01° ≈ 1 km), daily and monthly, via NOAA ERDDAP',
                        'normal': 'MUR daily climatology 2003–2014 (jplMURSST41anom1day), as in the Innovex bulletin',
                        'note': 'Each zone averages the 1 km sea cells nearest a few real farms. Monthly means since 2016 give last year and the five years before. Autumn warmth = degree-days over the last three complete months.',
                        'errors': errs},
               'zones': out}, open(OUT, 'w'), separators=(',', ':'), ensure_ascii=False, allow_nan=False)
    print('Ecrit', OUT, len(out), 'zones ;', len(errs), 'erreurs', errs[:8])


if __name__ == '__main__':
    main()
