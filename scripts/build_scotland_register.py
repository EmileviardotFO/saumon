#!/usr/bin/env python3
"""
data/scotland_register.json : releve de tous les etablissements de la filiere saumon en Ecosse, pour la carte
(docs/scotland-map.html) et pour choisir les bateaux a suivre :
  farm      ferme en mer        farming/donnees_gb/ms_site_details.csv (registre des sites, saumon atlantique, eau de mer)
  hatchery  ecloserie, unite de smolts, loch d'eau douce      data/scotland_facilities.json (meme registre)
  plant     abattage / transformation                         data/scotland_facilities.json (agrements Food Standards Scotland)
                                                              et data/scotland_facilities_manual.json (sites absents de la liste, tenus a la main)
Pour chaque ferme, la mortalite des dernieres annees, sans melanger les mesures :
  - SEPA (declarations mensuelles, farming/donnees_gb/se_monthly_reports.csv) : tonnes de poissons morts retires
    et biomasse moyenne, par annee ; site SEPA rattache a la ferme par la position (moins de 1 km) ;
  - Salmon Scotland (data/scotland_mortality.json) : somme des pertes mensuelles en % du nombre de poissons, 2025-2026 ;
  - 2026 (SEPA pas encore publie) : estimation dans l'unite SEPA a partir de Salmon Scotland. Par zone : SEPA 2025 x
    (pertes Salmon Scotland 2026 / 2025 sur les memes mois). Par ferme : pertes 2026 x coefficient de passage cale sur
    2025 (SEPA / Salmon Scotland, fermes ayant les deux) x mise a l'annee (annee 2025 entiere / memes mois de 2025) ;
  - causes : evenements declares a la Fish Health Inspectorate (data/scotland_fhi.json), en nombre de poissons par cause,
    et cause citee par Salmon Scotland.
Puis le meme bilan par region et par zone de gestion (Management Area).
Les colonnes de traitements du fichier SEPA ne sont pas lues. Rien n'est telecharge.

    python3 scripts/build_scotland_register.py
"""
import collections
import csv
import datetime as dt
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
from build_scotland_facilities import co as co_of, osgb_to_wgs84   # noqa: E402

GB = os.path.join(ROOT, 'farming', 'donnees_gb')
D = lambda f: os.path.join(ROOT, 'data', f)
YEARS = ('2022', '2023', '2024', '2025')
norm = lambda s: re.sub(r'[^a-z0-9]', '', (s or '').lower())


def cause_keys(txt):
    """Causes citees par Salmon Scotland, ramenees aux familles de la Fish Health Inspectorate."""
    out = []
    for part in re.split(r'[,;]', (txt or '').lower()):
        part = part.strip()
        if not part:
            continue
        k = ('gills' if 'gill' in part else 'viral' if 'viral' in part else 'bacterial' if 'bacter' in part else 'jellyfish / plankton' if 'jelly' in part or 'plankton' in part
             else 'lice' if 'lice' in part else 'predators' if 'predat' in part else 'treatment / handling' if re.search('handl|transfer|smolt|treat', part)
             else 'environment' if 'environ' in part else 'maturation' if 'matur' in part else 'other')
        if k not in out:
            out.append(k)
    return out


def num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def farms():
    out = {}
    for r in csv.DictReader(open(os.path.join(GB, 'ms_site_details.csv'), encoding='utf-8-sig')):
        if r['Aquaculture Type'] != 'Fish' or 'sea' not in r['Water Type'].lower() or 'atlantic salmon' not in r['Species'].lower():
            continue
        e, n = num(r['Easting']), num(r['Northing'])
        if not e or not n:
            continue
        la, lo = osgb_to_wgs84(e, n)
        out[r['Marine Scotland Site ID']] = {
            'kind': 'farm', 'id': r['Marine Scotland Site ID'], 'name': r['Site Name'], 'co': co_of(r['Operator']) or 'Other', 'holder': r['Operator'],
            'region': r['Region'], 'area': r['MS Management Area'] or '', 'active': r['Producing in Last 3 Years'],
            'lat': round(la, 5), 'lon': round(lo, 5), '_e': e, '_n': n}
    return out


