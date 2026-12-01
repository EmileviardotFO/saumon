#!/usr/bin/env python3
"""
data/scotland_cycles.json : cycles de production des fermes ecossaises en mer, d'apres les releves de poux
hebdomadaires obligatoires (Scottish Government, farming/donnees_gb/ms_sea_lice_*.csv, depuis mars 2021).

Chaque ferme declare chaque semaine ou elle a du poisson : une suite de semaines declarees = un cycle.
  debut  = premiere semaine declaree apres une interruption (la ferme indique souvent « Site recently stocked ») ;
  fin    = derniere semaine declaree avant l'arret (ferme vide) ;
  « Withdrawal period prior to harvesting » = semaine de retrait avant abattage (abattage en cours ou imminent).
Les cycles en cours au debut de la serie (mars 2021) n'ont pas de vraie date de debut : marques « left ».
Fermier = dernier exploitant connu du site (rachats : The Scottish Salmon Company -> Bakkafrost, Grieg Shetland ->
Scottish Sea Farms, Loch Duart Ltd -> Loch Duart Plc). Capacite = biomasse maximale autorisee par la SEPA,
rattachee au site par les coordonnees (a moins de 1,5 km).

    python3 scripts/build_scotland_cycles.py
"""
import collections
import csv
import datetime as dt
import json
import math
import os
import statistics as st

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GB = os.path.join(ROOT, 'farming', 'donnees_gb')
OUT = os.path.join(ROOT, 'data', 'scotland_cycles.json')
GAP = 6          # semaines sans declaration qui coupent un cycle
CO = [('mowi', 'Mowi'), ('marine harvest', 'Mowi'), ('wester ross', 'Mowi'), ('scottish sea farms', 'Scottish Sea Farms'), ('ssf shetland', 'Scottish Sea Farms'),
      ('grieg', 'Scottish Sea Farms'), ('bakkafrost', 'Bakkafrost Scotland'), ('scottish salmon company', 'Bakkafrost Scotland'), ('cooke', 'Cooke'),
      ('loch duart', 'Loch Duart'), ('organic sea harvest', 'Organic Sea Harvest'), ('kames', 'Kames'), ('dawnfresh', 'Dawnfresh')]
SKIP = ('landcatch', 'otter ferry', 'research', 'hatchery', 'loch alba', 'lunar')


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


def q(d):
    return f'{d[:4]}Q{(int(d[5:7]) - 1) // 3 + 1}'


