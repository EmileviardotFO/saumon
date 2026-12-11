#!/usr/bin/env python3
"""
data/scotland_harvest_model.json : recolte trimestrielle estimee par fermier en Ecosse, a partir des registres et des
wellboats, calee sur les recoltes publiees.

Lit   data/scotland_cycles.json (debut et fin de chaque cycle d'apres les releves de poux, capacite SEPA par site),
      data/scotland_sepa.json (biomasse mensuelle par site : part de la capacite recoltee par cycle, par fermier),
      data/scotland_wellboat_trips.json (voyages ferme -> usine, scripts/fetch_gb_wellboat_trips.py),
      data/scotland_harvest_manual.json (recoltes trimestrielles publiees, tenu a la main).
Methode : chaque cycle termine = capacite x part habituelle du fermier ; reparti sur les mois ou l'on voit des voyages
      de la ferme vers une usine (8 mois avant la fin du cycle au plus), sinon autour du mois de fin. Facteur de calage
      = recolte publiee / modele sur les trimestres publies ; erreur mesuree a l'aveugle (calage sur les annees d'avant).
      Seuls les fermiers dont le test tient sont marques fiables. Rien n'est telecharge.

    python3 scripts/build_scotland_harvest_model.py
"""
import collections
import datetime as dt
import json
import os
import re
import statistics as st

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = lambda f: os.path.join(ROOT, 'data', f)
OUT = D('scotland_harvest_model.json')
COS = ('Mowi', 'Scottish Sea Farms', 'Bakkafrost Scotland')
SPREAD = {-2: 0.15, -1: 0.25, 0: 0.45, 1: 0.15}     # part de la recolte autour du mois de fin, sans voyage vu
MAX_ERR = 30                                       # erreur moyenne a l'aveugle (%) au-dela de laquelle on ne publie pas
norm = lambda s: re.sub(r'[^a-z0-9]', '', (s or '').lower())
ym = lambda d: int(d[:4]) * 100 + int(d[5:7])


def add(m, k):
    y, mo = divmod(m, 100); mo += k; y += (mo - 1) // 12; mo = (mo - 1) % 12 + 1
    return y * 100 + mo


def qk(m):
    return f'{m // 100}-Q{(m % 100 - 1) // 3 + 1}'


def shares(CY, SE):
    """part de la capacite recoltee par cycle termine (mediane par fermier), d'apres les baisses de biomasse SEPA"""
    sep = collections.defaultdict(list)
    for v in SE['sites'].values():
        sep[norm(v['name'])].append(v)
    last = SE['meta'].get('last_complete_month') or 202512
    out = collections.defaultdict(list)
    for fs, a, b, *_ in CY['cycles']:
        s = CY['sites'].get(fs, {}); L = sep.get(norm(s.get('name')))
        if not L or len(L) != 1 or not s.get('cap'):
            continue
        mo = {m: bb for m, _, bb in L[0]['mo'] if bb is not None}; e = ym(b)
        if e > last or e < 202203:
            continue
        win = [add(e, -k) for k in range(12, -1, -1)]
        if not all(m in mo for m in win[-6:]):
            continue
        h = 0
        for m0, m1 in zip(win, win[1:] + [add(e, 1)]):
            b0, b1 = mo.get(m0, 0), mo.get(m1, 0)
            if b0 > 50 and b0 - b1 > 0.10 * b0:
                h += b0 - b1
        out[s.get('co')].append(h / s['cap'])
    return {co: (round(st.median(v), 3), len(v)) for co, v in out.items() if len(v) >= 5}


