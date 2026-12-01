#!/usr/bin/env python3
"""
data/scotland_sepa.json : mortalite declaree a la SEPA par site et par mois depuis 2002 (kilos de poissons morts
retires des cages), avec la biomasse et l'aliment. Source : farming/donnees_gb/se_monthly_reports.csv
(aquaculture.scotland.gov.uk, mis a jour par lots trimestriels, plusieurs mois de retard).
C'est la seule serie longue et exhaustive : chaque site, chaque mois, pas seulement les semaines d'alerte.

    python3 scripts/build_scotland_sepa.py
"""
import collections, csv, datetime as dt, json, os, re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'farming', 'donnees_gb', 'se_monthly_reports.csv')
OUT = os.path.join(ROOT, 'data', 'scotland_sepa.json')
CO = [('mowi', 'Mowi'), ('marine harvest', 'Mowi'), ('scottish sea farms', 'Scottish Sea Farms'), ('bakkafrost', 'Bakkafrost Scotland'),
      ('scottish salmon company', 'Bakkafrost Scotland'), ('cooke', 'Cooke'), ('loch duart', 'Loch Duart'), ('organic sea harvest', 'Organic Sea Harvest'),
      ('kames', 'Kames'), ('grieg', 'Scottish Sea Farms'), ('wester ross', 'Mowi')]


def co(x):
    x = (x or '').lower()
    for k, v in CO:
        if k in x:
            return v
    return 'Other'


def fl(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def main():
    Y = collections.defaultdict(lambda: {'m': 0.0, 'b': 0.0, 'f': 0.0})
    YC = collections.defaultdict(lambda: collections.defaultdict(lambda: [0.0, 0.0]))
    MN = collections.defaultdict(lambda: [0.0, 0.0, 0, 0])            # mois -> kg morts, biomasse, sites actifs declarants, declarations
    S = {}
    for r in csv.DictReader(open(SRC, encoding='utf-8-sig')):
        try:
            d = dt.datetime.strptime(r['Year'], '%d-%b-%Y')
        except ValueError:
            continue
        if (r.get('Water Type') or '').lower() != 'seawater':
            continue
        m, b, f = fl(r['Mortalities Kilograms']), fl(r['Actual Biomass on Site (tonnes)']) or 0, fl(r['Feed Kilograms']) or 0
        c = co(r['Operator'])
        y, k = d.year, d.year * 100 + d.month
        Y[y]['m'] += (m or 0) / 1000; Y[y]['b'] += b / 12; Y[y]['f'] += f / 1000
        YC[y][c][0] += (m or 0) / 1000; YC[y][c][1] += b / 12
        q = MN[k]; q[0] += (m or 0) / 1000; q[1] += b; q[3] += 1
        if m is not None: q[2] += 1
        s = S.setdefault(r['SEPA Site'], {'name': re.sub(r'\s+', ' ', r['Site Name']).strip(), 'co': c, 'water': r['Receiving Water'], 'max': fl(r['Maximum Biomass Allowed (tonnes)']),
                                         'y': collections.defaultdict(lambda: [0.0, 0.0, 0.0]), 'mo': {}})
        if m or b or f:
            v = s['y'][y]; v[0] += (m or 0) / 1000; v[1] = max(v[1], b); v[2] += f / 1000
        s['mo'][k] = [round((m or 0) / 1000, 1), round(b)]
    last = max(MN)
    full = max(v[2] for k, v in MN.items() if k // 100 == last // 100 - 1) or 1
    months = [[k, round(v[0]), round(v[1]), round(100 * v[2] / max(v[2] for kk, vv in MN.items() if kk // 100 == k // 100))] for k, v in sorted(MN.items()) if k >= (last // 100 - 4) * 100]
    # dernier mois que la plupart des sites ont declare
    complete = max((k for k, v in MN.items() if v[2] >= 0.85 * full), default=last)
    sites = {}
    for sid, s in S.items():
        tot = sum(v[0] for v in s['y'].values())
        if tot < 20:
            continue
        ks = sorted(k for k in s['mo'] if k > last - 300)
        sites[sid] = {'name': s['name'], 'co': s['co'], 'water': s['water'], 'max': s['max'],
                      'y': {str(y): [round(v[0], 1), round(v[1]), round(v[2])] for y, v in sorted(s['y'].items()) if v[0] or v[1]},
                      'mo': [[k] + s['mo'][k] for k in ks]}
    out = {'meta': {'built': dt.date.today().isoformat(), 'last_month': last, 'last_complete_month': complete,
                    'source': 'SEPA, monthly fish farm returns (Scotland\'s Aquaculture)', 'url': 'https://aquaculture.scotland.gov.uk/data/fish_farms_monthly_biomass_and_treatment_reports.aspx',
                    'unit': 'mortalities in tonnes of dead fish removed; biomass in tonnes; feed in tonnes',
                    'note': 'Every seawater site, every month, as declared by the farmer. Tonnes, not numbers of fish: a tonne lost at 5 kg is 200 fish, at 500 g it is 2,000. Farmer = today\'s owner of the licence. The latest months arrive late and by batches.'},
           'years': {str(y): {'mort_t': round(v['m']), 'avg_biomass_t': round(v['b']), 'feed_t': round(v['f']), 'per100': round(100 * v['m'] / v['b'], 1) if v['b'] else None} for y, v in sorted(Y.items())},
           'co': {str(y): {c: [round(v[0]), round(v[1])] for c, v in d.items() if v[0] or v[1]} for y, d in sorted(YC.items())},
           'months': months, 'sites': sites}
    json.dump(out, open(OUT, 'w'), separators=(',', ':'), ensure_ascii=False, allow_nan=False)
    print('Ecrit', OUT, len(sites), 'sites ; dernier mois', last, 'complet', complete, os.path.getsize(OUT) // 1024, 'ko')
    for y in list(out['years'])[-6:]:
        print(y, out['years'][y])


if __name__ == '__main__':
    main()