def main():
    rows = []
    for f in ('ms_sea_lice_archive.csv', 'ms_sea_lice_current.csv'):
        p = os.path.join(GB, f)
        if os.path.exists(p):
            rows += list(csv.DictReader(open(p, encoding='utf-8-sig')))
    if not rows:
        print('pas de releves de poux'); return
    weeks = sorted({r['Week Beginning'] for r in rows})
    cnt = collections.Counter(r['Week Beginning'] for r in rows)
    med = sorted(cnt[w] for w in weeks[-14:-2])[len(weeks[-14:-2]) // 2] if len(weeks) > 4 else 0
    while len(weeks) > 1 and cnt[weeks[-1]] < 0.5 * med:      # semaines finales incompletes
        weeks = weeks[:-1]
    rows = [r for r in rows if r['Week Beginning'] <= weeks[-1]]
    wi = {w: i for i, w in enumerate(weeks)}
    first, last = weeks[0], weeks[-1]
    site = {}
    wk = collections.defaultdict(dict)
    for r in rows:
        if any(s in (r['Business Name'] or '').lower() for s in SKIP):
            continue
        no = r['Site No']
        s = site.setdefault(no, {'name': r['Site Name'], 'biz': r['Business Name'], 'e': fl(r['Easting']), 'n': fl(r['Northing']), 'lw': ''})
        if r['Week Beginning'] >= s['lw']:
            s.update(name=r['Site Name'], biz=r['Business Name'], lw=r['Week Beginning'])
        wk[no][r['Week Beginning']] = (r['Reason For No Count'] or '').strip().lower()
    # capacite SEPA par coordonnees
    caps = []
    pp = os.path.join(GB, 'se_permit_conditions.csv')
    if os.path.exists(pp):
        for r in csv.DictReader(open(pp, encoding='utf-8-sig')):
            m, e, n = fl(r['Maximum Biomass Allowed (tonnes)']), fl(r['Easting']), fl(r['Northing'])
            if m and e and n and (r.get('Water Type') or '').lower().startswith('sea') and (r.get('Permit Status') or '').lower() == 'active':
                caps.append((e, n, m))
    for no, s in site.items():
        best = None
        if s['e'] and s['n']:
            for e, n, m in caps:
                dd = math.hypot(e - s['e'], n - s['n'])
                if dd < 1500 and (best is None or dd < best[0]):
                    best = (dd, m)
        s['cap'] = best[1] if best else None
        s['co'] = co(s['biz'])
    # cycles
    cyc = []
    for no, v in wk.items():
        ws = sorted(w for w, rs in v.items() if 'fallow' not in rs)
        if not ws:
            continue
        runs, run = [], [ws[0]]
        for a, b in zip(ws, ws[1:]):
            if wi[b] - wi[a] > GAP:
                runs.append(run); run = [b]
            else:
                run.append(b)
        runs.append(run)
        for run in runs:
            if len(run) < 4 and wi[run[-1]] < len(weeks) - 3:
                continue
            a, b = run[0], run[-1]
            open_ = wi[b] >= len(weeks) - 3
            wd = [w for w in run if 'withdrawal' in v[w]]
            cyc.append({'site': no, 'a': a, 'b': b, 'left': a == first, 'open': open_, 'n': len(run),
                        'stk': any('stocked' in v[w] for w in run[:10]), 'wd': len(wd), 'wd1': wd[0] if wd else None,
                        'months': round((dt.date.fromisoformat(b) - dt.date.fromisoformat(a)).days / 30.44, 1)})
    cos = sorted({s['co'] for s in site.values()} - {'Other'})
    # par fermier et par trimestre : mises a l'eau, fins de cycle (= fin d'abattage), capacite concernee
    Q = collections.defaultdict(lambda: collections.defaultdict(lambda: {'stock': 0, 'stock_cap': 0, 'end': 0, 'end_cap': 0}))
    for c in cyc:
        s = site[c['site']]
        if not c['left']:
            x = Q[s['co']][q(c['a'])]; x['stock'] += 1; x['stock_cap'] += s['cap'] or 0
        if not c['open']:
            x = Q[s['co']][q(c['b'])]; x['end'] += 1; x['end_cap'] += s['cap'] or 0
    Mo = collections.defaultdict(lambda: collections.defaultdict(lambda: {'stock': 0, 'stock_cap': 0, 'end': 0, 'end_cap': 0}))
    for c in cyc:
        s_ = site[c['site']]
        if not c['left']:
            x = Mo[s_['co']][c['a'][:7]]; x['stock'] += 1; x['stock_cap'] += s_['cap'] or 0
        if not c['open']:
            x = Mo[s_['co']][c['b'][:7]]; x['end'] += 1; x['end_cap'] += s_['cap'] or 0
    # par fermier et par semaine : sites avec poisson, sites en retrait avant abattage, sites mis a l'eau
    Wk = collections.defaultdict(lambda: collections.defaultdict(lambda: [0, 0, 0]))
    for no, v in wk.items():
        c_ = site[no]['co']
        for w, rs in v.items():
            if 'fallow' in rs:
                continue
            x = Wk[c_][w]; x[0] += 1; x[1] += 'withdrawal' in rs; x[2] += 'stocked' in rs
    # duree des cycles termines, par fermier et annee de mise a l'eau
    dur = {}
    for c_ in cos:
        by = collections.defaultdict(list)
        for c in cyc:
            if site[c['site']]['co'] == c_ and not c['left'] and not c['open']:
                by[c['a'][:4]].append(c['months'])
        dur[c_] = {y: [len(v), round(st.median(v), 1)] for y, v in sorted(by.items())}
    # duree type sans biais de troncature : cycles mis a l'eau au moins 26 mois avant la derniere semaine
    lim = (dt.date.fromisoformat(last) - dt.timedelta(days=790)).isoformat()
    typ = {}
    for c_ in cos:
        v = [c['months'] for c in cyc if site[c['site']]['co'] == c_ and not c['left'] and c['a'] <= lim and not c['open']]
        if len(v) >= 5:
            qs = st.quantiles(v, n=4)
            typ[c_] = {'n': len(v), 'median': round(st.median(v), 1), 'q1': round(qs[0], 1), 'q3': round(qs[2], 1), 'stocked_until': lim}
    # en mer aujourd'hui
    now = dt.date.fromisoformat(last)
    pipe = {}
    for c in cyc:
        if not c['open']:
            continue
        s = site[c['site']]
        age = round((now - dt.date.fromisoformat(c['a'])).days / 30.44, 1)
        recent = [w for w in weeks[-4:] if 'withdrawal' in wk[c['site']].get(w, '')]
        pipe.setdefault(s['co'], []).append({'site': c['site'], 'name': s['name'], 'since': c['a'], 'age': None if c['left'] else age,
                                             'cap': s['cap'], 'harvesting': bool(recent), 'wd_since': c['wd1'] if recent else None})
    for v in pipe.values():
        v.sort(key=lambda x: x['since'])
    out = {'meta': {'built': dt.date.today().isoformat(), 'first_week': first, 'last_week': last,
                    'source': 'Scottish Government, weekly sea lice counts by farm (mandatory reporting); SEPA licences for maximum biomass',
                    'url': 'https://aquaculture.scotland.gov.uk/data/fish_farm_sea_lice.aspx',
                    'note': 'A cycle = consecutive weeks a farm reports fish (a gap of more than 6 weeks ends it). Start = stocking, end = farm emptied. Cycles already running in March 2021 have no true start. Farmer = current operator of the site. Capacity = SEPA maximum allowed biomass, matched by location (missing for some sites).'},
           'companies': cos,
           'quarters': {c_: {k: v for k, v in sorted(d.items())} for c_, d in Q.items() if c_ != 'Other'},
           'months': {c_: {k: v for k, v in sorted(d.items())} for c_, d in Mo.items() if c_ != 'Other'},
           'weekly': {c_: [[w] + d[w] for w in sorted(d)] for c_, d in Wk.items() if c_ != 'Other'},
           'durations': dur, 'typical': typ, 'pipeline': {k: v for k, v in pipe.items() if k != 'Other'},
           'sites': {no: {'name': s['name'], 'co': s['co'], 'cap': s['cap']} for no, s in site.items()},
           'cycles': [[c['site'], c['a'], c['b'], int(c['left']), int(c['open']), c['wd'], c['months']] for c in cyc]}
    json.dump(out, open(OUT, 'w'), separators=(',', ':'), ensure_ascii=False, allow_nan=False)
    print('Ecrit', OUT, len(cyc), 'cycles,', len(site), 'sites ;', sum(1 for s in site.values() if s['cap']), 'avec capacite ; derniere semaine', last)


if __name__ == '__main__':
    main()