def main():
    CY = json.load(open(D('scotland_cycles.json'), encoding='utf-8'))
    SE = json.load(open(D('scotland_sepa.json'), encoding='utf-8'))
    PUB = json.load(open(D('scotland_harvest_manual.json'), encoding='utf-8'))['farmers']
    try:
        TR = json.load(open(D('scotland_wellboat_trips.json'), encoding='utf-8'))
    except Exception as e:  # noqa: BLE001
        print('ATTENTION voyages illisibles, modele sans wellboats :', repr(e)[:100]); TR = {'meta': {}, 'trips': []}
    K = shares(CY, SE)
    tm = collections.defaultdict(collections.Counter)
    for t in TR['trips']:
        tm[norm(t['farm'])][ym(t['t'])] += 1
    lastw = CY['meta']['last_week'][:10]; tr_to = TR['meta'].get('to', '')
    today = dt.date.today(); recent = (today - dt.timedelta(days=35)).isoformat()
    res = {}
    for co in COS:
        k = K.get(co, (0.85, 0))[0]
        Q = collections.Counter(); spread_by_trips = n_cyc = 0
        now = []
        for fs, a, b, *_ in CY['cycles']:
            s = CY['sites'].get(fs, {})
            if s.get('co') != co or not s.get('cap'):
                continue
            nk = norm(s.get('name')); T = s['cap'] * k
            if b >= lastw:                                  # cycle en cours : recolte visible si voyages recents
                n = sum(v for m, v in tm[nk].items() if m >= ym(recent))
                if n:
                    now.append([s.get('name'), n, round(s['cap'])])
                continue
            e = ym(b)
            if e < 202302:
                continue
            n_cyc += 1
            w = {m: v for m, v in tm[nk].items() if add(e, -8) <= m <= add(e, 1)}
            if sum(w.values()) >= 3:
                spread_by_trips += 1; S = sum(w.values())
                for m, v in w.items():
                    Q[qk(m)] += T * v / S / 1000
            else:
                for d, x in SPREAD.items():
                    Q[qk(add(e, d))] += T * x / 1000
        P = PUB.get(co, {}).get('q', {})
        ks = sorted(k_ for k_ in P if Q.get(k_))
        f = sum(P[x] for x in ks) / sum(Q[x] for x in ks) if ks else None
        # test a l'aveugle : pour chaque annee, facteur cale sur les annees d'avant
        test = []
        for x in ks:
            prev = [z for z in ks if z[:4] < x[:4]]
            if prev:
                fp = sum(P[z] for z in prev) / sum(Q[z] for z in prev)
                test.append([x, round(P[x], 1), round(Q[x] * fp, 1), round(100 * (Q[x] * fp - P[x]) / P[x])])
        err = round(st.mean(abs(t[3]) for t in test)) if test else None
        quarters = sorted(set(Q) | set(P))
        quarters = [x for x in quarters if x >= '2024-Q1']
        res[co] = {'share_of_capacity': k, 'cycles_for_share': K.get(co, (0, 0))[1], 'factor': round(f, 2) if f else None,
                   'cycles': n_cyc, 'timed_by_wellboats': spread_by_trips, 'blind_test': test, 'mean_error_pct': err,
                   'reliable': bool(err is not None and err <= MAX_ERR and len(test) >= 3),
                   'quarters': [[x, round(Q.get(x, 0) * f, 1) if f else None, P.get(x)] for x in quarters],
                   'in_harvest_now': sorted(now, key=lambda r: -r[1])}
    cur = f'{today.year}-Q{(today.month - 1) // 3 + 1}'
    json.dump({'meta': {'built': today.isoformat(), 'lice_last_week': lastw, 'trips_to': tr_to, 'current_quarter': cur,
                        'unit': 'thousand tonnes gutted',
                        'method': 'Each finished cycle = licensed capacity x the farmer\'s usual share harvested (from SEPA biomass), spread over the '
                                  'months when wellboat trips from the farm to a harvest plant are seen, otherwise around the month the farm was emptied '
                                  '(weekly lice reports). Scaled to the harvest each farmer publishes. Error = blind test, each year fitted on the years before.',
                        'limits': 'The current quarter only counts farms already emptied or with trips seen: a floor, not a forecast. Wellboat positions '
                                  'arrive about four days late and some boats are missed. Cooke publishes no Scottish harvest, so it cannot be checked.'},
               'farmers': res}, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    for co, r in res.items():
        print(f"{co:20} part {r['share_of_capacity']} facteur {r['factor']} erreur {r['mean_error_pct']} % fiable {r['reliable']} | en recolte : {r['in_harvest_now'][:4]}")
        print('     ', r['quarters'][-6:])


if __name__ == '__main__':
    main()