def sepa(F):
    """Rattache chaque site SEPA a la ferme la plus proche (moins de 1 km) et cumule par annee."""
    S = {}
    for r in csv.DictReader(open(os.path.join(GB, 'se_monthly_reports.csv'), encoding='utf-8-sig')):
        try:
            d = dt.datetime.strptime(r['Year'], '%d-%b-%Y')
        except ValueError:
            continue
        if str(d.year) not in YEARS:
            continue
        s = S.setdefault(r['SEPA Site'], {'e': num(r['Easting']), 'n': num(r['Northing']), 'name': r['Site Name'], 'water': r['Receiving Water'],
                                          'y': collections.defaultdict(lambda: [0.0, 0.0, 0, 0])})
        b, m = num(r['Actual Biomass on Site (tonnes)']), num(r['Mortalities Kilograms'])
        y = s['y'][str(d.year)]
        if b is not None:
            y[1] += b; y[2] += 1
        if m is not None:
            y[0] += m / 1000; y[3] += 1
    n_ok = 0
    for sid, s in S.items():
        if not s['e']:
            continue
        best = min(F.values(), key=lambda f: (f['_e'] - s['e']) ** 2 + (f['_n'] - s['n']) ** 2)
        dist = ((best['_e'] - s['e']) ** 2 + (best['_n'] - s['n']) ** 2) ** .5
        if dist > 1000 and norm(best['name']) != norm(s['name']):
            byname = [f for f in F.values() if norm(f['name']) == norm(s['name'])]
            if not byname:
                continue
            best = byname[0]
        n_ok += 1
        best.setdefault('water', s['water']); best.setdefault('sepa', []).append(sid)
        for y, (mt, bs, nb, nm) in s['y'].items():
            a = best.setdefault('_y', {}).setdefault(y, [0.0, 0.0, 0])
            a[0] += mt; a[1] += bs / 12; a[2] = max(a[2], nb)       # biomasse moyenne sur 12 mois (mois vides comptes a zero)
    return len(S), n_ok


def main():
    F = farms()
    n_sepa, n_ok = sepa(F)
    # FHI : causes par ferme et par annee (nombre de poissons)
    try:
        for s in json.load(open(D('scotland_fhi.json'), encoding='utf-8'))['sites'].values():
            f = F.get(s.get('no'))
            if not f:
                continue
            for ev in s.get('ev', []):
                y = ev[0][:4]
                if y >= '2022':
                    c = f.setdefault('_c', {}).setdefault(y, collections.Counter())
                    for cause in str(ev[4] or 'not stated').split(', '):
                        c[cause] += (ev[3] or 0) / max(1, len(str(ev[4] or 'x').split(', ')))
    except Exception as e:  # noqa: BLE001
        print('ATTENTION FHI illisible :', repr(e)[:100])
    # Salmon Scotland : somme des pertes mensuelles en %, par annee, et causes citees
    last_ss = ''
    try:
        M = json.load(open(D('scotland_mortality.json'), encoding='utf-8')); last_ss = M.get('latest', '')
        byname = collections.defaultdict(list)
        for f in F.values():
            byname[norm(f['name'])].append(f)
        for m, v in M['months'].items():
            for x in v.get('farms', []):
                L = [f for f in byname.get(norm(x['farm']), []) if f['co'] == x['co']] or byname.get(norm(x['farm']), [])
                if len(L) != 1 or x.get('m') is None:
                    continue
                a = L[0].setdefault('_ss', {}).setdefault(m[:4], [0.0, 0, collections.Counter(), {}])
                a[0] += x['m']; a[1] += 1; a[3][m[4:]] = x['m']
                L[0].setdefault('_ssm', []).append([m, x['m']] + cause_keys(x.get('cause')))
                if x.get('cause'):
                    a[2][x['cause'].strip().capitalize()] += 1
    except Exception as e:  # noqa: BLE001
        print('ATTENTION Salmon Scotland illisible :', repr(e)[:100])
    # passage Salmon Scotland -> unite SEPA, cale sur 2025 ; fenetre = mois de 2026 deja publies
    win = sorted({mm for f in F.values() for mm in f.get('_ss', {}).get('2026', [0, 0, 0, {}])[3]})
    cal = [(f['_y']['2025'][0], f['_y']['2025'][1], f['_ss']['2025'][0], sum(v for k, v in f['_ss']['2025'][3].items() if k in win))
           for f in F.values() if f.get('_y', {}).get('2025', [0, 0])[1] >= 50 and f.get('_ss', {}).get('2025', [0, 0])[1] >= 6]
    k_conv = (100 * sum(c[0] for c in cal) / sum(c[1] for c in cal)) / (sum(c[2] for c in cal) / len(cal)) if cal else None
    k_year = sum(c[2] for c in cal) / sum(c[3] for c in cal) if cal and sum(c[3] for c in cal) else None
    zss = {'region': collections.defaultdict(lambda: {'2025': [0.0, 0], '2026': [0.0, 0]}), 'area': collections.defaultdict(lambda: {'2025': [0.0, 0], '2026': [0.0, 0]})}
    sites, zon = [], {'region': collections.defaultdict(dict), 'area': collections.defaultdict(dict)}
    for f in F.values():
        for y in ('2025', '2026'):
            for mm, v in f.get('_ss', {}).get(y, [0, 0, 0, {}])[3].items():
                if mm in win:
                    for lvl in ('region', 'area'):
                        if f[lvl]:
                            zss[lvl][f[lvl]][y][0] += v; zss[lvl][f[lvl]][y][1] += 1
        s26 = f.get('_ss', {}).get('2026')
        if s26 and s26[1] >= 3 and k_conv and k_year:
            f['est26'] = {'pct': round(s26[0] * k_conv * k_year, 1), 'months': s26[1]}
        mort = {}
        for y, (mt, bs, nb) in sorted(f.pop('_y', {}).items()):
            if bs > 0 or mt > 0:
                mort[y] = {'t': round(mt, 1), 'bio': round(bs), 'pct': round(100 * mt / bs, 1) if bs >= 50 else None, 'months': nb}
            for lvl in ('region', 'area'):
                if f[lvl]:
                    z = zon[lvl][f[lvl]].setdefault(y, [0.0, 0.0, set(), collections.Counter()])
                    z[0] += mt; z[1] += bs
                    if bs > 0:
                        z[2].add(f['id'])
        causes = {}
        for y, c in sorted(f.pop('_c', {}).items()):
            causes[y] = [[k, round(v)] for k, v in c.most_common(8)]
            for lvl in ('region', 'area'):
                if f[lvl]:
                    zon[lvl][f[lvl]].setdefault(y, [0.0, 0.0, set(), collections.Counter()])[3].update({k: round(v) for k, v in c.items()})
        ss = {y: {'sum_pct': round(a[0], 1), 'months': a[1], 'same_months': round(sum(v for k, v in a[3].items() if k in win), 1),
                  'causes': [k for k, _ in a[2].most_common(3)]} for y, a in sorted(f.pop('_ss', {}).items())}
        f.pop('_e'); f.pop('_n')
        if f.get('_ssm'):
            f['ssm'] = sorted(f.pop('_ssm'))            # [aaaamm, perte du mois en % des poissons, causes...]
        if mort:
            f['mort'] = mort
        if causes:
            f['causes'] = causes
        if ss:
            f['ss'] = ss
        sites.append(f)
    fac = json.load(open(D('scotland_facilities.json'), encoding='utf-8'))
    for h in fac.get('freshwater', []):
        if h.get('lat'):
            sites.append({'kind': 'hatchery', 'name': h['name'], 'co': h.get('co') or 'Other', 'sub': h.get('kind'), 'active': h.get('active'),
                          'lat': round(h['lat'], 5), 'lon': round(h['lon'], 5)})
    for p in fac.get('plants', []):
        if p.get('lat'):
            sites.append({'kind': 'plant', 'name': p['name'], 'co': p.get('co') or 'Other', 'id': p.get('approval'), 'sub': p.get('kind'),
                          'town': ', '.join(x for x in (p.get('address'), p.get('postcode')) if x), 'activities': p.get('activities'),
                          'lat': round(p['lat'], 5), 'lon': round(p['lon'], 5)})
    man = json.load(open(D('scotland_facilities_manual.json'), encoding='utf-8'))
    for p in man.get('plants', []):
        sites.append({'kind': 'plant', 'name': p['name'], 'co': p['co'], 'sub': p['sub'], 'town': p['town'], 'status': p['status'], 'approx': True,
                      'src': p['src'], 'lat': p['lat'], 'lon': p['lon']})
    zones = {}
    for lvl, Z in zon.items():
        zones[lvl] = {}
        for name, Y in Z.items():
            zones[lvl][name] = {y: {'t': round(v[0]), 'bio': round(v[1]), 'pct': round(100 * v[0] / v[1], 1) if v[1] >= 200 else None, 'farms': len(v[2]),
                                    'causes': [[k, n] for k, n in v[3].most_common(8)]} for y, v in sorted(Y.items()) if v[1] > 0 or v[3]}
            a, b = zss[lvl][name]['2025'], zss[lvl][name]['2026']
            p25 = zones[lvl][name].get('2025', {}).get('pct')
            if a[1] >= 5 and b[1] >= 5 and a[0] > 0:
                r25, r26 = a[0] / a[1], b[0] / b[1]           # perte mensuelle moyenne par ferme, memes mois
                z = zones[lvl][name].setdefault('2026', {'causes': []})
                z.update({'est': True, 'pct': round(p25 * r26 / r25, 1) if p25 is not None else None, 'ss25': round(r25 * len(win), 1), 'ss26': round(r26 * len(win), 1),
                          'farms': round(b[1] / len(win)), 'vs25': round(100 * (r26 / r25 - 1))})
    n = collections.Counter(s['kind'] for s in sites)
    sm = json.load(open(D('scotland_sepa.json'), encoding='utf-8'))['meta']
    json.dump({'meta': {'built': dt.date.today().isoformat(), 'counts': dict(n), 'sepa_last_complete_month': sm.get('last_complete_month'),
                        'salmon_scotland_last_month': last_ss, 'sepa_sites': n_sepa, 'sepa_matched': n_ok,
                        'est26': {'months': win, 'k_sepa_per_ss': round(k_conv, 2) if k_conv else None, 'k_year': round(k_year, 2) if k_year else None, 'farms_calibration': len(cal)},
                        'sources': 'Scottish Government aquaculture site register; SEPA monthly fish farm returns; Fish Health Inspectorate mortality events; '
                                   'Salmon Scotland monthly mortality reports; Food Standards Scotland approved establishments.',
                        'note': 'SEPA: tonnes of dead fish removed in the year, as % of the average biomass on site (12-month average, empty months counted '
                                'as zero). Salmon Scotland: sum of the monthly losses in % of the number of fish, a different measure. 2026 is an estimate in the SEPA '
                                'measure, from the Salmon Scotland monthly reports: by zone, SEPA 2025 x (2026 losses / 2025 losses over the same months); by farm, '
                                '2026 losses x the 2025 ratio between the two measures, scaled to a full year. '
                                'Causes: fish reported to the Fish Health Inspectorate above the weekly thresholds, so small losses are not in it.'},
               'zones': zones, 'sites': sites}, open(D('scotland_register.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    print('scotland_register.json :', dict(n), '| sites SEPA rattaches', n_ok, 'sur', n_sepa)


if __name__ == '__main__':
    main()
